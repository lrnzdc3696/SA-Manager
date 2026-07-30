from django.core.paginator import Paginator
from django.shortcuts import render
from django.utils import timezone
from apps.patients.models import Patient
from apps.accounts.decorators import admin_required
from .models import AuditLog


def dashboard(request):
    """
    SA Manager dashboard.
    Available in both Staff Mode and Admin Mode — Recent Activity, Recent
    Generated Reports, and System Status are all staff-visible now (only
    mutating actions like Settings/Trash stay Admin-only).

    "Today's Patient Count" = files filed OUT today (status_changed_at is today).
    "For Filing" = files still out, but filed out on a day before today.
    """
    from apps.ua.models import UAResult
    from apps.xray.models import XRayResult
    from apps.accounts.models import Doctor
    from apps.settings_app.models import SystemSettings
    from apps.settings_app.crypto import decrypt_value

    today = timezone.localdate()

    total_patients = Patient.objects.count()
    highest_patient = Patient.objects.order_by("-code").first()

    filed_out_today_count = Patient.objects.filter(
        file_status="out", status_changed_at__date=today
    ).count()
    for_filing_count = Patient.objects.filter(file_status="out").exclude(
        status_changed_at__date=today
    ).count()

    # Recent Generated Reports — latest UA + X-ray results, interleaved by
    # creation time, newest first.
    recent_ua = list(UAResult.objects.select_related("patient").order_by("-created_at")[:5])
    recent_xray = list(XRayResult.objects.select_related("patient").order_by("-created_at")[:5])
    recent_reports = sorted(
        [{"kind": "UA", "obj": r} for r in recent_ua] + [{"kind": "X-ray", "obj": r} for r in recent_xray],
        key=lambda row: row["obj"].created_at,
        reverse=True,
    )[:6]

    # System Status — is initial setup actually complete?
    settings_obj = SystemSettings.load()
    active_doctors = Doctor.objects.filter(is_active=True)
    system_status = {
        "groq_key_set": bool(decrypt_value(settings_obj.grok_api_key_encrypted)),
        "doctors_count": active_doctors.count(),
        "pedia_doctor_set": bool(settings_obj.current_pedia_doctor_id),
        "adult_doctor_set": bool(settings_obj.current_adult_doctor_id),
    }

    context = {
        "total_patients": total_patients,
        "highest_patient": highest_patient,
        "for_filing_count": for_filing_count,
        "filed_out_today_count": filed_out_today_count,
        "recent_activity": AuditLog.objects.all()[:6],
        "recent_reports": recent_reports,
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


def analytics_view(request):
    """
    Lightweight analytics: patient registrations, UA results, and X-ray
    results per month for the last 6 months, plus UA workload by doctor.
    Staff + Admin can both view — read-only reporting.
    """
    from django.db.models import Count
    from django.db.models.functions import TruncMonth
    from apps.ua.models import UAResult
    from apps.xray.models import XRayResult
    from apps.accounts.models import Doctor

    today = timezone.localdate()
    six_months_ago = _add_months(today, -5)

    def monthly_counts(queryset, date_field):
        rows = (
            queryset.filter(**{f"{date_field}__gte": six_months_ago})
            .annotate(month=TruncMonth(date_field))
            .values("month")
            .annotate(total=Count("id"))
            .order_by("month")
        )
        by_month = {row["month"].strftime("%Y-%m"): row["total"] for row in rows}
        result = []
        cursor = six_months_ago
        for _ in range(6):
            key = cursor.strftime("%Y-%m")
            result.append({"label": cursor.strftime("%b %Y"), "count": by_month.get(key, 0)})
            cursor = _add_months(cursor, 1)
        return result

    patient_trend = monthly_counts(Patient.objects, "date_registered")
    ua_trend = monthly_counts(UAResult.objects, "date_received")
    xray_trend = monthly_counts(XRayResult.objects, "date_of_exam")

    def scale(trend):
        peak = max((row["count"] for row in trend), default=0) or 1
        for row in trend:
            row["pct"] = round((row["count"] / peak) * 100)
        return trend

    doctor_workload = (
        UAResult.objects.filter(requesting_physician__isnull=False)
        .values("requesting_physician__name")
        .annotate(total=Count("id"))
        .order_by("-total")[:8]
    )

    context = {
        "patient_trend": scale(patient_trend),
        "ua_trend": scale(ua_trend),
        "xray_trend": scale(xray_trend),
        "doctor_workload": doctor_workload,
        "total_patients": Patient.objects.count(),
        "total_ua": UAResult.objects.count(),
        "total_xray": XRayResult.objects.count(),
        "total_doctors": Doctor.objects.filter(is_active=True).count(),
    }
    return render(request, "core/analytics.html", context)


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
