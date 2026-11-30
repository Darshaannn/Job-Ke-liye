import io
import re
from docx import Document
from pydantic import BaseModel, Field
from pypdf import PdfReader

MAX_RESUME_BYTES = 5 * 1024 * 1024  # 5 MB


class ExtractedFactItem(BaseModel):
    category: str
    fact_key: str
    value: str
    source: str = "resume_import"
    status: str = "inferred"  # user must review and confirm


class ParsedProjectItem(BaseModel):
    title: str
    description: str
    technologies: list[str] = []
    github_url: str | None = None
    live_url: str | None = None


class ParsedExperienceItem(BaseModel):
    company: str
    designation: str
    duration: str | None = None
    description: str = ""
    technologies: list[str] = []


class ParsedEducationItem(BaseModel):
    degree: str
    specialization: str | None = None
    institution: str
    graduation_year: str | None = None
    score: str | None = None


class CategorizedSkills(BaseModel):
    programming_languages: list[str] = []
    frameworks: list[str] = []
    databases: list[str] = []
    ai_ml: list[str] = []
    tools_and_platforms: list[str] = []
    other: list[str] = []


class ParsedResumeOut(BaseModel):
    filename: str
    candidate_name: str | None = None
    email: str | None = None
    phone: str | None = None
    city: str | None = None
    github_url: str | None = None
    linkedin_url: str | None = None
    portfolio_url: str | None = None
    professional_summary: str | None = None
    education: list[ParsedEducationItem] = []
    categorized_skills: CategorizedSkills = Field(default_factory=CategorizedSkills)
    projects_structured: list[ParsedProjectItem] = []
    experience_structured: list[ParsedExperienceItem] = []
    achievements: list[str] = []
    career_interests: list[str] = []
    degree: str | None = None
    college: str | None = None
    graduation_year: str | None = None
    skills: list[str] = []
    projects: list[str] = []
    experience: list[str] = []
    raw_text_preview: str
    facts: list[ExtractedFactItem] = []
    warnings: list[str] = []


