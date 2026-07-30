import csv
import io
import json
import re
from datetime import datetime

from django.contrib import messages
from django.core.paginator import Paginator
from django.core.exceptions import ValidationError
from django.db.models import CharField, Q
from django.db.models.functions import Cast
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import Patient
from apps.core.models import log_action
from .forms import PatientForm
from apps.accounts.decorators import admin_required

SORT_COLUMNS = {
    "code": ("code_asc", "code_desc", "code", "-code"),
    "name": ("name_asc", "name_desc", "name", "-name"),
    "birthday": ("birthday_asc", "birthday_desc", "birthday", "-birthday"),
}
SORT_ORDER_BY = {
    "code_asc": "code", "code_desc": "-code",
    "name_asc": "name", "name_desc": "-name",
    "birthday_asc": "birthday", "birthday_desc": "-birthday",
}

RANGE_PATTERN = re.compile(r"^\s*(\d+)\s*-\s*(\d+)\s*$")
MORE_FIELDS = ["civil_status", "contact_number", "address", "email_address", "occupation"]


def _build_sort_links(request, sort_key):
    """
    Builds a {column: {"url": ..., "arrow": "asc"|"desc"|None}} map used by
    the clickable column-header sort icons. Preserves every other query
    param (q, status, registered_today) and resets page to 1.
    """
    links = {}
    for col, (asc_key, desc_key, _, _f) in SORT_COLUMNS.items():
        if sort_key == asc_key:
            next_key, arrow = desc_key, "asc"
        elif sort_key == desc_key:
            next_key, arrow = asc_key, "desc"
        else:
            next_key, arrow = asc_key, None
        params = request.GET.copy()
        params["sort"] = next_key
        params["page"] = 1
        links[col] = {"url": f"?{params.urlencode()}", "arrow": arrow}
    return links


def patient_list(request):
    """
    Main patient search/list page.

    Supports:
      ?q=                   partial match on name OR code (substring), OR a
                            code range typed directly as "2600-2700"
      ?sort=                 code_asc|code_desc|name_asc|name_desc|birthday_asc|birthday_desc
      ?status=              "" | in | out | missing
      ?registered_today=1   shortcut used by the dashboard's "Today's Patients" card

    Requests with X-Requested-With: XMLHttpRequest get back just the results
    partial (table + pagination), which powers dynamic/live search without a
    full page reload.
    """
    query = request.GET.get("q", "").strip()
    sort_key = request.GET.get("sort", "code_asc")
    status_filter = request.GET.get("status", "").strip()
    registered_today = request.GET.get("registered_today") == "1"

    patients = Patient.objects.annotate(code_str=Cast("code", output_field=CharField()))

    range_match = RANGE_PATTERN.match(query) if query else None
    if range_match:
        low, high = int(range_match.group(1)), int(range_match.group(2))
        if low > high:
            low, high = high, low
        patients = patients.filter(code__gte=low, code__lte=high)
    elif query:
        patients = patients.filter(Q(code_str__icontains=query) | Q(name__icontains=query))

    if status_filter in ("in", "out", "missing"):
        patients = patients.filter(file_status=status_filter)

    if registered_today:
        patients = patients.filter(date_registered=timezone.localdate())

    patients = patients.order_by(SORT_ORDER_BY.get(sort_key, "code"))

    paginator = Paginator(patients, 25)
    page_obj = paginator.get_page(request.GET.get("page"))

    context = {
        "page_obj": page_obj,
        "query": query if not range_match else "",
        "raw_query": query,
        "sort_key": sort_key,
        "status_filter": status_filter,
        "registered_today": registered_today,
        "sort_links": _build_sort_links(request, sort_key),
    }

    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return render(request, "patients/_results.html", context)
    return render(request, "patients/list.html", context)


def patient_create(request):
    if request.method == "POST":
        form = PatientForm(request.POST)
        if form.is_valid():
            patient = form.save()
            messages.success(request, f"Patient {patient.code} - {patient.name} created.")
            if request.POST.get("action") == "add_another":
                return redirect("patients:create")
            return redirect("patients:detail", pk=patient.pk)
    else:
        form = PatientForm(initial={"file_status": "in"})
    return render(request, "patients/form.html", {"form": form, "mode": "create", "more_fields": MORE_FIELDS})


