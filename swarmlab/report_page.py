"""Render a self-contained offline viewer without requiring the event-ingestion stack."""

import hashlib
import json
from pathlib import Path

from .lab import pack


def stable(data):
    return pack(data).decode("ascii")


def render(reports, labs=None):
    from base64 import b64encode

    files = Path(__file__).parent
    page = (files / "report.html").read_text(encoding="utf8")
    data = stable(reports).replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    css = "\n".join(
        (files / name).read_text(encoding="utf8") for name in ("report.css", "brand.css")
    )
    page = page.replace("@@BRAND@@", (files / "brand.html").read_text(encoding="utf8"))
    page = page.replace("@@CSS@@", css)
    labdata = (
        stable(labs or []).replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    )
    page = page.replace(
        "@@LABCSS@@", (files / "lab.css").read_text(encoding="utf8") if labs else ""
    )
    sources = ["icons.js", "charts.js", "public.js", "scheduling.js"]
    if labs:
        sources.extend(["policies.js", "lab.js"])
    sources.append("report.js")
    prefs = (files / "preferences.js").read_text(encoding="utf8")
    labels = stable(json.loads((files / "report_labels.json").read_text(encoding="utf8")))
    script = (
        "'use strict';\n"
        + prefs
        + "\nconst reportLabels="
        + labels
        + ";\nconst reports="
        + data
        + ";\nconst labData="
        + labdata
        + ";\nfunction mountReport(viewState, listenerSignal) {\n"
        + "\n".join((files / name).read_text(encoding="utf8") for name in sources)
        + "\n}\n"
        + (files / "report_bootstrap.js").read_text(encoding="utf8")
    )
    digest = b64encode(hashlib.sha256(script.encode()).digest()).decode()
    return page.replace("@@HASH@@", digest).replace("@@SCRIPT@@", script)