# Specific technical taxonomy categorized strictly
TECH_CATEGORY_MAP = {
    "languages": {
        "python", "javascript", "typescript", "java", "c", "c++", "c#", "go", "golang",
        "rust", "ruby", "php", "swift", "kotlin", "scala", "r", "dart", "sql", "html", "css"
    },
    "frameworks": {
        "react", "react.js", "next.js", "nextjs", "vue", "angular", "node.js", "nodejs",
        "express", "fastapi", "flask", "django", "spring boot", "spring", "asp.net", "tailwind"
    },
    "databases": {
        "postgresql", "postgres", "mysql", "mongodb", "sqlite", "redis", "cassandra",
        "elasticsearch", "oracle", "mariadb", "dynamodb", "supabase", "firebase"
    },
    "ai_ml": {
        "pytorch", "tensorflow", "scikit-learn", "keras", "pandas", "numpy", "opencv",
        "huggingface", "transformers", "langchain", "llamaindex", "rag", "fine-tuning",
        "llm", "generative ai", "nlp", "computer vision", "deep learning", "machine learning"
    },
    "tools": {
        "git", "github", "docker", "kubernetes", "linux", "aws", "gcp", "azure",
        "postman", "vite", "webpack", "jira", "ci/cd", "github actions"
    }
}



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
    specialization: str | None = None
    degree_patterns = [
        r"\b(?:B\.?Tech|B\.?E\.?|Bachelor of Technology|Bachelor of Engineering|BCA|B\.?Sc|M\.?Tech|M\.?E\.?|MCA|M\.?Sc)\b(?:\s+(?:in|of)\s+([A-Za-z\s&]+))?",
    ]
    for dp in degree_patterns:
        m = re.search(dp, text, re.I)
        if m:
            degree = m.group(0).strip()
            if m.lastindex and m.group(1):
                specialization = m.group(1).strip()
            break

    # Graduation year
    grad_year_match = re.search(r"\b(202[4-9]|2030)\b", text)
    graduation_year = grad_year_match.group(0) if grad_year_match else None

    # Complete College / Institution name detection
    college: str | None = None
    college_patterns = [
        r"(?:[A-Za-z\s&]+(?:Institute|College|University|Academy|Engineering|Technology)[A-Za-z\s&,]*(?:Mumbai|Pune|Navi Mumbai|Maharashtra|Delhi|Bangalore)?)",
        r"\b(?:IIT|NIT|IIIT|BITS|VJTI|SPIT|DJ Sanghvi|Thadomal|K\.J\. Somaiya|VESIT)\b[^\n,.]*",
    ]
    for cp in college_patterns:
        m_col = re.search(cp, text, re.I)
        if m_col and len(m_col.group(0).strip()) > 8:
            college = m_col.group(0).strip()
            break

    # 5. Skills Categorization
    cat_skills = CategorizedSkills()
    all_extracted_skills: list[str] = []
    text_lower = text.lower()

    for word in TECH_CATEGORY_MAP["languages"]:
        if re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", text_lower):
            cat_skills.programming_languages.append(word.title() if len(word) > 2 else word.upper())
            all_extracted_skills.append(word)

    for word in TECH_CATEGORY_MAP["frameworks"]:
        if re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", text_lower):
            cat_skills.frameworks.append(word.title())
            all_extracted_skills.append(word)

    for word in TECH_CATEGORY_MAP["databases"]:
        if re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", text_lower):
            cat_skills.databases.append(word.title())
            all_extracted_skills.append(word)

    for word in TECH_CATEGORY_MAP["ai_ml"]:
        if re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", text_lower):
            cat_skills.ai_ml.append(word.title())
            all_extracted_skills.append(word)

    for word in TECH_CATEGORY_MAP["tools"]:
        if re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", text_lower):
            cat_skills.tools_and_platforms.append(word.title())
            all_extracted_skills.append(word)

    # 6. Projects & Experience extraction with multi-line description aggregation
    projects_structured: list[ParsedProjectItem] = []
    experience_structured: list[ParsedExperienceItem] = []
    achievements: list[str] = []
    career_interests: list[str] = []

    current_section: str | None = None
    section_blocks: dict[str, list[str]] = {
        "summary": [],
        "education": [],
        "experience": [],
        "projects": [],
        "achievements": [],
        "interests": [],
    }

    for line in lines:
        lower = line.lower()
        if any(h in lower for h in ["summary", "professional summary", "about me", "profile summary"]) and len(line) < 35:
            current_section = "summary"
            continue
        elif any(h in lower for h in ["projects", "academic projects", "personal projects", "key projects"]) and len(line) < 35:
            current_section = "projects"
            continue
        elif any(h in lower for h in ["experience", "work experience", "internships", "employment"]) and len(line) < 35:
            current_section = "experience"
            continue
        elif any(h in lower for h in ["achievements", "certifications", "awards", "honors"]) and len(line) < 35:
            current_section = "achievements"
            continue
        elif any(h in lower for h in ["interests", "career interests", "areas of interest"]) and len(line) < 35:
            current_section = "interests"
            continue
        elif any(h in lower for h in ["skills", "technical skills", "education"]) and len(line) < 35:
            current_section = None
            continue

        if current_section and len(line) > 5:
            section_blocks[current_section].append(line)

    professional_summary = " ".join(section_blocks["summary"][:3]) if section_blocks["summary"] else None

    # Parse Projects: Group title + bullet points together into coherent objects
    current_proj: ParsedProjectItem | None = None
    for line in section_blocks["projects"]:
        is_bullet = line.startswith(("-", "*", "•", "1.", "2.", "3.", "4.", "5."))
        cleaned = line.lstrip("-*• 0123456789.").strip()
        if not is_bullet and len(line) < 55 and not any(kw in line.lower() for kw in ["responsible", "created", "built", "implemented"]):
            # Project title
            if current_proj and current_proj.title:
                projects_structured.append(current_proj)
            current_proj = ParsedProjectItem(
                title=line.strip(),
                description="",
                technologies=[t for t in all_extracted_skills if t in line.lower()],
            )
        else:
            if current_proj:
                current_proj.description += (" " + cleaned if current_proj.description else cleaned)
                for t in all_extracted_skills:
                    if t in line.lower() and t not in [x.lower() for x in current_proj.technologies]:
                        current_proj.technologies.append(t.title())
            elif len(cleaned) > 20:
                current_proj = ParsedProjectItem(
                    title="Key Technical Project",
                    description=cleaned,
                    technologies=[t.title() for t in all_extracted_skills if t in line.lower()],
                )
    if current_proj and current_proj.title:
        projects_structured.append(current_proj)

    # Parse Experience: Group company + designation + description
    current_exp: ParsedExperienceItem | None = None
    for line in section_blocks["experience"]:
        is_bullet = line.startswith(("-", "*", "•", "1.", "2.", "3."))
        cleaned = line.lstrip("-*• 0123456789.").strip()
        if not is_bullet and len(line) < 55 and any(r in line.lower() for r in ["intern", "engineer", "developer", "trainee", "associate"]):
            if current_exp and current_exp.company:
                experience_structured.append(current_exp)
            current_exp = ParsedExperienceItem(
                company="Engineering Organization",
                designation=line.strip(),
                description="",
            )
        else:
            if current_exp:
                current_exp.description += (" " + cleaned if current_exp.description else cleaned)
            elif len(cleaned) > 20:
                current_exp = ParsedExperienceItem(
                    company="Engineering Organization",
                    designation="Intern / Technical Contributor",
                    description=cleaned,
                )
    if current_exp and current_exp.company:
        experience_structured.append(current_exp)

    # Parse Achievements
    for line in section_blocks["achievements"][:5]:
        achievements.append(line.lstrip("-*• 0123456789.").strip())

    # Build structured facts
    facts: list[ExtractedFactItem] = []
    if degree:
        facts.append(ExtractedFactItem(category="education", fact_key="degree", value=degree))
    if specialization:
        facts.append(ExtractedFactItem(category="education", fact_key="specialization", value=specialization))
    if college:
        facts.append(ExtractedFactItem(category="education", fact_key="college", value=college))
    if graduation_year:
        facts.append(ExtractedFactItem(category="education", fact_key="graduation_year", value=graduation_year))
    if professional_summary:
        facts.append(ExtractedFactItem(category="summary", fact_key="professional_summary", value=professional_summary[:500]))

    for s in all_extracted_skills[:20]:
        facts.append(ExtractedFactItem(category="technical_skills", fact_key=s.lower(), value=s.title()))

    for i, p in enumerate(projects_structured[:4]):
        tech_note = f" (Tech: {', '.join(p.technologies)})" if p.technologies else ""
        facts.append(ExtractedFactItem(
            category="projects",
            fact_key=f"project_{i+1}",
            value=f"{p.title}: {p.description[:250]}{tech_note}",
        ))

    for i, e in enumerate(experience_structured[:3]):
        facts.append(ExtractedFactItem(
            category="experience",
            fact_key=f"experience_{i+1}",
            value=f"{e.designation} at {e.company}: {e.description[:250]}",
        ))

    for i, ach in enumerate(achievements[:3]):
        facts.append(ExtractedFactItem(category="achievements", fact_key=f"achievement_{i+1}", value=ach[:250]))

    education_items = []
    if degree or college:
        education_items.append(
            ParsedEducationItem(
                degree=degree or "Degree / Academic Coursework",
                specialization=specialization,
                institution=college or "Accredited University / Institute",
                graduation_year=graduation_year,
            )
        )

    return ParsedResumeOut(
        filename=filename,
        candidate_name=candidate_name,
        email=email_match.group(0) if email_match else None,
        phone=phone_match.group(0) if phone_match else None,
        city=city,
        github_url=github_match.group(0) if github_match else None,
        linkedin_url=linkedin_match.group(0) if linkedin_match else None,
        portfolio_url=portfolio_match.group(0) if portfolio_match else None,
        professional_summary=professional_summary,
        education=education_items,
        categorized_skills=cat_skills,
        projects_structured=projects_structured,
        experience_structured=experience_structured,
        achievements=achievements,
        career_interests=career_interests,
        degree=degree,
        college=college,
        graduation_year=graduation_year,
        skills=[s.title() for s in all_extracted_skills],
        projects=[f"{p.title}: {p.description}" for p in projects_structured],
        experience=[f"{e.designation}: {e.description}" for e in experience_structured],
        raw_text_preview=text[:1500],
        facts=facts,
        warnings=warnings,
    )

