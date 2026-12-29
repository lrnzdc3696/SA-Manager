"""
Turns a UAResult into the clinic's printed report (long paper, 8.5 x 13 in)
and saves the PDF. The drawing itself lives in layout.py.
"""
import os
from datetime import datetime

from apps.settings_app.models import SystemSettings
from apps.core.folders import resolve_pdf_folder
from apps.core.naming import build_name

# Model field -> label, for findings that are not on the standard sheet.
EXTRA_FINDINGS = {
    "wbc_clumps": "WBC in Clumps",
    "uric_acid_crystals": "Uric Acid Crystals",
    "wbc_casts": "WBC Casts",
    "rbc_casts": "RBC Casts",
    "calcium_oxalate_crystals": "Calcium Oxalate Crystals",
    "triple_phosphate_crystals": "Triple Phosphate Crystals",
    "ammonium_biurates": "Ammonium Biurates",
    "hyaline_casts": "Hyaline Casts",
    "dysmorphic_rbcs": "Dysmorphic RBCs",
}


class PdfGenerationError(Exception):
    """Raised when the PDF library isn't installed, or the file can't be written."""


def _report_data(ua):
    clinic = SystemSettings.load()
    d = ua.date_received
    extra = [(label, getattr(ua, field)) for field, label in EXTRA_FINDINGS.items() if getattr(ua, field)]
    extra += list((ua.custom_fields or {}).items())
    data = {
        "name": ua.name.upper(),
        "age": f"{ua.age} Y/O",
        "sex": ua.get_sex_display().upper(),
        "physician": ua.physician_name.upper(),
        "date_received": f"{d.month}/{d.day}/{d.year}" if d else "",
        "amorphous_urates": ua.amorphous_urates_crystals,
        "extra": extra,
    }
    for field in ("ph", "sugar", "protein", "specific_gravity", "pus_cells",
                  "red_blood_cells", "mucous_thread", "epithelial_cells", "bacteria"):
        data[field] = getattr(ua, field)
    for field in ("clinic_name", "clinic_address", "clinic_tel", "medtech_name",
                  "medtech_license_no", "physician_name", "physician_license_no"):
        data[field] = getattr(clinic, field)
    return data


def build_ua_pdf(ua_result):
    """Return the report as PDF bytes (nothing written to disk)."""
    try:
        from .layout import render_ua_pdf
    except ImportError as exc:
        raise PdfGenerationError("reportlab isn't installed. Run: pip install reportlab") from exc
    try:
        return render_ua_pdf(_report_data(ua_result))
    except ValueError as exc:
        raise PdfGenerationError(str(exc)) from exc


def ua_file_name(ua, settings_obj=None):
    settings_obj = settings_obj or SystemSettings.load()
    return build_name(settings_obj.urine_name_template, [ua.date_received], [ua.name],
                      [ua.patient.code] if ua.patient else [], fallback=f"UA {ua.pk}")


def generate_ua_pdf(ua_result):
    content = build_ua_pdf(ua_result)

    settings_obj = SystemSettings.load()
    year = ua_result.date_received.year if ua_result.date_received else datetime.now().year
    folder = os.path.join(resolve_pdf_folder(settings_obj.pdf_root_folder), "UA", str(year))

    try:
        os.makedirs(folder, exist_ok=True)
    except OSError as exc:
        raise PdfGenerationError(f"Couldn't create folder {folder!r}: {exc}") from exc

    base = ua_file_name(ua_result, settings_obj)
    filename, number = f"{base}.pdf", 2
    filepath = os.path.join(folder, filename)
    # Never overwrite another result's file that happens to share the name.
    while os.path.exists(filepath) and filepath != ua_result.pdf_path:
        filename, number = f"{base} {number}.pdf", number + 1
        filepath = os.path.join(folder, filename)

    try:
        with open(filepath, "wb") as f:
            f.write(content)
    except OSError as exc:
        raise PdfGenerationError(f"Couldn't write PDF to {filepath!r}: {exc}") from exc

    ua_result.pdf_path = filepath
    ua_result.pdf_filename = filename
    ua_result.save(update_fields=["pdf_path", "pdf_filename"])
    return filepath
