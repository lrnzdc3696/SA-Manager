"""
Renders a UAResult to the clinic's letterhead layout and produces a PDF file.

Uses xhtml2pdf (pure Python, no system DLL dependencies) as the primary
engine — this avoids the WeasyPrint + GTK/Cairo/Pango native-library install
pain on Windows (the "libgobject-2.0-0" error). See docs/SETUP.md.
"""
import os
from datetime import datetime
from io import BytesIO

from django.template.loader import render_to_string
from apps.settings_app.models import SystemSettings


class PdfGenerationError(Exception):
    """Raised when the PDF library isn't installed, or the file can't be written."""


def render_ua_report_html(ua_result):
    context = {
        "ua": ua_result,
        "clinic": SystemSettings.load(),
    }
    return render_to_string("ua/report.html", context)


def generate_ua_pdf(ua_result):
    html_string = render_ua_report_html(ua_result)

    try:
        from xhtml2pdf import pisa
    except ImportError as exc:
        raise PdfGenerationError(
            "xhtml2pdf isn't installed. Run: pip install xhtml2pdf"
        ) from exc

    settings_obj = SystemSettings.load()
    year = ua_result.date_received.year if ua_result.date_received else datetime.now().year
    folder = os.path.join(settings_obj.pdf_root_folder, "UA", str(year))

    try:
        os.makedirs(folder, exist_ok=True)
    except OSError as exc:
        raise PdfGenerationError(f"Couldn't create folder {folder!r}: {exc}") from exc

    filename = f"UA_{ua_result.patient.code}_{ua_result.pk}.pdf"
    filepath = os.path.join(folder, filename)

    buffer = BytesIO()
    result = pisa.CreatePDF(src=html_string, dest=buffer)
    if result.err:
        raise PdfGenerationError(f"PDF generation failed ({result.err} error(s)).")

    try:
        with open(filepath, "wb") as f:
            f.write(buffer.getvalue())
    except OSError as exc:
        raise PdfGenerationError(f"Couldn't write PDF to {filepath!r}: {exc}") from exc

    ua_result.pdf_path = filepath
    ua_result.pdf_filename = filename
    ua_result.save(update_fields=["pdf_path", "pdf_filename"])
    return filepath
