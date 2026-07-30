from django.urls import path
from . import views

app_name = "patients"

urlpatterns = [
    path("", views.patient_list, name="list"),
    path("new/", views.patient_create, name="create"),
    path("<int:pk>/", views.patient_detail, name="detail"),
    path("<int:pk>/edit/", views.patient_update, name="update"),
    path("<int:pk>/delete/", views.patient_delete, name="delete"),
    path("<int:pk>/restore/", views.patient_restore, name="restore"),
    path("<int:pk>/permanent-delete/", views.patient_permanent_delete, name="permanent_delete"),
    path("<int:pk>/print/", views.patient_print, name="print"),
    path("<int:pk>/copy/", views.copy_patient_info, name="copy_info"),
    path("<int:pk>/copy-and-file-out/", views.copy_and_file_out, name="copy_and_file_out"),

    path("file-out/", views.file_out_list, name="file_out_list"),
    path("file-out/<int:pk>/return/", views.file_out_return, name="file_out_return"),

    path("batch-create/", views.batch_create_patients, name="batch_create"),
    path("batch-create/process/", views.batch_create_process_chunk, name="batch_create_process"),
]
