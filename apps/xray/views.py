import json
import re
from datetime import datetime

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Max, Min, Q
from django.db.models.functions import Length
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.utils.http import content_disposition_header, url_has_allowed_host_and_scheme
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST

from apps.patients.models import Patient
from apps.accounts.decorators import admin_required
from apps.core.models import log_action
from .models import XRayResult, XRayBatch
from apps.core.naming import build_name
from apps.settings_app.models import SystemSettings
from .groq_client import parse_xray_text, GroqParseError
from .pdf import generate_overlay_buffer, PdfGenerationError
from .forms import XRayResultForm, XRayGroupFormSet

STATUS_LABELS = dict(XRayResult.STATUS_CHOICES)

# view -> (sort key, label, ordering); the first entry of each view is its default
SORTS = {
    "group": [
        ("saved_desc", "Newest saved", "-saved"),
        ("saved_asc", "Oldest saved", "saved"),
        ("date_desc", "Exam date, newest", "-exam_date"),
        ("date_asc", "Exam date, oldest", "exam_date"),
        ("name_asc", "Patient name A-Z", "first_name"),
    ],
    "individual": [
        ("date_desc", "Exam date, newest", "-date_of_exam"),
        ("date_asc", "Exam date, oldest", "date_of_exam"),
        ("name_asc", "Patient name A-Z", "sname"),
        ("name_desc", "Patient name Z-A", "-sname"),
        ("code_asc", "Code, low to high", "patient__code"),
        ("code_desc", "Code, high to low", "-patient__code"),
        ("case_asc", "Case no., low to high", "case_number"),
        ("case_desc", "Case no., high to low", "-case_number"),
        ("status", "Status", "status"),
    ],
    "date": [
        ("date_desc", "Newest date", "-date_of_exam"),
        ("date_asc", "Oldest date", "date_of_exam"),
    ],
}
PAGE_SIZES = {"group": 20, "individual": 25, "date": 15}
PAGE_NOUNS = {"group": "groups", "individual": "results", "date": "dates"}

# Characters of dictation that fit comfortably in one AI reply (4000 tokens,
# roughly 15 patients). The page warns from 80% of this.
RAW_TEXT_LIMIT = 4000


def _group_title(rows):
    """Exam date (or date range) followed by the patients' last names."""
    first, last = min(r.date_of_exam for r in rows), max(r.date_of_exam for r in rows)
    date = f"{first:%b %d, %Y}" if first == last else f"{first:%b %d, %Y} to {last:%b %d, %Y}"
    names = ", ".join(r.sname.split(",")[0].strip() for r in rows)
    return f"{date}: {names}"


def _parse_date(text):
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%m/%d/%y"):
        try:
            return datetime.strptime((text or "").strip(), fmt).date()
        except ValueError:
            continue
    return None


def _filtered_results(params):
    results = XRayResult.objects.select_related("patient")

    query = params.get("q", "").strip()
    if query:
        match = (
            Q(sname__icontains=query) | Q(patient__name__icontains=query)
            | Q(patient__code__icontains=query) | Q(case_number__icontains=query)
        )
        if _parse_date(query):
            match |= Q(date_of_exam=_parse_date(query))
        results = results.filter(match)

    for param, lookup in (("date_from", "date_of_exam__gte"), ("date_to", "date_of_exam__lte")):
        day = _parse_date(params.get(param))
        if day:
            results = results.filter(**{lookup: day})

    if params.get("linked") in ("yes", "no"):
        results = results.filter(patient__isnull=params["linked"] == "no")
    if params.get("status") in STATUS_LABELS:
        results = results.filter(status=params["status"])
    return results


def _summarise(key, title, rows):
    statuses = {r.status for r in rows}
    return {
        "key": key,
        "title": title,
        "results": rows,
        "status": statuses.pop() if len(statuses) == 1 else "",  # "" = mixed
        "unlinked": sum(1 for r in rows if not r.patient_id),
    }


def _grouped_page(results, view, ordering, page_number):
    """Paginates whole groups (or exam dates), then loads just that page's rows."""
    field = "batch_id" if view == "group" else "date_of_exam"
    if view == "group":
        keys = results.values(field).annotate(
            saved=Max("created_at"), exam_date=Max("date_of_exam"), first_name=Min("sname"),
        ).order_by(ordering, "-saved")
    else:
        keys = results.values(field).annotate(total=Count("id")).order_by(ordering)
    page_obj = Paginator(keys, PAGE_SIZES[view]).get_page(page_number)

    wanted = [row[field] for row in page_obj]
    match = Q(**{f"{field}__in": [k for k in wanted if k is not None]})
    if None in wanted:
        match |= Q(**{f"{field}__isnull": True})
    rows_by_key = {}
    for result in results.filter(match).order_by("pk"):
        rows_by_key.setdefault(getattr(result, field), []).append(result)

    groups = []
    for key in wanted:
        rows = rows_by_key.get(key, [])
        if view == "date":
            title = f"{key:%b %d, %Y}"
            slug = key.isoformat()
        elif key is None:
            title, slug = "Not in a group", "none"
        else:
            title, slug = _group_title(rows), str(key)
        groups.append(_summarise(slug, title, rows))
    return page_obj, groups


