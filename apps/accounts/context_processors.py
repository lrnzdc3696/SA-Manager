from .avatars import avatar_url


def mode_context(request):
    return {"is_admin_mode": getattr(request, "is_admin_mode", False)}


def my_avatar(request):
    user = getattr(request, "user", None)
    if not (user and user.is_authenticated):
        return {}
    return {"my_avatar": avatar_url(user), "my_name": user.first_name or user.username}
