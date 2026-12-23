from django.urls import path
from . import views

app_name = "core"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("settings/trash/", views.trash_view, name="trash"),
    path("settings/activity/", views.activity_log, name="activity_log"),
]
