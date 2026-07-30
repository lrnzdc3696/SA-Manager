from django.urls import path
from . import views

app_name = "ua"

urlpatterns = [
    path("", views.ua_list, name="list"),
    path("new/", views.ua_create, name="create"),
    path("<int:pk>/", views.ua_detail, name="detail"),
    path("<int:pk>/edit/", views.ua_update, name="update"),
    path("<int:pk>/delete/", views.ua_delete, name="delete"),
    path("<int:pk>/restore/", views.ua_restore, name="restore"),
    path("<int:pk>/permanent-delete/", views.ua_permanent_delete, name="permanent_delete"),
    path("<int:pk>/print/", views.ua_print, name="print"),
    path("<int:pk>/pdf/", views.ua_download_pdf, name="download_pdf"),
]
