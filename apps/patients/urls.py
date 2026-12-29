from django.urls import path
from . import views

app_name = "patients"

urlpatterns = [
    path("", views.patient_list, name="list"),
    path("new/", views.patient_create, name="create"),
    path("skipped/", views.skipped_codes, name="skipped"),
    path("<int:pk>/", views.patient_detail, name="detail"),
    path("<int:pk>/edit/", views.patient_update, name="update"),
    path("<int:pk>/delete/", views.patient_delete, name="delete"),
    path("<int:pk>/restore/", views.patient_restore, name="restore"),
    path("<int:pk>/permanent-delete/", views.patient_permanent_delete, name="permanent_delete"),
    path("<int:pk>/print/", views.patient_print, name="print"),
    path("<int:pk>/copy/", views.copy_patient_info, name="copy_info"),
    path("batch-create/", views.batch_create_patients, name="batch_create"),
    path("batch-create/process/", views.batch_create_process_chunk, name="batch_create_process"),
]
