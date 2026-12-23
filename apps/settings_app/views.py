from django.contrib import messages
from django.shortcuts import render, redirect
from apps.accounts.decorators import admin_required
from apps.settings_app.crypto import decrypt_value
from apps.core.models import log_action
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
        extra=lambda s: {"has_key": bool(decrypt_value(s.grok_api_key_encrypted))},
    )
