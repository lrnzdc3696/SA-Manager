"""
Read-only API for other apps on the clinic network.

    GET /api/v1/patients/?code=1234
    GET /api/v1/patients/?q=santos
    Header:  Authorization: Bearer sam_...   (or X-API-Key: sam_...)
"""
from django import forms
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from apps.accounts.decorators import admin_required
from apps.core.models import log_action
from apps.patients.models import Patient, RecordPull
from apps.patients.replies import patient_reply
from .models import ApiKey

MAX_RESULTS = 10


def _error(status, message):
    return JsonResponse({"error": message}, status=status)


def _key_from(request):
    header = request.headers.get("Authorization", "")
    raw = header[7:] if header.lower().startswith("bearer ") else request.headers.get("X-API-Key", "")
    if not raw:
        return None
    return ApiKey.objects.filter(key_hash=ApiKey.hash(raw.strip()), is_active=True).first()


@require_GET
def patients(request):
    key = _key_from(request)
    if key is None:
        return _error(401, "Missing or invalid API key.")
    if not key.can_lookup:
        return _error(403, "This key may not look up patients.")

    code = request.GET.get("code", "").strip()
    query = request.GET.get("q", "").strip()
    if code:
        if not (code.isascii() and code.isdigit() and len(code) <= 9):
            return _error(400, "code must be a number.")
        found = Patient.objects.filter(code=int(code))
    elif len(query) >= 2:
        found = Patient.objects.filter(name__icontains=query)
    else:
        return _error(400, "Send ?code=1234 or ?q=name (at least 2 characters).")

    key.last_used_at = timezone.now()
    key.save(update_fields=["last_used_at"])

    results = []
    for patient in found.order_by("code")[:MAX_RESULTS]:
        RecordPull.objects.create(patient=patient, source="api", by=key.name)
        item = {
            "code": patient.code,
            "name": patient.name,
            "birthday": patient.birthday.isoformat() if patient.birthday else None,
            "reply": patient_reply(patient),
        }
        if key.can_details:
            item.update(sex=patient.sex, contact_number=patient.contact_number, address=patient.address)
        results.append(item)
    reply = "\n\n".join(r["reply"] for r in results) or "No patient found."
    return JsonResponse({"results": results, "reply": reply})


# --- Admin pages ------------------------------------------------------------

class ApiKeyForm(forms.ModelForm):
    class Meta:
        model = ApiKey
        fields = ["name", "can_lookup", "can_details", "is_active"]


@admin_required
def key_list(request):
    form = ApiKeyForm(request.POST or None, initial={"can_lookup": True, "is_active": True})
    if request.method == "POST" and form.is_valid():
        key = form.save(commit=False)
        request.session["new_api_key"] = key.set_new_key()
        key.save()
        log_action(request, "create", "ApiKey", key.name)
        return redirect("api_keys:list")
    return render(request, "api/keys.html", {
        "keys": ApiKey.objects.all(), "form": form,
        "new_key": request.session.pop("new_api_key", None),
        "base_url": request.build_absolute_uri("/api/v1/patients/"),
    })


@admin_required
def key_edit(request, pk):
    key = get_object_or_404(ApiKey, pk=pk)
    form = ApiKeyForm(request.POST or None, instance=key)
    if request.method == "POST" and form.is_valid():
        form.save()
        log_action(request, "update", "ApiKey", key.name)
        messages.success(request, "API key permissions saved.")
        return redirect("api_keys:list")
    return render(request, "api/key_edit.html", {"form": form, "key": key})


@admin_required
@require_POST
def key_delete(request, pk):
    key = get_object_or_404(ApiKey, pk=pk)
    log_action(request, "delete", "ApiKey", key.name)
    key.delete()
    messages.success(request, "API key deleted. Apps using it can no longer connect.")
    return redirect("api_keys:list")
