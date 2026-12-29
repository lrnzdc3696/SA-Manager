import json

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse, JsonResponse, Http404
from django.shortcuts import render, redirect, get_object_or_404
from django.utils.http import content_disposition_header
from django.views.decorators.http import require_POST

from apps.patients.models import Patient
from apps.accounts.decorators import admin_required
from .models import UAResult
from apps.core.models import log_action
from .forms import UAResultForm, OPTIONAL_FIELDS, physician_names
from .pdf import generate_ua_pdf, build_ua_pdf, ua_file_name, PdfGenerationError

SORT_COLUMNS = {
    "code": ("code_asc", "code_desc"),
    "name": ("name_asc", "name_desc"),
    "date_received": ("date_asc", "date_desc"),
}
ORDER_BY = {
    "code_asc": "patient__code", "code_desc": "-patient__code",
    "name_asc": "patient__name", "name_desc": "-patient__name",
    "date_asc": "date_received", "date_desc": "-date_received",
}


def _build_sort_links(request, sort_key):
    links = {}
    for col, (asc_key, desc_key) in SORT_COLUMNS.items():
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


def ua_list(request):
    query = request.GET.get("q", "").strip()
    sort_key = request.GET.get("sort", "date_desc")
    physician = request.GET.get("physician", "").strip()
    date_from = request.GET.get("date_from", "").strip()
    date_to = request.GET.get("date_to", "").strip()
    linked = request.GET.get("linked", "").strip()  # "no" = unlinked only, "yes" = linked only

    results = UAResult.objects.select_related("patient")

    if query:
        # Broadened to the UAResult's own snapshot `name` too, since unlinked
        # results (no Patient record yet) only have that to search on.
        results = results.filter(
            Q(patient__name__icontains=query) | Q(patient__code__icontains=query) | Q(name__icontains=query)
        )
    if physician:
        results = results.filter(physician_name=physician)
    if date_from:
        results = results.filter(date_received__gte=date_from)
    if date_to:
        results = results.filter(date_received__lte=date_to)
    if linked == "no":
        results = results.filter(patient__isnull=True)
    elif linked == "yes":
        results = results.filter(patient__isnull=False)

    results = results.order_by(ORDER_BY.get(sort_key, "-date_received"), "-created_at")

    paginator = Paginator(results, 25)
    page_obj = paginator.get_page(request.GET.get("page"))
    unlinked_count = UAResult.objects.filter(patient__isnull=True).count()

    context = {
        "page_obj": page_obj,
        "query": query,
        "sort_key": sort_key,
        "physician": physician,
        "date_from": date_from,
        "date_to": date_to,
        "linked": linked,
        "unlinked_count": unlinked_count,
        "doctors": physician_names(),
        "sort_links": _build_sort_links(request, sort_key),
    }

    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return render(request, "ua/_results.html", context)
    return render(request, "ua/list.html", context)


def ua_create(request):
    patient = None
    patient_pk = request.GET.get("patient")
    if patient_pk:
        patient = get_object_or_404(Patient, pk=patient_pk)

    if request.method == "POST":
        form = UAResultForm(request.POST)
        if form.is_valid():
            ua = form.save(commit=False)
            ua.custom_fields = _parse_custom_fields(request.POST.get("custom_fields_json"))
            ua.save()
            label = ua.patient.name if ua.patient else f"{ua.name} (unlinked)"
            messages.success(request, f"UA result created for {label}.")
            if request.POST.get("action") == "add_another":
                return redirect("ua:create")
            return redirect("ua:detail", pk=ua.pk)
    else:
        form = UAResultForm(initial_patient=patient)

    return render(request, "ua/form.html", {"form": form, "mode": "create", "optional_fields": OPTIONAL_FIELDS})


def ua_update(request, pk):
    ua = get_object_or_404(UAResult, pk=pk)
    if request.method == "POST":
        form = UAResultForm(request.POST, instance=ua)
        if form.is_valid():
            ua = form.save(commit=False)
            ua.custom_fields = _parse_custom_fields(request.POST.get("custom_fields_json"))
            ua.save()
            messages.success(request, "UA result updated.")
            return redirect("ua:detail", pk=ua.pk)
    else:
        form = UAResultForm(instance=ua)

    return render(request, "ua/form.html", {
        "form": form, "mode": "edit", "ua": ua, "optional_fields": OPTIONAL_FIELDS,
        "custom_fields_json": json.dumps(ua.custom_fields or {}),
    })


def ua_detail(request, pk):
    ua = get_object_or_404(UAResult, pk=pk)
    return render(request, "ua/detail.html", {"ua": ua})


def ua_print(request, pk):
    """Open the exact report PDF in the browser, ready to print."""
    ua = get_object_or_404(UAResult, pk=pk)
    try:
        content = build_ua_pdf(ua)
    except PdfGenerationError as exc:
        messages.error(request, str(exc))
        return redirect("ua:detail", pk=ua.pk)
    response = HttpResponse(content, content_type="application/pdf")
    response["Content-Disposition"] = content_disposition_header(False, f"{ua_file_name(ua)}.pdf")
    return response


def ua_download_pdf(request, pk):
    ua = get_object_or_404(UAResult, pk=pk)
    try:
        filepath = generate_ua_pdf(ua)
    except PdfGenerationError as exc:
        messages.error(request, str(exc))
        return redirect("ua:detail", pk=ua.pk)

    try:
        with open(filepath, "rb") as f:
            response = HttpResponse(f.read(), content_type="application/pdf")
            response["Content-Disposition"] = content_disposition_header(True, ua.pdf_filename)
            return response
    except OSError as exc:
        messages.error(request, f"Couldn't read the generated PDF: {exc}")
        return redirect("ua:detail", pk=ua.pk)


@require_POST
def ua_delete(request, pk):
    ua = get_object_or_404(UAResult, pk=pk)
    ua.soft_delete()
    log_action(request, "delete", "UAResult", str(ua))
    messages.success(request, "UA result moved to Trash.")
    if ua.patient_id:
        return redirect("patients:detail", pk=ua.patient_id)
    return redirect("ua:list")


@admin_required
@require_POST
def ua_restore(request, pk):
    ua = get_object_or_404(UAResult.all_objects, pk=pk)
    ua.restore()
    log_action(request, "restore", "UAResult", str(ua))
    messages.success(request, "UA result restored.")
    return redirect("core:trash")


@admin_required
@require_POST
def ua_permanent_delete(request, pk):
    ua = get_object_or_404(UAResult.all_objects, pk=pk)
    log_action(request, "permanent_delete", "UAResult", str(ua))
    ua.delete()
    messages.success(request, "UA result permanently deleted.")
    return redirect("core:trash")


def _parse_custom_fields(raw_json):
    if not raw_json:
        return {}
    try:
        data = json.loads(raw_json)
        if isinstance(data, dict):
            return {str(k): str(v) for k, v in data.items() if str(k).strip()}
    except json.JSONDecodeError:
        pass
    return {}
