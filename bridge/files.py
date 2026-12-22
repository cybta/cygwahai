"""Reading uploaded files for Cygwah: documents to plain text, audio to 16 kHz samples.

- PDF  -> pypdf (pure Python, vendored in bridge/vendor so voice-tools' env stays untouched)
- DOCX / PPTX -> read straight from the zip's XML (standard library only)
- anything else -> decoded as text (code, markdown, csv, json, logs, ...)
- audio / video -> FFmpeg (already on this PC) to mono 16 kHz float32
"""
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

MAX_DOC_CHARS = 200_000      # the page trims further, to what fits Cygwah's memory
MAX_AUDIO_SECONDS = 15 * 60


class FileError(ValueError):
    """A problem worth showing to the user as-is."""


def extract_text(name: str, data: bytes) -> str:
    ext = os.path.splitext(name.lower())[1]
    if ext == ".pdf":
        text = _pdf(data)
    elif ext == ".docx":
        text = _office(data, "word/document.xml", r"</w:p>")
    elif ext == ".pptx":
        text = _pptx(data)
    elif ext in (".doc", ".ppt", ".xls", ".xlsx", ".odt", ".rtf", ".zip", ".exe"):
        raise FileError(f"{ext} files aren't supported. Save it as PDF, DOCX or plain text.")
    else:
        text = _decode(data)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise FileError("No text found in this file.")
    return text[:MAX_DOC_CHARS]


def _decode(data: bytes) -> str:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    if b"\x00" in data[:4096]:
        raise FileError("This looks like a binary file, not text.")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _pdf(data: bytes) -> str:
    import io
    from pypdf import PdfReader
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            reader.decrypt("")
    except Exception as e:
        raise FileError(f"Couldn't open this PDF ({type(e).__name__}).")
    pages, total = [], 0
    for i, page in enumerate(reader.pages, 1):
        t = (page.extract_text() or "").strip()
        if t:
            pages.append(f"[Page {i}]\n{t}")
            total += len(t)
        if total > MAX_DOC_CHARS:
            break
    if not pages:
        raise FileError("This PDF has no text in it (probably a scan). Upload a screenshot of the page instead.")
    return "\n\n".join(pages)


def _xml_to_text(xml: str, para_end: str) -> str:
    xml = re.sub(para_end, "\n", xml)
    xml = re.sub(r"<w:tab/>", "\t", xml)
    xml = re.sub(r"<w:br/>|<a:br/>", "\n", xml)
    return html.unescape(re.sub(r"<[^>]+>", "", xml))


def _office(data: bytes, member: str, para_end: str) -> str:
    try:
        with zipfile.ZipFile(_bytes_io(data)) as z:
            return _xml_to_text(z.read(member).decode("utf-8"), para_end)
    except (zipfile.BadZipFile, KeyError):
        raise FileError("This doesn't look like a valid Word file.")


def _pptx(data: bytes) -> str:
    try:
        with zipfile.ZipFile(_bytes_io(data)) as z:
            slides = sorted(
                (n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                key=lambda n: int(re.search(r"(\d+)", n.rsplit("/", 1)[1]).group(1)),
            )
            parts = [f"[Slide {i}]\n" + _xml_to_text(z.read(n).decode("utf-8"), r"</a:p>").strip()
                     for i, n in enumerate(slides, 1)]
    except zipfile.BadZipFile:
        raise FileError("This doesn't look like a valid PowerPoint file.")
    return "\n\n".join(parts)


def _bytes_io(data: bytes):
    import io
    return io.BytesIO(data)


def decode_audio(name: str, data: bytes, sr: int = 16000) -> np.ndarray:
    """Any audio or video file FFmpeg understands -> mono float32 at `sr`."""
    if not shutil.which("ffmpeg"):
        raise FileError("FFmpeg isn't installed, so audio files can't be read.")
    ext = os.path.splitext(name)[1][:10] or ".bin"
    # A real file, not a pipe: formats like M4A keep their index at the end.
    fd, path = tempfile.mkstemp(prefix="cygwah_", suffix=ext)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        p = subprocess.run(
            ["ffmpeg", "-v", "error", "-nostdin", "-i", path, "-t", str(MAX_AUDIO_SECONDS),
             "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "pipe:1"],
            capture_output=True, timeout=600,
        )
    finally:
        os.remove(path)
    if p.returncode or not p.stdout:
        raise FileError("Couldn't read this audio file.")
    return np.frombuffer(p.stdout, np.float32).copy()
