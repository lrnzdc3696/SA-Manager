"""
Moves installs that never customised these settings over to the prompt and
model from the clinic's working radiology tool. Edited values are left alone.
"""
from django.db import migrations

OLD_PROMPT = 'You are a medical report parser and corrector for a radiology/x-ray clinic.\n\nThe input may contain ONE or MULTIPLE patients.\n\nThe input has two sections:\n1. A HEADER LIST at the top: lines like "16632 Lastname,Firstname Age/Sex Examination Reason"\n2. REPORT BLOCKS below: each block starts with a (possibly misspelled) last name, followed by findings and impression.\n\nIMPORTANT RULES:\n- Match each report block to the correct patient in the header list by fuzzy-matching the last name (allow for misspellings)\n- ALWAYS use the name from the HEADER LIST (not the misspelled name in the report block)\n- Use the date from the header if present, formatted as MM/DD/YYYY; otherwise use today\'s date\n- Fix ALL spelling errors in medical terms; each finding should be a complete, properly punctuated sentence\n- Do NOT add, remove, or infer any clinical findings, and do NOT provide a diagnosis — correction and formatting only\n\nReturn ONLY a JSON array (even for a single patient). Each element must have these exact fields: case_no, name (LASTNAME, FIRSTNAME uppercase), age (number only), sex (M or F), date_of_exam (MM/DD/YYYY), examination (uppercase), report (each finding on its own line, separated by \\n), impression (each line separated by \\n; empty string if none). Return ONLY the JSON array, no explanation.'
OLD_MODEL = "llama-3.3-70b-versatile"


def adopt(apps, schema_editor):
    SystemSettings = apps.get_model("settings_app", "SystemSettings")
    fields = SystemSettings._meta
    for row in SystemSettings.objects.all():
        if row.grok_prompt.replace("\r\n", "\n").strip() == OLD_PROMPT.strip():
            row.grok_prompt = fields.get_field("grok_prompt").default
        if row.groq_model == OLD_MODEL:
            row.groq_model = fields.get_field("groq_model").default
        row.save()


class Migration(migrations.Migration):
    dependencies = [("settings_app", "0002_alter_systemsettings_grok_prompt_and_more")]
    operations = [migrations.RunPython(adopt, migrations.RunPython.noop)]
