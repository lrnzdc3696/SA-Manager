import json
from datetime import datetime

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q, Count
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST

from apps.patients.models import Patient
from apps.accounts.decorators import admin_required
from apps.core.models import log_action
from .models import XRayResult, XRayBatch, XRayShortcut, Abbreviation
from .groq_client import parse_xray_text, GroqParseError
from .pdf import generate_overlay_buffer, save_overlay_pdf_for_result, PdfGenerationError
from .forms import XRayResultForm, XRayShortcutForm, AbbreviationForm


def xray_create(request):
    """Step 1/2 paste-and-parse workflow, mirroring the reference tool's UI."""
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
def xray_save_and_generate(request):
    """
    Autosave + generate: creates one XRayResult per reviewed patient (each
    must include a confirmed patient_id from the match step), then returns a
    single multi-page overlay PDF covering all of them.
    """
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"success": False, "error": "Malformed request."}, status=400)

    patients_data = data.get("patients", [])
    if not patients_data:
        return JsonResponse({"success": False, "error": "No patients to save."}, status=400)

    created = []
    unlinked_count = 0
    errors = []
    batch = XRayBatch.objects.create()
    for i, p in enumerate(patients_data, start=1):
        patient_id = p.get("patient_id")
        patient = None
        if patient_id:
            try:
                patient = Patient.objects.get(pk=patient_id)
            except Patient.DoesNotExist:
                errors.append(f"Row {i}: linked patient not found — saved unlinked instead.")

        try:
            date_of_exam = datetime.strptime(p.get("date_of_exam", ""), "%m/%d/%Y").date()
        except ValueError:
            date_of_exam = datetime.now().date()

        # No linked Patient yet? Still save it — this happens whenever the
        # x-ray comes in before the front desk has encoded that patient.
        # It shows up under "Unlinked Results" until someone links it later.
        fallback_age = p.get("age") or (patient.age if patient else None) or 0
        xray = XRayResult.objects.create(
            patient=patient,
            batch=batch,
            sname=p.get("name") or (patient.name if patient else "") or "Unknown",
            age=fallback_age,
            sex=(p.get("sex") or (patient.sex if patient else "") or "M")[:1].upper(),
            case_number=p.get("case_no", ""),
            date_of_exam=date_of_exam,
            examination=p.get("examination", ""),
            report=p.get("report", ""),
            impression=p.get("impression", ""),
        )
        created.append(xray)
        if not patient:
            unlinked_count += 1

    if not created:
        batch.delete()  # nothing landed in it — don't leave an empty batch behind
        return JsonResponse({"success": False, "error": "Nothing saved. " + " ".join(errors)}, status=400)

    # Generate the combined multi-page overlay PDF for everything just created,
    # and also persist a per-record copy of the PDF for each (for later reprint).
    for xray in created:
        try:
            save_overlay_pdf_for_result(xray)
        except PdfGenerationError:
            pass  # non-fatal — the combined download below still works even if per-record save fails

    try:
        buffer = generate_overlay_buffer(created)
    except PdfGenerationError as exc:
        return JsonResponse({
            "success": True, "saved": len(created), "unlinked": unlinked_count, "errors": errors,
            "pdf_error": str(exc),
        })

    response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
    date_str = created[0].date_of_exam.strftime("%m_%d_%Y")
    response["Content-Disposition"] = f'attachment; filename="overlay_{date_str}.pdf"'
    response["X-Saved-Count"] = str(len(created))
    response["X-Unlinked-Count"] = str(unlinked_count)
    if errors:
        response["X-Save-Errors"] = json.dumps(errors)
    return response


XRAY_SORT_COLUMNS = {
    "code": ("code_asc", "code_desc"),
    "name": ("name_asc", "name_desc"),
    "date_of_exam": ("date_asc", "date_desc"),
    "case_number": ("case_asc", "case_desc"),
}
XRAY_ORDER_BY = {
    "code_asc": "patient__code", "code_desc": "-patient__code",
    "name_asc": "patient__name", "name_desc": "-patient__name",
    "date_asc": "date_of_exam", "date_desc": "-date_of_exam",
    "case_asc": "case_number", "case_desc": "-case_number",
}


