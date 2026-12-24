from django.urls import path
from . import views

app_name = "xray"

urlpatterns = [
    path("", views.xray_list, name="list"),
    path("new/", views.xray_create, name="create"),
    path("parse/", views.xray_parse, name="parse"),
    path("save/", views.xray_save, name="save"),
    path("bulk/", views.xray_bulk_action, name="bulk"),
    path("edit-group/", views.xray_group_edit, name="group_edit"),
    path("<int:pk>/", views.xray_detail, name="detail"),
    path("<int:pk>/edit/", views.xray_update, name="update"),
    path("<int:pk>/delete/", views.xray_delete, name="delete"),
    path("<int:pk>/restore/", views.xray_restore, name="restore"),
    path("<int:pk>/permanent-delete/", views.xray_permanent_delete, name="permanent_delete"),
]
