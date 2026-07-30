from django.contrib import admin
from .models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("timestamp", "user", "action", "module", "details")
    list_filter = ("action", "module")
    search_fields = ("user", "details")
    ordering = ("-timestamp",)
