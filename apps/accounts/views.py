from django.contrib.auth import views as auth_views
from django.contrib.auth import logout
from django.contrib.auth.models import User
from django.contrib import messages
from django.shortcuts import redirect, render, get_object_or_404
from django.views.decorators.http import require_POST
from .decorators import admin_required
from .models import Doctor
from .forms import DoctorForm, AdminUserCreationForm
from apps.core.models import log_action


class AdminLoginView(auth_views.LoginView):
    """
    Logging in switches the session from Staff Mode to Admin Mode.
    Multiple admin accounts are supported natively via Django's User model.
    """
    template_name = "accounts/login.html"
    redirect_authenticated_user = True


def admin_logout(request):
    """Logging out returns the session to Staff Mode (default, no special state needed)."""
    logout(request)
    return redirect("core:dashboard")


@admin_required
def doctor_list(request):
    doctors = Doctor.objects.all().order_by("min_age")
    return render(request, "accounts/doctor_list.html", {"doctors": doctors})


@admin_required
def doctor_create(request):
    if request.method == "POST":
        form = DoctorForm(request.POST)
        if form.is_valid():
            doctor = form.save()
            log_action(request, "create", "Doctor", doctor.name)
            messages.success(request, "Doctor added.")
            return redirect("accounts:doctor_list")
    else:
        form = DoctorForm()
    return render(request, "accounts/doctor_form.html", {"form": form, "mode": "create"})


@admin_required
def doctor_update(request, pk):
    doctor = get_object_or_404(Doctor, pk=pk)
    if request.method == "POST":
        form = DoctorForm(request.POST, instance=doctor)
        if form.is_valid():
            form.save()
            log_action(request, "update", "Doctor", doctor.name)
            messages.success(request, "Doctor updated.")
            return redirect("accounts:doctor_list")
    else:
        form = DoctorForm(instance=doctor)
    return render(request, "accounts/doctor_form.html", {"form": form, "mode": "edit", "doctor": doctor})


@admin_required
@require_POST
def doctor_delete(request, pk):
    doctor = get_object_or_404(Doctor, pk=pk)
    log_action(request, "delete", "Doctor", doctor.name)
    doctor.delete()
    messages.success(request, "Doctor removed.")
    return redirect("accounts:doctor_list")


@admin_required
def user_list(request):
    users = User.objects.filter(is_staff=True).order_by("username")
    return render(request, "accounts/user_list.html", {"users": users})


@admin_required
def user_create(request):
    if request.method == "POST":
        form = AdminUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.is_staff = True
            user.save()
            log_action(request, "create", "User", f"Admin account '{user.username}' created")
            messages.success(request, f"Admin account '{user.username}' created.")
            return redirect("accounts:user_list")
    else:
        form = AdminUserCreationForm()
    return render(request, "accounts/user_form.html", {"form": form})


@admin_required
@require_POST
def user_toggle_active(request, pk):
    user = get_object_or_404(User, pk=pk)
    if user.pk == request.user.pk:
        messages.error(request, "You can't deactivate your own account while logged into it.")
        return redirect("accounts:user_list")

    active_admin_count = User.objects.filter(is_staff=True, is_active=True).count()
    if user.is_active and active_admin_count <= 1:
        messages.error(request, "Can't deactivate the last active admin account.")
        return redirect("accounts:user_list")

    user.is_active = not user.is_active
    user.save(update_fields=["is_active"])
    log_action(request, "update", "User", f"{user.username} {'reactivated' if user.is_active else 'deactivated'}")
    messages.success(request, f"{user.username} {'reactivated' if user.is_active else 'deactivated'}.")
    return redirect("accounts:user_list")
