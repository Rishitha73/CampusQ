"""Read a bounded PDF from stdin and emit text with 1-based page numbers."""

import json, os, sys, shutil, subprocess
import pymupdf


def extract():
    pymupdf.TOOLS.mupdf_display_errors(False)
    binary = shutil.which(os.getenv("TESSERACT_CMD", "tesseract"))
    pages = []
    scanned = []
    total = 0
    with pymupdf.open(stream=sys.stdin.buffer.read(), filetype="pdf") as pdf:
        if pdf.needs_pass:
            return {"error": "Unlock the PDF before uploading it."}
        if not 1 <= len(pdf) <= 80:
            return {"error": "Choose a PDF with 1–80 pages."}
        for i, page in enumerate(pdf, 1):
            body = page.get_text("text", sort=True).replace("\x00", "").strip()
            if len(body) < 15 and page.get_images() and binary:
                scale = min(2.3, 2500 / max(page.rect.width, page.rect.height, 1))
                png = page.get_pixmap(
                    matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csGRAY
                ).tobytes("png")
                result = subprocess.run(
                    [binary, "stdin", "stdout", "-l", "eng"],
                    input=png,
                    capture_output=True,
                    timeout=15,
                )
                if result.returncode == 0:
                    body = result.stdout.decode("utf-8", "replace").strip() or body
            if not body and page.get_images():
                scanned.append(str(i))
            if body:
                total += len(body)
                if total > 180000:
                    return {
                        "error": "The document is too long. Split it into files under 180,000 characters."
                    }
                pages.append([i, body])
    if scanned:
        return {
            "error": "Unreadable scanned pages "
            + ", ".join(scanned[:8])
            + ". Install Tesseract with English data or upload a searchable PDF."
        }
    if not pages:
        return {"error": "No readable text found. Upload a searchable PDF."}
    return {"pages": pages}


if __name__ == "__main__":
    try:
        result = extract()
    except Exception:
        result = {
            "error": "The PDF could not be read. Export a fresh, searchable copy."
        }
    print(json.dumps(result))
