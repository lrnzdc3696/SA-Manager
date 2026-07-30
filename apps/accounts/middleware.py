class ModeMiddleware:
    """
    Implements the two-tier permission model from the spec:

    - No login  -> Staff Mode (default). Full clinical/day-to-day access.
    - Logged in -> Admin Mode. Staff permissions + system management.

    Sets request.is_admin_mode so views/templates can branch on it without
    each one re-checking request.user.is_authenticated directly.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.is_admin_mode = bool(
            request.user.is_authenticated and request.user.is_active
        )
        response = self.get_response(request)
        return response
