from django.urls import path
from . import views

app_name = "api_keys"

urlpatterns = [
    path("", views.key_list, name="list"),
    path("<int:pk>/", views.key_edit, name="edit"),
    path("<int:pk>/delete/", views.key_delete, name="delete"),
]
