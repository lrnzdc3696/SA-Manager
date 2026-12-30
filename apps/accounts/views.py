from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth import login, logout, views as auth_views
from django.contrib.auth.forms import PasswordChangeForm, SetPasswordForm
from django.contrib.auth.models import User
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render, get_object_or_404
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .decorators import admin_required
from .avatars import set_photo
from .forms import ProfileForm, SignUpForm, UserCreateForm
from .models import Profile
from apps.core.models import log_action


class SignInView(auth_views.LoginView):
    """Staff accounts get chat; admin accounts also get Admin Mode."""
    template_name = "accounts/login.html"
    redirect_authenticated_user = False


def sign_up(request):
    form = SignUpForm(request.POST or None)
    next_url = request.POST.get("next") or request.GET.get("next", "")
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        log_action(request, "create", "User", f"Staff account '{user.username}' signed up")
        if not url_has_allowed_host_and_scheme(next_url, {request.get_host()}, request.is_secure()):
            next_url = "chat:home"
        return redirect(next_url)
    return render(request, "accounts/signup.html", {"form": form, "next": next_url})


@login_required
def profile(request):
    """Own name, picture and password."""
    user = request.user
    saving_password = request.method == "POST" and "old_password" in request.POST
    saving_profile = request.method == "POST" and not saving_password
    form = ProfileForm(user, request.POST if saving_profile else None, request.FILES if saving_profile else None)
    password_form = PasswordChangeForm(user, request.POST if saving_password else None)

    if saving_profile and form.is_valid():
        user.first_name = form.cleaned_data["display_name"]
        user.save(update_fields=["first_name"])
        if form.cleaned_data["photo"] or form.cleaned_data["remove_photo"]:
            set_photo(user, form.cleaned_data["photo"])
        messages.success(request, "Profile saved.")
        return redirect("accounts:profile")
    if saving_password and password_form.is_valid():
        password_form.save()
        update_session_auth_hash(request, password_form.user)  # stay signed in
        log_action(request, "update", "User", f"{user.username} changed their password")
        messages.success(request, "Password changed.")
        return redirect("accounts:profile")
    return render(request, "accounts/profile.html", {"form": form, "password_form": password_form})


@login_required
def avatar(request, pk):
    record = get_object_or_404(Profile, user_id=pk)
    if not record.photo:
        raise Http404
    try:
        handle = record.photo.open("rb")
    except OSError as exc:
        raise Http404("The picture is missing.") from exc
    response = FileResponse(handle, content_type="image/png")
    response["Cache-Control"] = "private, max-age=86400"
    response["X-Content-Type-Options"] = "nosniff"
    return response


def sign_out(request):
    logout(request)
    return redirect("core:dashboard")


@admin_required
def user_list(request):
    return render(request, "accounts/user_list.html", {"users": User.objects.order_by("username")})


@admin_required
def user_create(request):
    form = UserCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save(commit=False)
        user.is_staff = form.cleaned_data["role"] == "admin"
        user.save()
        role = "Admin" if user.is_staff else "Staff"
        log_action(request, "create", "User", f"{role} account '{user.username}' created")
        messages.success(request, f"{role} account '{user.username}' created.")
        return redirect("accounts:user_list")
    return render(request, "accounts/user_form.html", {"form": form})


@admin_required
def user_set_password(request, pk):
    user = get_object_or_404(User, pk=pk)
    form = SetPasswordForm(user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        log_action(request, "update", "User", f"Password reset for {user.username}")
        messages.success(request, f"New password saved for {user.username}.")
        return redirect("accounts:user_list")
    return render(request, "accounts/password.html", {"form": form, "target": user})


@admin_required
@require_POST
def user_toggle_active(request, pk):
    user = get_object_or_404(User, pk=pk)
    if user.pk == request.user.pk:
        messages.error(request, "You can't deactivate your own account while signed in to it.")
        return redirect("accounts:user_list")

    admins = User.objects.filter(Q(is_staff=True) | Q(is_superuser=True), is_active=True)
    if user.is_active and (user.is_staff or user.is_superuser) and admins.count() <= 1:
        messages.error(request, "Can't deactivate the last active admin account.")
        return redirect("accounts:user_list")

    user.is_active = not user.is_active
    user.save(update_fields=["is_active"])
    verb = "reactivated" if user.is_active else "deactivated"
    log_action(request, "update", "User", f"{user.username} {verb}")
    messages.success(request, f"{user.username} {verb}.")
    return redirect("accounts:user_list")
