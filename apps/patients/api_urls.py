from django.urls import path
from . import views

app_name = "patients_api"

urlpatterns = [
    path("patients/autocomplete/", views.patient_autocomplete, name="autocomplete"),
]
