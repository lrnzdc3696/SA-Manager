from decouple import config

_env = config("DJANGO_ENV", default="dev")

if _env == "prod":
    from .prod import *  # noqa
else:
    from .dev import *  # noqa
