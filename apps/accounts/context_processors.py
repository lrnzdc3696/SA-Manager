def mode_context(request):
    return {"is_admin_mode": getattr(request, "is_admin_mode", False)}
