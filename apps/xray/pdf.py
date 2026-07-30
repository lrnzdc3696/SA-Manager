"""
Overlay PDF generator for X-ray reports — draws text at exact coordinates
onto blank, pre-printed A4 template paper (the clinic loads the template
into the printer tray; this PDF only contains the text, not any boxes/lines).

Coordinates copied directly from the clinic's working reference tool
(same physical template paper), measured from pipe-marker helper prints.
ReportLab origin is bottom-left; all x,y values are the CENTER of each box
unless noted. To fine-tune: increase x -> RIGHT, decrease x -> LEFT;
increase y -> UP, decrease y -> DOWN.
"""
import io
import os
from datetime import datetime

from apps.settings_app.models import SystemSettings

PAGE_W = 595.2
PAGE_H = 841.8
FONT_NAME = "Helvetica"
FONT_SIZE = 10

OVERLAY_NAME_CX, OVERLAY_ROW1_CY = 160.8, 661.2
OVERLAY_AGE_CX = 315
OVERLAY_SEX_CX = 372.4
OVERLAY_CASENO_CX = 519.4
OVERLAY_DATE_CX, OVERLAY_DATE_CY = 513.4, 643.0
OVERLAY_EXAM_CX, OVERLAY_EXAM_CY = 230, 624.9

OVERLAY_REPORT_CX, OVERLAY_REPORT_CY, OVERLAY_REPORT_LH = 266.6, 527.5, 14.0
OVERLAY_IMP_CX, OVERLAY_IMP_CY, OVERLAY_IMP_LH = 280.8, 249.0, 13.9

DATE_RIGHT_EDGE = 541.0
EXAM_LEFT_EDGE = 111.0


class PdfGenerationError(Exception):
    pass


def _patient_dict(x):
    """Accepts either a raw dict (from the parse/review step, not yet saved)
    or a saved XRayResult instance, and normalizes to the dict shape the
    overlay drawing code expects."""
    if isinstance(x, dict):
        return x
    return {
        "name": x.sname,
        "age": x.age,
        "sex": x.get_sex_display() if hasattr(x, "get_sex_display") else x.sex,
        "case_no": x.case_number,
        "date_of_exam": x.date_of_exam.strftime("%m/%d/%Y") if x.date_of_exam else "",
        "examination": x.examination,
        "report": x.report,
        "impression": x.impression,
    }


def generate_overlay_buffer(patients) -> io.BytesIO:
    try:
        from reportlab.pdfgen import canvas as rl_canvas
    except ImportError as exc:
        raise PdfGenerationError("reportlab isn't installed. Run: pip install reportlab") from exc

    buffer = io.BytesIO()
    c = rl_canvas.Canvas(buffer, pagesize=(PAGE_W, PAGE_H))

    for i, raw in enumerate(patients):
        p = _patient_dict(raw)
        if i > 0:
            c.showPage()

        c.setFillColorRGB(0, 0, 0)
        c.setFont(FONT_NAME, FONT_SIZE)

        def centered(text, cx, cy):
            text = str(text)
            w = c.stringWidth(text, FONT_NAME, FONT_SIZE)
            c.drawString(cx - w / 2, cy - FONT_SIZE * 0.3, text)

        def right_aligned(text, right_x, cy):
            text = str(text)
            w = c.stringWidth(text, FONT_NAME, FONT_SIZE)
            c.drawString(right_x - w, cy - FONT_SIZE * 0.3, text)

        def left_aligned(text, left_x, cy):
            c.drawString(left_x, cy - FONT_SIZE * 0.3, str(text))

        age_text = f"{p.get('age', '')} Y/O"

        centered(p.get("name", ""), OVERLAY_NAME_CX, OVERLAY_ROW1_CY)
        centered(age_text, OVERLAY_AGE_CX, OVERLAY_ROW1_CY)
        centered(p.get("sex", ""), OVERLAY_SEX_CX, OVERLAY_ROW1_CY)
        centered(p.get("case_no", ""), OVERLAY_CASENO_CX, OVERLAY_ROW1_CY)

        right_aligned(p.get("date_of_exam", ""), DATE_RIGHT_EDGE, OVERLAY_DATE_CY)
        left_aligned(p.get("examination", ""), EXAM_LEFT_EDGE, OVERLAY_EXAM_CY)

        for idx, line in enumerate([l.strip() for l in p.get("report", "").strip().split("\n") if l.strip()][:14]):
            centered(line, OVERLAY_REPORT_CX, OVERLAY_REPORT_CY - idx * OVERLAY_REPORT_LH)

        for idx, line in enumerate([l.strip() for l in p.get("impression", "").strip().split("\n") if l.strip()][:5]):
            centered(line, OVERLAY_IMP_CX, OVERLAY_IMP_CY - idx * OVERLAY_IMP_LH)

    c.save()
    buffer.seek(0)
    return buffer


def save_overlay_pdf_for_result(xray_result) -> str:
    """Generates the overlay PDF for a single saved XRayResult and stores it
    under the admin-configured PDF folder, updating pdf_path/pdf_filename."""
    buffer = generate_overlay_buffer([xray_result])

    settings_obj = SystemSettings.load()
    year = xray_result.date_of_exam.year if xray_result.date_of_exam else datetime.now().year
    folder = os.path.join(settings_obj.pdf_root_folder, "XRAY", str(year))

    try:
        os.makedirs(folder, exist_ok=True)
    except OSError as exc:
        raise PdfGenerationError(f"Couldn't create folder {folder!r}: {exc}") from exc

    filename = f"XRAY_{xray_result.patient.code}_{xray_result.pk}.pdf"
    filepath = os.path.join(folder, filename)

    try:
        with open(filepath, "wb") as f:
            f.write(buffer.getvalue())
    except OSError as exc:
        raise PdfGenerationError(f"Couldn't write PDF to {filepath!r}: {exc}") from exc

    xray_result.pdf_path = filepath
    xray_result.pdf_filename = filename
    xray_result.save(update_fields=["pdf_path", "pdf_filename"])
    return filepath
