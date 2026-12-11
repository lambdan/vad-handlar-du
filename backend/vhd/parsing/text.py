"""PDF to layout-preserving text, via poppler's pdftotext."""
from __future__ import annotations

import subprocess


class ExtractError(RuntimeError):
    pass


def pdf_to_text(data: bytes) -> str:
    if not data.startswith(b"%PDF"):
        raise ExtractError("not a PDF file")
    try:
        proc = subprocess.run(
            ["pdftotext", "-layout", "-enc", "UTF-8", "-", "-"],
            input=data,
            capture_output=True,
            timeout=30,
            check=False,
        )
    except FileNotFoundError as e:
        raise ExtractError("pdftotext is not installed (poppler-utils)") from e
    except subprocess.TimeoutExpired as e:
        raise ExtractError("pdftotext timed out") from e
    if proc.returncode != 0:
        raise ExtractError(proc.stderr.decode(errors="replace").strip() or "pdftotext failed")
    return proc.stdout.decode("utf-8", errors="replace")
