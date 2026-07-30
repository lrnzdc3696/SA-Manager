from functools import wraps
from django.contrib.auth.views import redirect_to_login


def admin_required(view_func):
    """
    Use on views/actions restricted to Admin Mode:
    user management, API keys, PDF folder config, permanent deletion,
    restoring records, system settings.

    Staff Mode (no login) is redirected to the login page.
    """
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not getattr(request, "is_admin_mode", False):
            return redirect_to_login(request.get_full_path())
        return view_func(request, *args, **kwargs)
    return _wrapped
