from django.contrib import admin
from .models import Patient


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "birthday", "sex", "file_status", "is_deleted")
    search_fields = ("code", "name")
    list_filter = ("sex", "file_status", "is_deleted")