def xray_list(request):
    """History: the landing page of the X-ray section."""
    view = request.GET.get("view")
    if view not in SORTS:
        view = "group"
    sorts = {key: order for key, _label, order in SORTS[view]}
    sort_key = request.GET.get("sort")
    if sort_key not in sorts:
        sort_key = SORTS[view][0][0]

    results = _filtered_results(request.GET)
    if view == "individual":
        order = sorts[sort_key]
        if order.lstrip("-") == "case_number":
            # Shorter first, so case 99 sorts before case 100.
            direction = "-" if order.startswith("-") else ""
            length = Length("case_number").desc() if direction else Length("case_number").asc()
            ordered = results.order_by(length, order, "-created_at")
        else:
            ordered = results.order_by(order, Length("case_number"), "case_number", "-created_at")
        page_obj = Paginator(ordered, PAGE_SIZES[view]).get_page(request.GET.get("page"))
        groups = None
    else:
        page_obj, groups = _grouped_page(results, view, sorts[sort_key], request.GET.get("page"))

    context = {
        "page_obj": page_obj,
        "groups": groups,
        "view": view,
        "page_noun": PAGE_NOUNS[view],
        "sort_key": sort_key,
        "sort_options": [(key, label) for key, label, _order in SORTS[view]],
        "status_choices": XRayResult.STATUS_CHOICES,
        "filters": request.GET,
        "expand_all": bool(request.GET.get("q", "").strip()),
        "open_key": request.GET.get("open", ""),
        "unlinked_count": XRayResult.objects.filter(patient__isnull=True).count(),
    }
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return render(request, "xray/_results.html", context)
    return render(request, "xray/list.html", context)


@ensure_csrf_cookie  # the page saves by fetch(), so it must set the cookie itself
def xray_create(request):
    """Add New Report: paste, parse, review and link, then save."""
    return render(request, "xray/create.html", {"text_limit": RAW_TEXT_LIMIT})


@require_POST
def xray_parse(request):
    """AJAX: sends raw pasted text to Groq, returns structured per-patient JSON."""
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"success": False, "error": "Malformed request."})

    raw_text = data.get("text", "").strip()
    if not raw_text:
        return JsonResponse({"success": False, "error": "No text provided."})

    try:
        parsed = parse_xray_text(raw_text)
    except GroqParseError as exc:
        return JsonResponse({"success": False, "error": str(exc)})

    return JsonResponse({"success": True, "data": parsed})


@require_POST
def xray_save(request):
    """Saves the reviewed reports as one group. Linking to a patient is optional."""
    try:
        rows = json.loads(request.body).get("patients", [])
    except (json.JSONDecodeError, AttributeError):
        return JsonResponse({"success": False, "error": "Malformed request."}, status=400)
    if not rows:
        return JsonResponse({"success": False, "error": "No patients to save."}, status=400)

    batch = XRayBatch.objects.create()
    created = []
    for row in rows:
        def text(key):
            return str(row.get(key) or "").strip()

        patient = None
        if str(row.get("patient_id") or "").isdigit():
            patient = Patient.objects.filter(pk=row["patient_id"]).first()
        age = re.match(r"\d{1,3}", text("age"))
        sex = (text("sex") or (patient.sex if patient else ""))[:1].upper()

        created.append(XRayResult.objects.create(
            patient=patient,
            batch=batch,
            sname=text("name") or (patient.name if patient else "Unknown"),
            age=int(age.group()) if age else (patient.age if patient else None) or 0,
            sex=sex if sex in ("M", "F") else "",  # blank prints blank
            case_number=text("case_no"),
            date_of_exam=_parse_date(text("date_of_exam")) or timezone.localdate(),
            examination=text("examination"),
            report=text("report"),
            impression=text("impression"),
        ))

    linked = sum(1 for r in created if r.patient_id)
    unlinked = len(created) - linked
    messages.success(request, f"Saved {len(created)} X-ray result(s): {linked} linked to a patient.")
    if unlinked:
        messages.error(request, f"{unlinked} saved UNLINKED (no patient record). Link them once encoded.")
    return JsonResponse({"success": True, "ids": [r.pk for r in created], "batch_id": batch.pk})