def _build_xray_sort_links(request, sort_key):
    links = {}
    for col, (asc_key, desc_key) in XRAY_SORT_COLUMNS.items():
        if sort_key == asc_key:
            next_key, arrow = desc_key, "asc"
        elif sort_key == desc_key:
            next_key, arrow = asc_key, "desc"
        else:
            next_key, arrow = asc_key, None
        params = request.GET.copy()
        params["sort"] = next_key
        params["page"] = 1
        links[col] = {"url": f"?{params.urlencode()}", "arrow": arrow}
    return links


def xray_list(request):
    query = request.GET.get("q", "").strip()
    sort_key = request.GET.get("sort", "date_desc")
    date_from = request.GET.get("date_from", "").strip()
    date_to = request.GET.get("date_to", "").strip()
    linked = request.GET.get("linked", "").strip()

    results = XRayResult.objects.select_related("patient")

    if query:
        results = results.filter(
            Q(patient__name__icontains=query) | Q(patient__code__icontains=query)
            | Q(case_number__icontains=query) | Q(sname__icontains=query)
        )
    if date_from:
        results = results.filter(date_of_exam__gte=date_from)
    if date_to:
        results = results.filter(date_of_exam__lte=date_to)
    if linked == "no":
        results = results.filter(patient__isnull=True)
    elif linked == "yes":
        results = results.filter(patient__isnull=False)

    results = results.order_by(XRAY_ORDER_BY.get(sort_key, "-date_of_exam"), "-created_at")

    paginator = Paginator(results, 25)
    page_obj = paginator.get_page(request.GET.get("page"))
    unlinked_count = XRayResult.objects.filter(patient__isnull=True).count()
    context = {
        "page_obj": page_obj,
        "query": query,
        "sort_key": sort_key,
        "date_from": date_from,
        "date_to": date_to,
        "linked": linked,
        "unlinked_count": unlinked_count,
        "sort_links": _build_xray_sort_links(request, sort_key),
    }

    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return render(request, "xray/_results.html", context)
    return render(request, "xray/list.html", context)


def xray_batch_list(request):
    """One row per batch save from the parse tool, with patient count and quick actions."""
    batches = XRayBatch.objects.annotate(result_count=Count("results")).filter(result_count__gt=0)
    paginator = Paginator(batches, 25)
    page_obj = paginator.get_page(request.GET.get("page"))
    return render(request, "xray/batch_list.html", {"page_obj": page_obj})


def xray_batch_detail(request, pk):
    batch = get_object_or_404(XRayBatch, pk=pk)
    results = batch.results.select_related("patient").order_by("patient__name")
    return render(request, "xray/batch_detail.html", {"batch": batch, "results": results})


def xray_batch_reprint(request, pk):
    """Regenerates the combined overlay PDF for every result in this batch."""
    batch = get_object_or_404(XRayBatch, pk=pk)
    results = list(batch.results.select_related("patient").all())
    if not results:
        messages.error(request, "This batch has no results to print.")
        return redirect("xray:batch_list")
    try:
        buffer = generate_overlay_buffer(results)
    except PdfGenerationError as exc:
        messages.error(request, str(exc))
        return redirect("xray:batch_detail", pk=pk)

    response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="batch_{pk}_overlay.pdf"'
    return response


def xray_detail(request, pk):
    xray = get_object_or_404(XRayResult, pk=pk)
    return render(request, "xray/detail.html", {"xray": xray})


def xray_update(request, pk):
    xray = get_object_or_404(XRayResult, pk=pk)
    if request.method == "POST":
        form = XRayResultForm(request.POST, instance=xray)
        if form.is_valid():
            form.save()
            messages.success(request, "X-ray result updated.")
            return redirect("xray:detail", pk=xray.pk)
    else:
        form = XRayResultForm(instance=xray)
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


def xray_reprint_overlay(request, pk):
    xray = get_object_or_404(XRayResult, pk=pk)
    try:
        buffer = generate_overlay_buffer([xray])
    except PdfGenerationError as exc:
        messages.error(request, str(exc))
        return redirect("xray:detail", pk=xray.pk)

    response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
    label = xray.patient.code if xray.patient else (xray.case_number or xray.pk)
    response["Content-Disposition"] = f'attachment; filename="overlay_{label}_{xray.pk}.pdf"'
    return response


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
