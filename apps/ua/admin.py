from django.contrib import admin
from .models import UAResult


@admin.register(UAResult)
class UAResultAdmin(admin.ModelAdmin):
    list_display = ("patient", "date_received", "physician_name", "is_deleted")
    search_fields = ("patient__name", "patient__code")
