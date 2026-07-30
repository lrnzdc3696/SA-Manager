from django.urls import path
from . import views

app_name = "core"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("trash/", views.trash_view, name="trash"),
    path("activity/", views.activity_log, name="activity_log"),
    path("analytics/", views.analytics_view, name="analytics"),
]