def patient_update(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    if request.method == "POST":
        form = PatientForm(request.POST, instance=patient)
        if form.is_valid():
            form.save()
            messages.success(request, f"Patient {patient.code} updated.")
            return redirect("patients:detail", pk=patient.pk)
    else:
        form = PatientForm(instance=patient)
    return render(request, "patients/form.html", {"form": form, "mode": "edit", "patient": patient, "more_fields": MORE_FIELDS})


def patient_detail(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    return render(request, "patients/detail.html", {"patient": patient})


def patient_print(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    return render(request, "patients/print.html", {"patient": patient})


def patient_autocomplete(request):
    """
    Used by the UA (and later X-ray) creation forms: as the user types a
    patient's name or code, this returns matches plus enough info to
    auto-fill the form — including the requesting physician, matched via
    the patient's computed age against the Doctor age-range table.
    """
    from apps.settings_app.models import SystemSettings  # local import avoids a circular import at module load time

    query = request.GET.get("q", "").strip()
    if len(query) < 1:
        return JsonResponse({"results": []})

    patients = Patient.objects.annotate(code_str=Cast("code", output_field=CharField())).filter(
        Q(code_str__icontains=query) | Q(name__icontains=query)
    )[:10]

    results = []
    for p in patients:
        doctor = SystemSettings.load().doctor_for_age(p.age) if p.age is not None else None
        results.append({
            "id": p.pk,
            "code": p.code,
            "name": p.name,
            "sex": p.sex,
            "age": p.age,
            "birthday": p.birthday.isoformat() if p.birthday else None,
            "doctor_id": doctor.pk if doctor else None,
            "doctor_name": str(doctor) if doctor else None,
        })
    return JsonResponse({"results": results})


@require_POST
def patient_delete(request, pk):
    """Soft delete only — permanent deletion is a separate Admin-only action (Trash System, Phase 6)."""
    patient = get_object_or_404(Patient, pk=pk)
    patient.soft_delete()
    log_action(request, "delete", "Patient", f"{patient.code} - {patient.name}")
    messages.success(request, f"Patient {patient.code} moved to Trash.")
    return redirect("patients:list")


@admin_required
@require_POST
def patient_restore(request, pk):
    patient = get_object_or_404(Patient.all_objects, pk=pk)
    patient.restore()
    log_action(request, "restore", "Patient", f"{patient.code} - {patient.name}")
    messages.success(request, f"Patient {patient.code} restored.")
    return redirect("core:trash")


@admin_required
@require_POST
def patient_permanent_delete(request, pk):
    patient = get_object_or_404(Patient.all_objects, pk=pk)
    code = patient.code
    log_action(request, "permanent_delete", "Patient", f"{code} - {patient.name}")
    patient.delete()
    messages.success(request, f"Patient {code} permanently deleted.")
    return redirect("core:trash")


FILE_OUT_SORT_COLUMNS = {
    "code": ("code_asc", "code_desc"),
    "name": ("name_asc", "name_desc"),
    "birthday": ("birthday_asc", "birthday_desc"),
    "status_changed_at": ("filed_out_asc", "filed_out_desc"),
}
FILE_OUT_ORDER_BY = {
    "code_asc": "code", "code_desc": "-code",
    "name_asc": "name", "name_desc": "-name",
    "birthday_asc": "birthday", "birthday_desc": "-birthday",
    "filed_out_asc": "status_changed_at", "filed_out_desc": "-status_changed_at",
}


def _build_generic_sort_links(request, sort_key, columns):
    links = {}
    for col, (asc_key, desc_key) in columns.items():
        if sort_key == asc_key:
            next_key, arrow = desc_key, "asc"
        elif sort_key == desc_key:
            next_key, arrow = asc_key, "desc"
        else:
            next_key, arrow = asc_key, None
        params = request.GET.copy()
        params["sort"] = next_key
        params["page"] = 1
        links[col] = {"url": f"?{params.urlencode()}", "arrow": arrow}
    return links


def file_out_list(request):
    """
    Patients whose physical file is currently out of storage — searchable, sortable, paginated.

    ?when=today   -> only files filed out today (matches the dashboard's "Today's Patient Count")
    ?when=prior   -> only files filed out before today (matches the dashboard's "For Filing")
    (no ?when)    -> everything currently out, regardless of when
    """
    query = request.GET.get("q", "").strip()
    sort_key = request.GET.get("sort", "filed_out_desc")
    when = request.GET.get("when", "")

    patients = Patient.objects.filter(file_status="out").annotate(
        code_str=Cast("code", output_field=CharField())
    )

    if when == "today":
        patients = patients.filter(status_changed_at__date=timezone.localdate())
    elif when == "prior":
        patients = patients.exclude(status_changed_at__date=timezone.localdate())

    if query:
        patients = patients.filter(Q(code_str__icontains=query) | Q(name__icontains=query))

    patients = patients.order_by(FILE_OUT_ORDER_BY.get(sort_key, "-status_changed_at"))

    paginator = Paginator(patients, 25)
    page_obj = paginator.get_page(request.GET.get("page"))

    context = {
        "page_obj": page_obj,
        "query": query,
        "raw_query": query,
        "sort_key": sort_key,
        "when": when,
        "sort_links": _build_generic_sort_links(request, sort_key, FILE_OUT_SORT_COLUMNS),
    }

    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return render(request, "patients/_file_out_results.html", context)
    return render(request, "patients/file_out.html", context)


@require_POST
def file_out_return(request, pk):
    """Marks a file as returned (back to File In)."""
    patient = get_object_or_404(Patient, pk=pk)
    patient.file_status = "in"
    patient.status_changed_at = timezone.now()
    patient.save(update_fields=["file_status", "status_changed_at"])
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return JsonResponse({"ok": True, "file_status": "in", "file_status_label": "File In"})
    messages.success(request, f"Patient {patient.code}'s file marked as returned.")
    return redirect("patients:file_out_list")


def _clipboard_text(patient):
    """
    Fixed-spacing format per feedback:
    <code>      <name>    <YYYY-M-D>
    (6 spaces between code and name, 4 spaces between name and date;
    date is NOT zero-padded, matching the example given: "1988-3-24")
    """
    if patient.birthday:
        b = patient.birthday
        date_text = f"{b.year}-{b.month}-{b.day}"
    else:
        date_text = "—"
    return f"{patient.code}{' ' * 6}{patient.name}{' ' * 4}{date_text}"


@require_POST
def copy_patient_info(request, pk):
    """Copy-only action: returns the clipboard payload without changing file status."""
    patient = get_object_or_404(Patient, pk=pk)
    return JsonResponse({"ok": True, "clipboard_text": _clipboard_text(patient)})


@require_POST
def copy_and_file_out(request, pk):
    """Copies patient info AND flips file_status to 'out'."""
    patient = get_object_or_404(Patient, pk=pk)
    clipboard_text = _clipboard_text(patient)

    patient.file_status = "out"
    patient.status_changed_at = timezone.now()
    patient.save(update_fields=["file_status", "status_changed_at"])

    return JsonResponse({
        "ok": True,
        "clipboard_text": clipboard_text,
        "file_status": "out",
        "file_status_label": "File Out",
    })


# --- Testing utility -------------------------------------------------------
# NOTE: this is a developer/testing convenience for quickly seeding patients
# during development. It bypasses the normal one-at-a-time form UX on purpose.
# Consider restricting this to Admin Mode (or removing it) before the clinic
# starts using the system in production, since it can bulk-write records.

JSON_DATE_FORMATS = ["%Y-%m-%d", "%m/%d/%Y", "%B %d, %Y"]
SEX_MAP = {"male": "M", "female": "F", "m": "M", "f": "F"}


def _parse_birthday(value, formats):
    if not value:
        return None
    for fmt in formats:
        try:
            return datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            continue
    raise ValidationError(f"Unrecognized date format: {value!r}.")


def _normalize_sex(value):
    return SEX_MAP.get((value or "").strip().lower(), "")


def _create_one(code, name, sex="", birthday=None, **extra):
    patient = Patient(code=code, name=name, sex=sex, birthday=birthday, **extra)
    patient.full_clean()
    patient.save()
    return patient


@require_POST
def batch_create_process_chunk(request):
    """
    AJAX: processes one chunk of already-parsed patient dicts — sent by the
    Batch Create page's JS, which reads the file/JSON client-side and splits
    it into chunks so the page can show live "X of Y processed" progress
    instead of one long silent request.

    Expects: {"rows": [{"code":.., "name":.., "birthday":.., "sex":.., ...}, ...]}
    Each row may include "_row_number" (echoed back for the results table).
    """
    try:
        payload = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "Malformed request."}, status=400)

    rows = payload.get("rows", [])
    results = []
    created_count = 0

    for row in rows:
        row_label = row.get("_row_number", "?")
        try:
            birthday = _parse_birthday(row.get("birthday"), JSON_DATE_FORMATS + ["%m/%d/%Y"])
            patient = _create_one(
                code=int(row["code"]), name=row["name"],
                sex=_normalize_sex(row.get("sex", "")),
                birthday=birthday,
                address=row.get("address", ""),
                email_address=row.get("email_address", ""),
                occupation=row.get("occupation", ""),
                contact_number=row.get("contact_number", ""),
                civil_status=row.get("civil_status", ""),
            )
            created_count += 1
            results.append({"row": row_label, "ok": True, "detail": f"Created {patient.code} - {patient.name}"})
        except KeyError as exc:
            results.append({"row": row_label, "ok": False, "detail": f"Missing required field: {exc}"})
        except (ValueError, TypeError):
            results.append({"row": row_label, "ok": False, "detail": f"Invalid code: {row.get('code')!r}"})
        except ValidationError as exc:
            results.append({"row": row_label, "ok": False, "detail": "; ".join(exc.messages)})
        except Exception as exc:  # noqa: BLE001 — keep the batch going, report the row error
            results.append({"row": row_label, "ok": False, "detail": str(exc)})

    return JsonResponse({"results": results, "created": created_count})


def batch_create_patients(request):
    """
    Two supported input modes (either one, or both — file takes priority if present):

    1. JSON textarea — array or single object of patient dicts. Only "code" and
       "name" are required per row.
       [
         {"code": 1001, "name": "Juan Dela Cruz", "sex": "M", "birthday": "1990-01-05"},
         {"code": 1002, "name": "Maria Santos"}
       ]

    2. .txt/.csv file upload — pipe-delimited rows, one patient per line:
       CODE|Name|MM/DD/YYYY|Sex
       26294|VALERIO, RICARDO JR.|01/04/1978|Male
    """
    results = []
    raw_text = ""
    summary = None

    if request.method == "POST":
        uploaded_file = request.FILES.get("file")

        if uploaded_file:
            created_count = 0
            content = uploaded_file.read().decode("utf-8-sig", errors="replace")
            reader = csv.reader(io.StringIO(content), delimiter="|")
            row_count = 0
            for i, row in enumerate(reader, start=1):
                if not row or not "".join(row).strip():
                    continue  # skip blank lines
                row_count += 1
                try:
                    if len(row) < 2:
                        raise ValidationError("Expected at least CODE|Name.")
                    code_raw, name = row[0].strip(), row[1].strip()
                    birthday_raw = row[2].strip() if len(row) > 2 else ""
                    sex_raw = row[3].strip() if len(row) > 3 else ""

                    birthday = _parse_birthday(birthday_raw, ["%m/%d/%Y", "%Y-%m-%d"])
                    patient = _create_one(
                        code=int(code_raw), name=name,
                        sex=_normalize_sex(sex_raw), birthday=birthday,
                    )
                    created_count += 1
                    results.append({"row": i, "ok": True, "detail": f"Created {patient.code} - {patient.name}"})
                except ValueError:
                    results.append({"row": i, "ok": False, "detail": f"Invalid code: {row[0]!r}"})
                except ValidationError as exc:
                    results.append({"row": i, "ok": False, "detail": "; ".join(exc.messages)})
                except Exception as exc:  # noqa: BLE001 — keep the batch going, report the row error
                    results.append({"row": i, "ok": False, "detail": str(exc)})

            summary = {"total": row_count, "created": created_count, "failed": row_count - created_count}
            if created_count:
                messages.success(request, f"Created {created_count} of {row_count} patient(s) from file.")
            if summary["failed"]:
                messages.error(request, f"{summary['failed']} row(s) failed — see the table below for details.")

        else:
            raw_text = request.POST.get("payload", "")
            if raw_text.strip():
                try:
                    data = json.loads(raw_text)
                except json.JSONDecodeError as exc:
                    messages.error(request, f"Invalid JSON: {exc}")
                    data = None

                if data is not None:
                    rows = data if isinstance(data, list) else [data]
                    created_count = 0
                    for i, row in enumerate(rows, start=1):
                        try:
                            birthday = _parse_birthday(row.get("birthday"), JSON_DATE_FORMATS)
                            patient = _create_one(
                                code=row["code"], name=row["name"],
                                sex=row.get("sex", ""), birthday=birthday,
                                address=row.get("address", ""),
                                email_address=row.get("email_address", ""),
                                occupation=row.get("occupation", ""),
                                contact_number=row.get("contact_number", ""),
                                civil_status=row.get("civil_status", ""),
                            )
                            created_count += 1
                            results.append({"row": i, "ok": True, "detail": f"Created {patient.code} - {patient.name}"})
                        except KeyError as exc:
                            results.append({"row": i, "ok": False, "detail": f"Missing required field: {exc}"})
                        except ValidationError as exc:
                            results.append({"row": i, "ok": False, "detail": "; ".join(exc.messages)})
                        except Exception as exc:  # noqa: BLE001
                            results.append({"row": i, "ok": False, "detail": str(exc)})

                    summary = {"total": len(rows), "created": created_count, "failed": len(rows) - created_count}
                    if created_count:
                        messages.success(request, f"Created {created_count} of {len(rows)} patient(s).")
                    if summary["failed"]:
                        messages.error(request, f"{summary['failed']} row(s) failed — see the table below for details.")

    return render(request, "patients/batch_create.html", {"results": results, "raw_text": raw_text, "summary": summary})
