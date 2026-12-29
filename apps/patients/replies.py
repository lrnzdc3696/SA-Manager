"""The text sent back for a patient by the chat lookup and the API."""
from apps.settings_app.models import SystemSettings


def short_date(day):
    return f"{day.year}-{day.month}-{day.day}" if day else "\u2014"


def patient_reply(patient, template=None):
    template = template or SystemSettings.load().reply_template
    values = {"code": str(patient.code), "name": patient.name, "birthday": short_date(patient.birthday)}
    for key, value in values.items():
        template = template.replace("{" + key + "}", value)
    return template.replace("\r\n", "\n")
