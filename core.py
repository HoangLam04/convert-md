"""Công cụ chuyển đổi: MarkItDown + Tesseract OCR. Không phụ thuộc Streamlit."""
from __future__ import annotations

import io
import re
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from markitdown import MarkItDown

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif"}
DOC_EXTS = {
    ".pdf", ".docx", ".pptx", ".xlsx", ".xls", ".csv", ".json", ".xml",
    ".html", ".htm", ".txt", ".md", ".epub", ".msg", ".zip",
}
SUPPORTED = sorted(DOC_EXTS | IMAGE_EXTS)

OCR_DPI = 200
SCAN_THRESHOLD = 50  # số ký tự trung bình mỗi trang, thấp hơn nghĩa là PDF scan

Progress = Callable[[str], None]


@dataclass
class Result:
    name: str
    markdown: str = ""
    method: str = ""
    note: str = ""
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None

    @property
    def out_name(self) -> str:
        return Path(self.name).stem + ".md"


# ---------- OCR ----------

def ocr_languages() -> list[str]:
    """Danh sách ngôn ngữ Tesseract đã cài; rỗng nếu không dùng được OCR."""
    try:
        import pytesseract
        return sorted(set(pytesseract.get_languages(config="")) - {"osd"})
    except Exception:
        return []


def _ocr_image(img, lang: str) -> str:
    import pytesseract
    from PIL import ImageOps

    img = ImageOps.autocontrast(ImageOps.exif_transpose(img).convert("L"))
    return pytesseract.image_to_string(img, lang=lang, config="--psm 3").strip()


def _ocr_pdf(path: Path, lang: str, progress: Progress) -> str:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(path))
    try:
        total = len(pdf)
        parts = []
        for i in range(total):
            progress(f"OCR trang {i + 1}/{total}")
            page = pdf[i]
            text = _ocr_image(page.render(scale=OCR_DPI / 72).to_pil(), lang)
            parts.append(f"## Trang {i + 1}\n\n{text}")
        return "\n\n".join(parts)
    finally:
        pdf.close()


def _ocr_image_file(path: Path, lang: str, progress: Progress) -> str:
    from PIL import Image, ImageSequence

    with Image.open(path) as img:
        frames = [f.copy() for f in ImageSequence.Iterator(img)]
    if len(frames) == 1:
        return _ocr_image(frames[0], lang)
    parts = []
    for i, frame in enumerate(frames, 1):
        progress(f"OCR khung {i}/{len(frames)}")
        parts.append(f"## Trang {i}\n\n{_ocr_image(frame, lang)}")
    return "\n\n".join(parts)


def _pdf_pages(path: Path) -> int:
    try:
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(str(path))
        try:
            return len(pdf)
        finally:
            pdf.close()
    except Exception:
        return 1


# ---------- Chuyển đổi ----------

_md: MarkItDown | None = None


def _markitdown(path: Path) -> str:
    global _md
    if _md is None:
        _md = MarkItDown()
    return _md.convert(str(path)).text_content or ""


def convert(
    name: str,
    data: bytes,
    ocr_mode: str = "auto",  # auto | force | off
    lang: str = "",
    progress: Progress = lambda _m: None,
) -> Result:
    """Chuyển một tệp sang Markdown. Không bao giờ ném lỗi, lỗi nằm trong Result."""
    ext = Path(name).suffix.lower()
    ocr_ready = bool(lang) and ocr_mode != "off"
    res = Result(name=name)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / f"input{ext}"
            path.write_bytes(data)

            if ext in IMAGE_EXTS:
                if ocr_ready:
                    res.markdown, res.method = _ocr_image_file(path, lang, progress), "Tesseract OCR"
                else:
                    res.markdown, res.method = _markitdown(path), "MarkItDown (chỉ metadata)"
                    res.note = "Ảnh cần bật OCR để lấy được chữ."
            elif ext == ".pdf":
                progress("đọc văn bản")
                res.markdown, res.method = _markitdown(path), "MarkItDown"
                pages = _pdf_pages(path)
                dense = len(re.sub(r"\s", "", res.markdown)) / max(pages, 1)
                scanned = dense < SCAN_THRESHOLD
                if ocr_ready and (ocr_mode == "force" or scanned):
                    res.markdown, res.method = _ocr_pdf(path, lang, progress), "Tesseract OCR"
                elif scanned:
                    res.note = "Có vẻ là PDF scan. Bật OCR để lấy nội dung."
            else:
                progress("đang chuyển đổi")
                res.markdown, res.method = _markitdown(path), "MarkItDown"

        if not res.markdown.strip():
            res.error = "Không trích xuất được nội dung. Thử bật OCR hoặc kiểm tra tệp."
    except Exception as exc:  # noqa: BLE001
        res.error = f"{type(exc).__name__}: {exc}"
    return res


def build_zip(results: list[Result]) -> bytes:
    """Gói tất cả kết quả thành công vào một tệp ZIP, tự đổi tên nếu trùng."""
    buf, used = io.BytesIO(), set()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for r in results:
            if not r.ok:
                continue
            name, n = r.out_name, 1
            while name in used:
                n += 1
                name = f"{Path(r.out_name).stem} ({n}).md"
            used.add(name)
            zf.writestr(name, r.markdown)
    return buf.getvalue()
