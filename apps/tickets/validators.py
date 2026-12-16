import zipfile
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError

# The allowed attachment types. The content type is what downloads are served
# as; the one the client sent with the upload is never used.
ATTACHMENT_CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".txt": "text/plain",
    ".csv": "text/csv",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
FILE_SIGNATURES = {
    ".pdf": (b"%PDF-",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".gif": (b"GIF87a", b"GIF89a"),
}
# DOCX and XLSX files are ZIP packages; their main part shows which one it is.
OFFICE_MAIN_PARTS = {".docx": "word/document.xml", ".xlsx": "xl/workbook.xml"}


def validate_attachment(uploaded_file):
    """
    Accept only the allowed types, checked by extension and by content, so
    that a renamed executable or web page is refused.
    """
    extension = Path(uploaded_file.name).suffix.lower()
    if extension not in ATTACHMENT_CONTENT_TYPES:
        raise ValidationError(
            "Unsupported file type. Allowed types: PDF, PNG, JPG, GIF, TXT, CSV, DOCX and XLSX."
        )
    max_size = settings.TICKET_ATTACHMENT_MAX_SIZE
    if uploaded_file.size > max_size:
        raise ValidationError(f"Files can be at most {max_size // (1024 * 1024)} MB.")
    try:
        matches = _content_matches(uploaded_file, extension)
    finally:
        uploaded_file.seek(0)
    if not matches:
        raise ValidationError("The file's content doesn't match its file type.")


def _content_matches(uploaded_file, extension):
    uploaded_file.seek(0)
    if extension in FILE_SIGNATURES:
        return uploaded_file.read(8).startswith(FILE_SIGNATURES[extension])
    if extension in OFFICE_MAIN_PARTS:
        try:
            with zipfile.ZipFile(uploaded_file) as package:
                parts = set(package.namelist())
        except (zipfile.BadZipFile, NotImplementedError, ValueError):
            # Crafted archives can raise more than BadZipFile, e.g.
            # UnicodeDecodeError (a ValueError) for an invalid file name.
            return False
        return {"[Content_Types].xml", OFFICE_MAIN_PARTS[extension]} <= parts
    # TXT and CSV: text never contains NUL bytes; binary files nearly always do.
    return all(b"\x00" not in chunk for chunk in uploaded_file.chunks())
