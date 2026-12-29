from django.urls import path
from . import views

app_name = "backups"

urlpatterns = [
    path("download-now/", views.backup_download_now, name="download_now"),
    path("", views.backup_list, name="list"),
    path("create/", views.backup_create, name="create"),
    path("<int:pk>/download/", views.backup_download, name="download"),
    path("restore/", views.backup_restore, name="restore"),
]
