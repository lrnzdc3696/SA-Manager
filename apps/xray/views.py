import json
import re
from datetime import datetime

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Max, Min, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.patients.models import Patient
from apps.accounts.decorators import admin_required
from apps.core.models import log_action
from .models import XRayResult, XRayBatch, XRayShortcut, Abbreviation
from .groq_client import parse_xray_text, GroqParseError
from .pdf import generate_overlay_buffer, PdfGenerationError
from .forms import XRayResultForm, XRayShortcutForm, AbbreviationForm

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
            saved = timezone.localtime(min(r.created_at for r in rows))
            names = ", ".join(r.sname for r in rows[:3])
            if len(rows) > 3:
                names += f" +{len(rows) - 3} more"
            title, slug = f"{names} — saved {saved:%b %d, %Y %H:%M}", str(key)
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
        ordered = results.order_by(sorts[sort_key], "-created_at")
        page_obj = Paginator(ordered, PAGE_SIZES[view]).get_page(request.GET.get("page"))
        groups = None
    else:
        page_obj, groups = _grouped_page(results, view, sorts[sort_key], request.GET.get("page"))

    context = {
        "page_obj": page_obj,
        "groups": groups,
        "view": view,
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


def xray_create(request):
    """Add New Report: paste, parse, review and link, then save."""
    return render(request, "xray/create.html")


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
            sex=sex if sex in ("M", "F") else "M",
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
        response["Content-Disposition"] = (
            f'attachment; filename="xray_result_{timezone.localtime():%Y%m%d_%H%M%S}.pdf"'
        )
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


# --- Reference: Shortcuts & Abbreviations (Staff Settings, per original spec) --

def reference_home(request):
    shortcuts = XRayShortcut.objects.all()
    abbreviations = Abbreviation.objects.all()
    return render(request, "xray/reference.html", {
        "shortcuts": shortcuts, "abbreviations": abbreviations,
        "shortcut_form": XRayShortcutForm(), "abbreviation_form": AbbreviationForm(),
    })


def shortcut_create(request):
    if request.method == "POST":
        form = XRayShortcutForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Shortcut added.")
        else:
            messages.error(request, "Couldn't save shortcut: " + "; ".join(
                f"{f}: {', '.join(e)}" for f, e in form.errors.items()
            ))
    return redirect("xray:reference")


def shortcut_update(request, pk):
    shortcut = get_object_or_404(XRayShortcut, pk=pk)
    if request.method == "POST":
        form = XRayShortcutForm(request.POST, instance=shortcut)
        if form.is_valid():
            form.save()
            messages.success(request, "Shortcut updated.")
    return redirect("xray:reference")


@require_POST
def shortcut_delete(request, pk):
    get_object_or_404(XRayShortcut, pk=pk).delete()
    messages.success(request, "Shortcut removed.")
    return redirect("xray:reference")


def abbreviation_create(request):
    if request.method == "POST":
        form = AbbreviationForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Abbreviation added.")
        else:
            messages.error(request, "Couldn't save abbreviation: " + "; ".join(
                f"{f}: {', '.join(e)}" for f, e in form.errors.items()
            ))
    return redirect("xray:reference")


def abbreviation_update(request, pk):
    abbreviation = get_object_or_404(Abbreviation, pk=pk)
    if request.method == "POST":
        form = AbbreviationForm(request.POST, instance=abbreviation)
        if form.is_valid():
            form.save()
            messages.success(request, "Abbreviation updated.")
    return redirect("xray:reference")


@require_POST
def abbreviation_delete(request, pk):
    get_object_or_404(Abbreviation, pk=pk).delete()
    messages.success(request, "Abbreviation removed.")
    return redirect("xray:reference")


def shortcuts_api(request):
    """Used by the batch-parse page to offer 'insert shortcut' into the raw textarea."""
    data = list(XRayShortcut.objects.values("id", "label", "output_text"))
    return JsonResponse({"shortcuts": data})
