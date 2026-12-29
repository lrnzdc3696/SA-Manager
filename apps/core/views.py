from django.core.paginator import Paginator
from django.shortcuts import render
from django.utils import timezone
from apps.patients.models import Patient
from apps.accounts.decorators import admin_required
from .models import AuditLog
from apps.patients.skipped import skipped_ranges, skipped_total


def dashboard(request):
    """
    SA Manager dashboard: headline counts, analytics charts and system status.
    Available in both Staff Mode and Admin Mode — everything here is read-only.
    """
    from django.db.models import Count
    from django.db.models.functions import TruncMonth
    from apps.ua.models import UAResult
    from apps.xray.models import XRayResult
    from apps.settings_app.models import SystemSettings
    from apps.settings_app.crypto import decrypt_value

    today = timezone.localdate()
    six_months_ago = _add_months(today, -5)
    months = [_add_months(six_months_ago, i) for i in range(6)]

    def monthly_counts(queryset, date_field):
        rows = (
            queryset.filter(**{f"{date_field}__gte": six_months_ago})
            .annotate(month=TruncMonth(date_field))
            .values("month")
            .annotate(total=Count("id"))
            .order_by("month")
        )
        by_month = {row["month"].strftime("%Y-%m"): row["total"] for row in rows}
        return [by_month.get(month.strftime("%Y-%m"), 0) for month in months]

    total_patients = Patient.objects.count()
    total_ua = UAResult.objects.count()
    total_xray = XRayResult.objects.count()

    age_groups = {"0–17": 0, "18–39": 0, "40–59": 0, "60+": 0, "Unknown": 0}
    for patient in Patient.objects.only("birthday").iterator():
        age = patient.age
        if age is None:
            group = "Unknown"
        elif age <= 17:
            group = "0–17"
        elif age <= 39:
            group = "18–39"
        elif age <= 59:
            group = "40–59"
        else:
            group = "60+"
        age_groups[group] += 1

    male = Patient.objects.filter(sex="M").count()
    female = Patient.objects.filter(sex="F").count()

    doctor_workload = list(
        UAResult.objects.exclude(physician_name="")
        .values("physician_name")
        .annotate(total=Count("id"))
        .order_by("-total")[:8]
    )

    chart_data = {
        "monthly": {
            "labels": [month.strftime("%b %Y") for month in months],
            "patients": monthly_counts(Patient.objects, "date_registered"),
            "ua": monthly_counts(UAResult.objects, "date_received"),
            "xray": monthly_counts(XRayResult.objects, "date_of_exam"),
        },
        "sex": {
            "labels": ["Male", "Female", "Not specified"],
            "values": [male, female, total_patients - male - female],
        },
        "reports": {"labels": ["UA", "X-ray"], "values": [total_ua, total_xray]},
        "ages": {"labels": list(age_groups), "values": list(age_groups.values())},
        "doctors": {
            "labels": [row["physician_name"] for row in doctor_workload],
            "values": [row["total"] for row in doctor_workload],
        },
    }

    # System Status — is initial setup actually complete?
    settings_obj = SystemSettings.load()
    system_status = {
        "groq_key_set": bool(decrypt_value(settings_obj.grok_api_key_encrypted)),
        "pedia_doctor_set": bool(settings_obj.pedia_doctor_name),
        "adult_doctor_set": bool(settings_obj.adult_doctor_name),
    }

    gaps = skipped_ranges()

    context = {
        "skipped_total": skipped_total(gaps),
        "skipped_first": gaps[:12],
        "skipped_more": max(len(gaps) - 12, 0),
        "total_patients": total_patients,
        "highest_patient": Patient.objects.order_by("-code").first(),
        "registered_today_count": Patient.objects.filter(date_registered=today).count(),
        "total_ua": total_ua,
        "total_xray": total_xray,
        "chart_data": chart_data,
        "monthly_rows": zip(
            chart_data["monthly"]["labels"], chart_data["monthly"]["patients"],
            chart_data["monthly"]["ua"], chart_data["monthly"]["xray"],
        ),
        "sex_rows": zip(chart_data["sex"]["labels"], chart_data["sex"]["values"]),
        "age_rows": age_groups.items(),
        "doctor_workload": doctor_workload,
        "system_status": system_status,
    }
    return render(request, "core/dashboard.html", context)


def activity_log(request):
    """Staff + Admin can both read the audit trail — it's informational, nothing here mutates data."""
    logs = AuditLog.objects.all()
    paginator = Paginator(logs, 50)
    page_obj = paginator.get_page(request.GET.get("page"))
    return render(request, "core/activity_log.html", {"page_obj": page_obj})


def _add_months(d, n):
    """Plain month arithmetic — avoids adding python-dateutil as a dependency."""
    month = d.month - 1 + n
    year = d.year + month // 12
    month = month % 12 + 1
    return d.replace(year=year, month=month, day=1)


@admin_required
def trash_view(request):
    """
    Admin-only. Aggregates soft-deleted Patients, UA Results, and X-ray
    Results in one place, with Restore and Permanent Delete actions.
    """
    from apps.ua.models import UAResult
    from apps.xray.models import XRayResult

    context = {
        "deleted_patients": Patient.all_objects.filter(is_deleted=True).order_by("-deleted_at"),
        "deleted_ua": UAResult.all_objects.filter(is_deleted=True).select_related("patient").order_by("-deleted_at"),
        "deleted_xray": XRayResult.all_objects.filter(is_deleted=True).select_related("patient").order_by("-deleted_at"),
    }
    return render(request, "core/trash.html", context)
