from django.contrib import admin
from .models import XRayResult, XRayBatch, XRayShortcut, Abbreviation


@admin.register(XRayBatch)
class XRayBatchAdmin(admin.ModelAdmin):
    list_display = ("pk", "created_at", "notes")


@admin.register(XRayResult)
class XRayResultAdmin(admin.ModelAdmin):
    list_display = ("patient", "date_of_exam", "examination", "batch", "status", "is_deleted")
    search_fields = ("patient__name", "patient__code", "case_number")


@admin.register(XRayShortcut)
class XRayShortcutAdmin(admin.ModelAdmin):
    list_display = ("label",)


@admin.register(Abbreviation)
class AbbreviationAdmin(admin.ModelAdmin):
    list_display = ("short_form", "long_form")
