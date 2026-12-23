"""
Calls Groq's chat completions API to parse/correct raw X-ray dictation text
into structured per-patient JSON. AI performs grammar/formatting correction
and header-to-block name matching ONLY — it does not diagnose.
"""
import json
import re

import requests
from apps.settings_app.models import SystemSettings
from apps.settings_app.crypto import decrypt_value

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"


class GroqParseError(Exception):
    pass


def _abbreviation_glossary() -> str:
    from .models import Abbreviation
    pairs = list(Abbreviation.objects.values_list("short_form", "long_form"))
    if not pairs:
        return ""
    lines = "\n".join(f"- {short} = {long}" for short, long in pairs)
    return (
        "\n\nThis clinic uses these abbreviations — expand them to their full "
        f"form wherever they appear in the report or impression:\n{lines}"
    )


def parse_xray_text(raw_text: str) -> list[dict]:
    settings_obj = SystemSettings.load()
    api_key = decrypt_value(settings_obj.grok_api_key_encrypted)
    if not api_key:
        raise GroqParseError(
            "No Groq API key configured. Ask an admin to set it in Admin Settings."
        )

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    }
    prompt = settings_obj.grok_prompt + _abbreviation_glossary()
    payload = {
        "model": settings_obj.groq_model or "openai/gpt-oss-120b",
        "messages": [
            {"role": "user", "content": f"{prompt}.\n\nRaw input:\n{raw_text}"}
        ],
        "temperature": 0.1,
        "max_tokens": 4000,
    }

    try:
        response = requests.post(GROQ_API_URL, headers=headers, json=payload, timeout=60)
    except requests.RequestException as exc:
        raise GroqParseError(f"Couldn't reach Groq: {exc}") from exc

    if not response.ok:
        raise GroqParseError(f"Groq API error {response.status_code}: {response.text[:300]}")

    try:
        content = response.json()["choices"][0]["message"]["content"]
        content = re.sub(r"```json\s*|\s*```", "", content).strip()
        parsed = json.loads(content)
    except (KeyError, IndexError, json.JSONDecodeError) as exc:
        raise GroqParseError(f"Couldn't parse Groq's response: {exc}") from exc

    if isinstance(parsed, dict):
        parsed = [parsed]
    return parsed
