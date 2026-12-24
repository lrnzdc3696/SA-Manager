from django.contrib import admin
from .models import XRayResult, XRayBatch


@admin.register(XRayBatch)
class XRayBatchAdmin(admin.ModelAdmin):
    list_display = ("pk", "created_at", "notes")


@admin.register(XRayResult)
class XRayResultAdmin(admin.ModelAdmin):
    list_display = ("patient", "date_of_exam", "examination", "batch", "status", "is_deleted")
    search_fields = ("patient__name", "patient__code", "case_number")
