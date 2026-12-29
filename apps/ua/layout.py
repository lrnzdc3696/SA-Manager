"""
Exact-coordinate Urinalysis report, matching the clinic's Excel "print 0" sheet.

Every number below was measured from a PDF exported by Excel. Units are points,
and y is measured DOWN FROM THE TOP of the page, so the content sits in the
same place on any paper length. Only depends on reportlab.
"""
import io
import os

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

PAPER_SIZES = {
    "long": (612, 936),    # 8.5 x 13 in
    "legal": (612, 1008),  # 8.5 x 14 in
    "letter": (612, 792),  # 8.5 x 11 in
}

_HERE = os.path.dirname(os.path.abspath(__file__))
_WINDOWS_FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
# Real Calibri on Windows; otherwise the bundled Carlito (same letter widths).
_FONT_FILES = {
    "UA-Regular": ("calibri.ttf", "Carlito-Regular.ttf"),
    "UA-Bold": ("calibrib.ttf", "Carlito-Bold.ttf"),
    "UA-Light": ("calibril.ttf", "Carlito-Regular.ttf"),
}

SIZE = 9.6              # body text (Excel 11pt as printed)
ROW = 12.6              # result row pitch
THIN, THICK = 0.84, 1.68
NUDGE = 0.36            # Excel centres text slightly right of the cell centre


def _register_fonts():
    for alias, (windows_name, bundled_name) in _FONT_FILES.items():
        if alias in pdfmetrics.getRegisteredFontNames():
            continue
        path = os.path.join(_WINDOWS_FONTS, windows_name)
        if not os.path.isfile(path):
            path = os.path.join(_HERE, "fonts", bundled_name)
        pdfmetrics.registerFont(TTFont(alias, path))