def _xray_file_name(results):
    rows = list(results)
    name = build_name(SystemSettings.load().xray_name_template,
                      [r.date_of_exam for r in rows], [r.sname for r in rows],
                      [r.patient.code for r in rows if r.patient], fallback="X-ray result")
    return f"{name}.pdf"


@require_POST
def xray_bulk_action(request):
    """One endpoint for row, group, date and multi-select actions."""
    action = request.POST.get("action")
    ids = [int(i) for i in request.POST.getlist("ids") if i.isdigit()]
    by_pk = XRayResult.objects.select_related("patient").in_bulk(ids)
    results = [by_pk[i] for i in ids if i in by_pk]  # keep the on-screen order
    if not results:
        return JsonResponse({"success": False, "error": "Nothing selected."}, status=400)
    selected = XRayResult.objects.filter(pk__in=by_pk)

    if action == "generate":
        try:
            buffer = generate_overlay_buffer(results)
        except PdfGenerationError as exc:
            return JsonResponse({"success": False, "error": str(exc)}, status=500)
        # Never move a "Submitted" result backwards.
        selected.filter(status="created").update(status="printed", updated_at=timezone.now())
        response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
        response["Content-Disposition"] = content_disposition_header(True, _xray_file_name(results))
        return response

    if action == "status" and request.POST.get("status") in STATUS_LABELS:
        status = request.POST["status"]
        selected.update(status=status, updated_at=timezone.now())
        log_action(request, "update", "XRayResult", f"{len(results)} marked {STATUS_LABELS[status]}")
        return JsonResponse({"success": True, "count": len(results)})

    if action == "delete":
        for result in results:
            result.soft_delete()
            log_action(request, "delete", "XRayResult", str(result))
        return JsonResponse({"success": True, "count": len(results)})

    return JsonResponse({"success": False, "error": "Unknown action."}, status=400)


def xray_group_edit(request):
    """Edit several results (a group, a date) on one page: ?ids=1,2,3"""
    ids = [int(i) for i in request.GET.get("ids", "").split(",") if i.isdigit()]
    queryset = XRayResult.objects.select_related("patient").filter(pk__in=ids).order_by("pk")
    back = request.POST.get("next") or request.GET.get("next") or ""
    if not url_has_allowed_host_and_scheme(back, {request.get_host()}):
        back = reverse("xray:list")
    if not queryset:
        messages.error(request, "Those X-ray results no longer exist.")
        return redirect(back)

    formset = XRayGroupFormSet(request.POST or None, queryset=queryset)
    if request.method == "POST" and formset.is_valid():
        changed = formset.save()
        log_action(request, "update", "XRayResult", f"{len(changed)} edited as a group")
        unlinked = sum(1 for form in formset if not form.instance.patient_id)
        messages.success(request, f"Saved changes to {len(changed)} X-ray result(s).")
        if unlinked:
            messages.error(request, f"{unlinked} in this group UNLINKED (no patient record).")
        return redirect(back)
    return render(request, "xray/group_edit.html", {"formset": formset, "back": back})


def xray_detail(request, pk):
    xray = get_object_or_404(XRayResult, pk=pk)
    return render(request, "xray/detail.html", {"xray": xray})


def xray_update(request, pk):
    xray = get_object_or_404(XRayResult, pk=pk)
    form = XRayResultForm(request.POST or None, instance=xray)
    if request.method == "POST" and form.is_valid():
        form.save()
        if xray.patient:
            messages.success(request, f"X-ray result updated. Linked to {xray.patient}.")
        else:
            messages.error(request, "X-ray result updated. It is UNLINKED (no patient record).")
        return redirect("xray:detail", pk=xray.pk)
    return render(request, "xray/form.html", {"form": form, "xray": xray})


@require_POST
def xray_delete(request, pk):
    xray = get_object_or_404(XRayResult, pk=pk)
    xray.soft_delete()
    log_action(request, "delete", "XRayResult", str(xray))
    messages.success(request, "X-ray result moved to Trash.")
    if xray.patient_id:
        return redirect("patients:detail", pk=xray.patient_id)
    return redirect("xray:list")


@admin_required
@require_POST
def xray_restore(request, pk):
    xray = get_object_or_404(XRayResult.all_objects, pk=pk)
    xray.restore()
    log_action(request, "restore", "XRayResult", str(xray))
    messages.success(request, "X-ray result restored.")
    return redirect("core:trash")


@admin_required
@require_POST
def xray_permanent_delete(request, pk):
    xray = get_object_or_404(XRayResult.all_objects, pk=pk)
    log_action(request, "permanent_delete", "XRayResult", str(xray))
    xray.delete()
    messages.success(request, "X-ray result permanently deleted.")
    return redirect("core:trash")
