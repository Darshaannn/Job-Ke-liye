import io
import re
from docx import Document
from pydantic import BaseModel
from pypdf import PdfReader
from app.services.matching_service import extract_skills

MAX_RESUME_BYTES = 5 * 1024 * 1024  # 5 MB


class ExtractedFactItem(BaseModel):
    category: str
    fact_key: str
    value: str
    source: str = "resume_import"
    status: str = "inferred"  # user must review and confirm


class ParsedResumeOut(BaseModel):
    filename: str
    candidate_name: str | None = None
    email: str | None = None
    phone: str | None = None
    city: str | None = None
    github_url: str | None = None
    linkedin_url: str | None = None
    portfolio_url: str | None = None
    degree: str | None = None
    college: str | None = None
    graduation_year: str | None = None
    skills: list[str]
    projects: list[str] = []
    experience: list[str] = []
    raw_text_preview: str
    facts: list[ExtractedFactItem] = []
    warnings: list[str] = []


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
        pages_text = []
        for i, page in enumerate(reader.pages):
            pt = page.extract_text() or ""
            pages_text.append(pt)
        text = "\n".join(pages_text)
    elif lower_name.endswith(".docx"):
        if not content.startswith(b"PK"):
            raise ValueError("Invalid DOCX magic bytes.")
        doc = Document(io.BytesIO(content))
        # Extract both paragraphs and table cells
        para_texts = [p.text for p in doc.paragraphs if p.text.strip()]
        table_texts = []
        for table in doc.tables:
            for row in table.rows:
                row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if row_cells:
                    table_texts.append(" | ".join(row_cells))
        text = "\n".join(para_texts + table_texts)
    else:
        raise ValueError("Unsupported file type; only .pdf and .docx are allowed.")

    if not text.strip():
        warnings.append("No extractable text found (scanned PDF?); please enter details manually.")

    lines = [line.strip() for line in text.splitlines() if line.strip()]

    # 1. Candidate Name: often the first non-trivial line that isn't an email/URL/phone
    candidate_name: str | None = None
    for line in lines[:5]:
        if (
            len(line) >= 2
            and len(line) <= 50
            and not re.search(r"[@:/\\+0-9]", line)
            and not any(kw in line.lower() for kw in ["resume", "curriculum", "vitae", "page", "profile"])
        ):
            candidate_name = line.strip()
            break

    # 2. Contact details
    email_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
    phone_match = re.search(r"(?:\+91[-\s]?)?\b[6-9]\d{9}\b", text) or re.search(r"(?:\+91[-\s]?)?\b\d{10}\b", text)
    github_match = re.search(r"https?://(?:www\.)?github\.com/[A-Za-z0-9_.-]+", text, re.I)
    linkedin_match = re.search(r"https?://(?:www\.)?linkedin\.com/in/[A-Za-z0-9_.-]+", text, re.I)
    portfolio_match = re.search(r"https?://[A-Za-z0-9_.-]+(?:\.vercel\.app|\.netlify\.app|\.github\.io|\.me|\.dev|\.in)", text, re.I)

    # 3. City / Location detection
    city: str | None = None
    city_matches = ["mumbai", "navi mumbai", "thane", "pune", "bengaluru", "bangalore", "delhi", "hyderabad", "chennai", "kolkata", "noida", "gurgaon"]
    for cm in city_matches:
        if re.search(rf"\b{cm}\b", text, re.I):
            city = cm.title()
            break

    # 4. Education detection
    degree: str | None = None
    degree_patterns = [
        r"\b(?:B\.?Tech|B\.?E\.?|Bachelor of Technology|Bachelor of Engineering|BCA|B\.?Sc|M\.?Tech|M\.?E\.?|MCA|M\.?Sc)\b[^\n,]*",
    ]
    for dp in degree_patterns:
        m = re.search(dp, text, re.I)
        if m:
            degree = m.group(0).strip()
            break

    # Graduation year
    grad_year_match = re.search(r"\b(202[4-9]|2030)\b", text)
    graduation_year = grad_year_match.group(0) if grad_year_match else None

    # College / Institute
    college: str | None = None
    college_match = re.search(r"\b(?:University|Institute|College|Academy|IIT|NIT|IIIT|BITS)\b[^\n,.]*", text, re.I)
    if college_match:
        college = college_match.group(0).strip()

    # 5. Skills extraction
    skills = sorted(extract_skills(text))

    # 6. Projects & Experience extraction from sections
    projects: list[str] = []
    experience: list[str] = []
    current_section: str | None = None
    for line in lines:
        lower = line.lower()
        if any(h in lower for h in ["projects", "academic projects", "personal projects"]) and len(line) < 35:
            current_section = "projects"
            continue
        elif any(h in lower for h in ["experience", "work experience", "internships", "employment"]) and len(line) < 35:
            current_section = "experience"
            continue
        elif any(h in lower for h in ["skills", "technical skills", "education", "achievements", "certifications", "hobbies"]) and len(line) < 35:
            current_section = None
            continue

        if current_section == "projects" and len(line) > 15:
            if line.startswith(("-", "*", "•", "1.", "2.", "3.", "4.", "5.")):
                projects.append(line.lstrip("-*• 0123456789.").strip())
            elif len(projects) < 5 and len(line) > 20:
                projects.append(line.strip())
        elif current_section == "experience" and len(line) > 15:
            if line.startswith(("-", "*", "•", "1.", "2.", "3.")):
                experience.append(line.lstrip("-*• 0123456789.").strip())
            elif len(experience) < 5 and len(line) > 20:
                experience.append(line.strip())

    # Build structured facts
    facts: list[ExtractedFactItem] = []
    if degree:
        facts.append(ExtractedFactItem(category="education", fact_key="degree", value=degree))
    if college:
        facts.append(ExtractedFactItem(category="education", fact_key="college", value=college))
    if graduation_year:
        facts.append(ExtractedFactItem(category="education", fact_key="graduation_year", value=graduation_year))
    for s in skills[:15]:
        facts.append(ExtractedFactItem(category="technical_skills", fact_key=s.lower(), value=s))
    for i, proj in enumerate(projects[:4]):
        facts.append(ExtractedFactItem(category="projects", fact_key=f"project_{i+1}", value=proj[:300]))
    for i, exp in enumerate(experience[:3]):
        facts.append(ExtractedFactItem(category="experience", fact_key=f"experience_{i+1}", value=exp[:300]))

    return ParsedResumeOut(
        filename=filename,
        candidate_name=candidate_name,
        email=email_match.group(0) if email_match else None,
        phone=phone_match.group(0) if phone_match else None,
        city=city,
        github_url=github_match.group(0) if github_match else None,
        linkedin_url=linkedin_match.group(0) if linkedin_match else None,
        portfolio_url=portfolio_match.group(0) if portfolio_match else None,
        degree=degree,
        college=college,
        graduation_year=graduation_year,
        skills=skills,
        projects=projects[:5],
        experience=experience[:5],
        raw_text_preview=text[:1500],
        facts=facts,
        warnings=warnings,
    )
