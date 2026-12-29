import os

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import render, redirect
from apps.accounts.decorators import admin_required
from apps.settings_app.crypto import decrypt_value
from apps.core.models import log_action
from apps.core.folders import default_pdf_folder, list_folder, resolve_pdf_folder, shortcuts
from .models import SystemSettings
from .forms import GeneralSettingsForm, AdvancedSettingsForm


def _handle(request, form_class, template, url_name, label, extra=None):
    settings_obj = SystemSettings.load()
    form = form_class(request.POST or None, instance=settings_obj)
    if request.method == "POST" and form.is_valid():
        form.save()
        log_action(request, "update", "Settings", f"{label} saved")
        messages.success(request, "Settings saved.")
        return redirect(url_name)
    context = {"form": form, **(extra(settings_obj) if extra else {})}
    return render(request, template, context)


def settings_view(request):
    """General settings — available without logging in."""
    return _handle(request, GeneralSettingsForm, "settings_app/index.html",
                   "settings_app:index", "General settings")


@admin_required
def advanced_settings_view(request):
    """API key, model, parsing prompt and PDF folder — admin only."""
    return _handle(
        request, AdvancedSettingsForm, "settings_app/advanced.html",
        "settings_app:advanced", "AI and system configuration",
        extra=lambda s: {
            "has_key": bool(decrypt_value(s.grok_api_key_encrypted)),
            "default_folder": default_pdf_folder(),
        },
    )


@admin_required
def folder_browser(request):
    """Folders on the server computer, for choosing where PDFs are saved."""
    if request.method == "POST":  # make a new folder
        parent = request.POST.get("parent", "")
        name = request.POST.get("name", "").strip()
        if not name or name in (".", "..") or any(c in name for c in '\\/:*?"<>|') or not os.path.isdir(parent):
            return JsonResponse({"error": "That folder name can't be used."}, status=400)
        path = os.path.join(parent, name)
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as exc:
            return JsonResponse({"error": f"Couldn't create it: {exc.strerror}"}, status=400)
    else:
        path = resolve_pdf_folder(request.GET.get("path"))
        while not os.path.isdir(path) and os.path.dirname(path) != path:
            path = os.path.dirname(path)
    try:
        data = list_folder(path)
    except OSError as exc:
        return JsonResponse({"error": f"Can't open that folder: {exc.strerror}"}, status=400)
    data["shortcuts"] = [{"name": n, "path": p} for n, p in shortcuts()]
    return JsonResponse(data)
