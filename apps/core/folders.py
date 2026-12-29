"""Where generated PDFs go, and the folder chooser for that setting."""
import os
import re
import string
from pathlib import Path


def default_pdf_folder():
    return str(Path.home() / "SA-Reports")


def resolve_pdf_folder(value):
    """Blank, or a Windows path on a non-Windows server, means the default folder."""
    value = (value or "").strip()
    if not value or (os.name != "nt" and re.match(r"^[A-Za-z]:[\\/]", value)):
        return default_pdf_folder()
    return value


def shortcuts():
    places = [("Home", str(Path.home()))]
    if os.name == "nt":
        places += [(f"{d}:", f"{d}:\\") for d in string.ascii_uppercase if os.path.isdir(f"{d}:\\")]
    else:
        places += [(label, path) for label, path in (("USB drives", "/media"), ("Mounted drives", "/mnt"))
                   if os.path.isdir(path)]
    return places


def list_folder(path):
    """Visible sub-folders of path (files are never listed)."""
    path = os.path.abspath(path)
    names = []
    with os.scandir(path) as entries:
        for entry in entries:
            try:
                if entry.is_dir() and not entry.name.startswith((".", "$")):
                    names.append(entry.name)
            except OSError:
                continue
    parent = os.path.dirname(path)
    return {
        "path": path,
        "parent": parent if parent != path else None,
        "folders": [{"name": n, "path": os.path.join(path, n)} for n in sorted(names, key=str.lower)],
        "writable": os.access(path, os.W_OK),
    }