def render_ua_pdf(data, paper="long"):
    """
    Return the report as PDF bytes.

    data keys (all strings): name, age, sex, physician, date_received, ph, sugar,
    protein, specific_gravity, pus_cells, red_blood_cells, mucous_thread,
    epithelial_cells, bacteria, amorphous_urates.
    amorphous_urates and extra = [(label, value), ...] are optional findings and
    are printed only when filled in. Also optional:
    clinic_name, clinic_address, clinic_tel, medtech_name, medtech_license_no,
    physician_name, physician_license_no.
    """
    _register_fonts()
    width, height = PAPER_SIZES[paper]
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(width, height), initialFontName="UA-Regular")
    pdf.setTitle(f"Urinalysis - {data.get('name', '')}")

    def get(key, default=""):
        value = data.get(key)
        return default if value is None or value == "" else str(value)

    def text(value, x, top, size=SIZE, font="UA-Regular", align="left",
             max_width=None, fake_bold=False):
        value = str(value)
        if max_width:  # shrink long entries so they stay on their line
            used = pdfmetrics.stringWidth(value, font, size)
            if used > max_width:
                size *= max_width / used
        if align == "center":
            x -= pdfmetrics.stringWidth(value, font, size) / 2
        obj = pdf.beginText(x, height - top)
        obj.setFont(font, size)
        obj.setTextRenderMode(2 if fake_bold else 0)
        obj.textOut(value)
        obj.setTextRenderMode(0)
        pdf.drawText(obj)

    def rule(x0, x1, top, thickness=THIN):
        # `top` is the lower edge of the rule
        pdf.rect(x0, height - top, x1 - x0, thickness, stroke=0, fill=1)

    def value_on_line(value, x0, x1, top):
        text(value, (x0 + x1) / 2 + NUDGE, top, align="center", max_width=x1 - x0 - 4)

    pdf.setLineWidth(0.27429)  # outline used by Excel's synthetic bold

    # Letterhead
    text(get("clinic_name", "S.A. ALVAREZ MEDICAL CLINIC"), 300.6, 109.58,
         19.2, "UA-Bold", "center", 495)
    text(get("clinic_address", "#6 Azucena St., DE Castro Subdivision, Brgy. Sta. Lucia, Pasig City"),
         300.3, 124.70, font="UA-Light", align="center", max_width=495, fake_bold=True)
    text("Tel. No.: " + get("clinic_tel", "8664-9614"), 300.6, 135.62,
         font="UA-Light", align="center", max_width=495, fake_bold=True)
    rule(51.96, 548.62, 145.22, THICK)

    # Patient block
    text("Name:", 53.76, 165.86)
    value_on_line(get("name"), 96.14, 362.11, 165.86)
    rule(96.14, 362.11, 169.46)
    text("Age: ", 363.79, 165.86)
    value_on_line(get("age"), 384.43, 427.99, 165.86)
    rule(384.43, 427.99, 169.46)
    text("Sex:", 429.67, 165.86)
    text(get("sex"), 462.70, 165.86, max_width=62)
    rule(460.90, 526.90, 169.46)

    text("Requesting Physician:", 53.76, 182.30)
    value_on_line(get("physician"), 150.86, 362.11, 182.30)
    rule(150.86, 362.11, 185.90)
    text("Date Received: ", 365.11, 182.30)
    value_on_line(get("date_received"), 427.87, 526.89, 182.30)
    rule(427.87, 526.89, 185.90)

    text("URINALYSIS RESULT", 300.7, 211.10, 13.92, "UA-Bold", "center")

    # Results
    left = [("Ph:", "ph"), ("Sugar:", "sugar"), ("Protein:", "protein"),
            ("Specific Gravity:", "specific_gravity"), ("Pus Cells:", "pus_cells")]
    right = [("Red Blood Cells:", get("red_blood_cells")),
             ("Mucous Thread:", get("mucous_thread")),
             ("Epithelial Cells:", get("epithelial_cells")),
             ("Bacteria:", get("bacteria"))]
    # Below Bacteria only what was found is listed, Amorphous Urates always last.
    right += [(f"{label}:", str(value)) for label, value in data.get("extra", []) if value]
    if get("amorphous_urates"):
        right.append(("Amorphous Urates Crystals:", get("amorphous_urates")))

    baselines = (237.74, 250.37, 262.97, 275.57, 288.17)
    rules = (241.34, 253.97, 266.57, 279.17, 291.77)

    for i, (label, key) in enumerate(left):
        text(label, 53.76, baselines[i])
        value_on_line(get(key), 150.86, 254.08, baselines[i])
        rule(150.86, 254.08, rules[i])

    for i, (label, value) in enumerate(right):
        extra_rows = max(0, i - 4)
        baseline = baselines[min(i, 4)] + extra_rows * ROW
        text(label, 293.69, baseline, max_width=130)
        value_on_line(value, 427.87, 526.89, baseline)
        rule(427.87, 526.89, rules[min(i, 4)] + extra_rows * ROW)

    # Two blank sheet rows sit above the footer; push it down only past those.
    shift = max(0, len(right) - 7) * ROW
    if 408 + shift > height - 36:
        raise ValueError("Too many additional findings to fit on one page.")

    pdf.setFillColorRGB(1, 0, 0)
    text("NOT VALID WITHOUT DRY SEAL", 300.7, 325.97 + shift, 7.8, align="center")
    pdf.setFillColorRGB(0, 0, 0)

    # Signatures. The padding spaces mirror the Excel cells, which shift the text.
    text(get("medtech_name", "Cristine Anne A. Alvarez, RMT").strip() + "     ",
         175.5, 354.29 + shift, align="center", max_width=158)
    text(get("physician_name", "Salome A. Alvarez, MD"), 444.8, 354.29 + shift,
         align="center", max_width=163)
    rule(96.14, 254.08, 361.73 + shift)
    rule(361.99, 526.89, 361.73 + shift)
    text("   Medical Technologist    ", 175.5, 370.73 + shift, align="center")
    text("Physician", 444.8, 370.73 + shift, align="center")
    text("Lic. No.: " + get("medtech_license_no", "0107229"), 175.4, 383.33 + shift, align="center")
    text("Lic. No.: " + get("physician_license_no", "78508"), 444.7, 383.33 + shift, align="center")

    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
