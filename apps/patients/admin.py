from django.contrib import admin
from .models import Patient


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "birthday", "sex", "is_deleted")
    search_fields = ("code", "name")
    list_filter = ("sex", "is_deleted")

    def get_queryset(self, request):
        # The default manager hides trashed rows; the admin should show everything.
        return Patient.all_objects.all()
