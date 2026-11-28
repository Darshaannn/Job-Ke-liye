import io
import re
from docx import Document
from pydantic import BaseModel
from pypdf import PdfReader
from app.services.matching_service import extract_skills

MAX_RESUME_BYTES = 5 * 1024 * 1024  # 5 MB


class ParsedResumeOut(BaseModel):
    filename: str
    email: str | None = None
    phone: str | None = None
    github_url: str | None = None
    linkedin_url: str | None = None
    skills: list[str]
    raw_text_preview: str
    warnings: list[str]


def parse_resume_bytes(filename: str, content: bytes) -> ParsedResumeOut:
    if len(content) > MAX_RESUME_BYTES:
        raise ValueError("Resume exceeds 5 MB size limit.")
    lower_name = filename.lower()
    warnings: list[str] = []
    text = ""

    if lower_name.endswith(".pdf"):
        if not content.startswith(b"%PDF"):
            raise ValueError("Invalid PDF magic bytes.")
        reader = PdfReader(io.BytesIO(content))
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
    elif lower_name.endswith(".docx"):
        if not content.startswith(b"PK"):
            raise ValueError("Invalid DOCX magic bytes.")
        doc = Document(io.BytesIO(content))
        text = "\n".join(p.text for p in doc.paragraphs)
    else:
        raise ValueError("Unsupported file type; only .pdf and .docx are allowed.")

    if not text.strip():
        warnings.append("No extractable text found (scanned PDF?); please enter details manually.")

    email_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
    phone_match = re.search(r"(?:\+91[-\s]?)?\b\d{10}\b", text)
    github_match = re.search(r"https?://(?:www\.)?github\.com/[A-Za-z0-9_.-]+", text, re.I)
    linkedin_match = re.search(r"https?://(?:www\.)?linkedin\.com/in/[A-Za-z0-9_.-]+", text, re.I)

    return ParsedResumeOut(
        filename=filename,
        email=email_match.group(0) if email_match else None,
        phone=phone_match.group(0) if phone_match else None,
        github_url=github_match.group(0) if github_match else None,
        linkedin_url=linkedin_match.group(0) if linkedin_match else None,
        skills=sorted(extract_skills(text)),
        raw_text_preview=text[:1000],
        warnings=warnings,
    )
