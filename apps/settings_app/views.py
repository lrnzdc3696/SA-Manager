from django.contrib import messages
from django.shortcuts import render, redirect
from apps.accounts.decorators import admin_required
from apps.settings_app.crypto import decrypt_value
from apps.core.models import log_action
from .models import SystemSettings
from .forms import SystemSettingsForm


@admin_required
def settings_view(request):
    settings_obj = SystemSettings.load()

    if request.method == "POST":
        form = SystemSettingsForm(request.POST, instance=settings_obj)
        if form.is_valid():
            form.save()
            log_action(request, "update", "Settings", "Admin settings saved")
            messages.success(request, "Settings saved.")
            return redirect("settings_app:index")
    else:
        form = SystemSettingsForm(instance=settings_obj)

    has_key = bool(decrypt_value(settings_obj.grok_api_key_encrypted))
    return render(request, "settings_app/index.html", {"form": form, "has_key": has_key})
