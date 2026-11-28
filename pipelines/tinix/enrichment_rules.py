"""Versioned, source-evidenced enrichment; no inferred recruitment or skill level."""

import re
import unicodedata

from pipelines.tinix.rules import (
    INDUSTRIES,
    LOCATION_ALIASES,
    clean,
    experience,
    key,
    label,
    salary,
)

VERSION = "tinix-enriched-v2"


def fold(text):
    return "".join(
        c for c in unicodedata.normalize("NFD", text.casefold()) if unicodedata.category(c) != "Mn"
    ).replace("đ", "d")


REGION_ALIASES = {fold(a): b for a, b in LOCATION_ALIASES.items()}
REGION_ALIASES.update(
    {
        "ho chi minh": "Hồ Chí Minh",
        "tphcm": "Hồ Chí Minh",
        "tp. hcm": "Hồ Chí Minh",
        "sai gon": "Hồ Chí Minh",
    }
)
REGION_PATTERN = re.compile(
    r"(?<!\w)(?:"
    + "|".join(re.escape(x) for x in sorted(REGION_ALIASES, key=len, reverse=True))
    + r")(?!\w)"
)


def resolve_locations(value):
    text = label(value)
    if text is None:
        return {
            "segments": [],
            "ids": [],
            "labels": [],
            "display": None,
            "status": "missing",
            "evidence": [],
        }
    # Pipe is an observed source delimiter; commas remain inside addresses.
    segments = list(dict.fromkeys(clean(s) for s in re.split(r"[;|]", text) if clean(s)))
    names, evidence, unresolved, ambiguous = [], [], 0, 0
    for segment in segments:
        normalized = fold(segment)
        matches = []
        for match in REGION_PATTERN.finditer(normalized):
            prefix = normalized[max(0, match.start() - 25) : match.start()]
            suffix = normalized[match.end() : match.end() + 10]
            if (
                REGION_ALIASES[match.group()] == "Điện Biên"
                and re.match(r"\s+phu\b", suffix)
                or REGION_ALIASES[match.group()] == "Kon Tum"
                and re.search(r"nguy nhu\s*$", prefix)
            ):
                continue
            if re.search(r"(?:duong|(?<!thanh )pho|street|quan|huyen|phuong|xa)\s*$", prefix):
                continue  # do not turn a street/ward name into a province
            matches.append((REGION_ALIASES[match.group()], match.group()))
        candidates = sorted({name for name, _ in matches})
        if len(candidates) == 1:
            name = candidates[0]
            if name not in names:
                names.append(name)
            evidence.append(f"{segment} => {name}")
        elif len(candidates) > 1:
            ambiguous += 1
            evidence.append(f"AMBIGUOUS: {segment} => {'; '.join(candidates)}")
        else:
            unresolved += 1
    status = (
        "resolved_explicit"
        if not unresolved and not ambiguous and names
        else "partial"
        if names
        else "ambiguous"
        if ambiguous
        else "unresolved"
    )
    return {
        "segments": segments,
        "ids": [key("source_location_label_v1", n) for n in names],
        "labels": names,
        "display": "; ".join(segments),
        "status": status,
        "evidence": evidence,
    }


# Local project taxonomy derived from observed source labels, not an official classification.
SECTORS = {
    **{code: list(names) for code, names in INDUSTRIES.items()},
    "sales": [
        "Bán hàng - Kinh doanh",
        "Bán hàng",
        "Kinh doanh",
        "Nhân viên kinh doanh",
        "Phát triển thị trường",
        "Kinh doanh/Bán hàng",
    ],
    "accounting": ["Kế toán", "Kiểm toán", "Kế toán - Kiểm toán"],
    "finance": [
        "Tài chính",
        "Đầu tư",
        "Tài chính - Đầu tư - Chứng Khoán",
        "Chứng khoán",
        "Tài chính - Đầu tư",
    ],
    "banking": ["Ngân hàng"],
    "marketing": [
        "Marketing",
        "PR",
        "Quảng cáo",
        "Marketing - PR",
        "Tiếp thị",
        "Tiếp thị - Quảng cáo",
        "Thông tin - Truyền thông - Quảng cáo",
    ],
    "education": ["Giáo dục - Đào tạo", "Giáo dục", "Đào tạo"],
    "translation": ["Biên phiên dịch", "Biên dịch", "Phiên dịch"],
    "administration": [
        "Hành chính - Thư ký",
        "Thư ký - Trợ lý",
        "Hành chính - Văn phòng",
        "Hành chính",
        "Thư ký",
    ],
    "healthcare": ["Y tế - Chăm sóc sức khỏe", "Y tế", "Chăm sóc sức khỏe", "Y tế - Dược"],
    "pharmaceutical": ["Dược phẩm", "Dược", "Sinh học"],
    "maintenance": ["Vận hành - Bảo trì - Bảo dưỡng", "Bảo trì", "Bảo dưỡng"],
    "electrical": ["Điện - Điện tử - Điện lạnh", "Điện", "Điện tử", "Điện lạnh"],
    "hospitality": [
        "Khách sạn - Nhà hàng - Du lịch",
        "Khách sạn - Nhà hàng",
        "Nhà hàng",
        "Khách sạn",
        "Du lịch",
    ],
    "retail": ["Bán sỉ - Bán lẻ - Quản lý cửa hàng", "Bán lẻ", "Bán sỉ", "Quản lý cửa hàng"],
    "real_estate": ["Bất động sản"],
    "food": ["Thực phẩm - Đồ uống", "Công nghệ thực phẩm - Dinh dưỡng", "Thực phẩm", "Đồ uống"],
    "transport": [
        "Vận Tải - Lái xe - Giao nhận",
        "Giao nhận",
        "Vận chuyển",
        "Kho bãi",
        "Lái xe",
        "Vận tải",
    ],
    "logistics": [
        "Xuất Nhập Khẩu",
        "Thu mua - Kho Vận - Chuỗi cung ứng",
        "Thu mua",
        "Kho vận",
        "Chuỗi cung ứng",
        "Logistics",
        "Vật tư",
        "Thiết bị",
        "Mua hàng",
    ],
    "textile": ["Dệt may - Da giày - Thời trang", "Dệt may", "Thời trang", "Da giày"],
    "architecture": [
        "Kiến trúc - Thiết kế nội ngoại thất",
        "Kiến trúc - Thiết kế nội thất",
        "Kiến trúc",
    ],
    "legal": ["Luật - Pháp Lý - Tuân thủ", "Luật", "Pháp luật", "Pháp lý", "Tuân thủ"],
    "quality": ["Quản lý tiêu chuẩn và chất lượng", "QA-QC", "Thẩm định", "Giám định"],
    "design": [
        "Thiết kế - Sáng tạo nghệ thuật",
        "Thiết kế - Mỹ thuật",
        "Thiết kế đồ họa - Web",
        "Thiết kế",
        "Sáng tạo",
        "Thiết kế đồ họa (Graphic Design)",
        "Thiết kế đồ hoạ",
        "Giao diện",
        "Trải nghiệm",
    ],
    "project_management": ["Quản lý dự án"],
    "software": [
        "IT Phần mềm",
        "Công nghệ thông tin",
        "Việc làm IT",
        "Software Engineering",
        "Software Engineer",
        "Backend Developer",
        "Frontend Developer",
        "Fullstack Developer",
        "Mobile Developer",
        "Software Testing",
        "Manual Tester",
        "Software Tester (Automation & Manual)",
        "Software Design",
        "Sales IT Phần mềm",
        "Kinh doanh phần mềm",
    ],
    "it_infrastructure": [
        "IT Phần cứng - Mạng",
        "IT Infrastructure and Operations",
        "IT Helpdesk",
        "IT support",
    ],
    "engineering": ["Khoa học - Kỹ thuật", "Kỹ thuật", "Tư vấn kỹ thuật"],
    "customer_service": ["Chăm sóc khách hàng", "Tư vấn dịch vụ khách hàng", "Dịch vụ khách hàng"],
    "agriculture": ["Nông - Lâm - Ngư nghiệp", "Nông nghiệp", "Lâm nghiệp", "Ngư nghiệp"],
    "beauty": ["Làm đẹp", "Thể lực", "Spa"],
    "insurance": ["Bảo hiểm"],
    "security": ["An ninh - Bảo vệ", "An ninh", "Bảo vệ"],
    "manufacturing": ["Sản xuất - Lắp ráp - Chế biến", "Công nghiệp"],
}
SECTOR_LOOKUP = {fold(name): code for code, names in SECTORS.items() for name in names}


def resolve_industries(value):
    text = label(value)
    if text is None:
        return {"ids": [], "source_tokens": [], "unresolved_tokens": [], "status": "missing"}
    tokens = list(dict.fromkeys(t.strip() for t in re.split(r"[,;/|]", text) if t.strip()))
    codes, unknown = [], []
    for token in tokens:
        code = SECTOR_LOOKUP.get(fold(token))
        if code:
            if code not in codes:
                codes.append(code)
        else:
            unknown.append(token)
    return {
        "ids": sorted(codes),
        "source_tokens": tokens,
        "unresolved_tokens": unknown,
        "status": "mapped" if codes and not unknown else "partial" if codes else "unresolved",
    }


def resolve_salary(value):
    text = clean(value)
    if text:
        # Observed source form: "10000000 - 15000000 VND MONTH".
        for token, period in [
            ("MONTH", "tháng"),
            ("YEAR", "năm"),
            ("DAY", "ngày"),
            ("HOUR", "giờ"),
        ]:
            text = re.sub(r"(?<![/\w])" + token + r"\b", "/" + period, text, flags=re.I)
    return salary(text)


def resolve_job_type(value):
    contracts = {
        "toàn thời gian": "full_time",
        "bán thời gian": "part_time",
        "thực tập": "internship",
        "thực tập sinh": "internship",
        "thời vụ": "temporary",
        "hợp đồng": "contract",
        "freelance": "freelance",
        "theo ca": "shift",
    }
    modes = {"remote": "remote", "từ xa": "remote", "hybrid": "hybrid", "onsite": "onsite"}
    tokens = [t.strip().casefold() for t in re.split(r"[,;]", label(value) or "") if t.strip()]
    return {
        "contract_types": sorted({contracts[t] for t in tokens if t in contracts}),
        "work_modes": sorted({modes[t] for t in tokens if t in modes}),
        "status": "mapped"
        if tokens and all(t in contracts or t in modes for t in tokens)
        else "missing"
        if not tokens
        else "unresolved",
    }


# Multi-industry vocabulary. Ambiguous one-letter languages (C/R) deliberately omitted.
SKILLS = {
    "python": ["Python"],
    "sql": ["SQL"],
    "arango": ["ArangoDB", "Arango"],
    "react": ["React", "ReactJS", "React.js"],
    "javascript": ["JavaScript"],
    "typescript": ["TypeScript"],
    "java": ["Java"],
    "csharp": ["C#"],
    "cpp": ["C++"],
    "dotnet": [".NET", "ASP.NET"],
    "nodejs": ["Node.js", "NodeJS"],
    "html": ["HTML", "HTML5"],
    "css": ["CSS", "CSS3"],
    "git": ["Git"],
    "docker": ["Docker"],
    "kubernetes": ["Kubernetes", "K8s"],
    "spark": ["Apache Spark", "PySpark"],
    "excel": ["Excel", "Microsoft Excel", "MS Excel"],
    "word": ["Microsoft Word", "MS Word"],
    "powerpoint": ["PowerPoint"],
    "office": ["Microsoft Office", "MS Office", "tin học văn phòng"],
    "power_bi": ["Power BI", "PowerBI"],
    "tableau": ["Tableau"],
    "mysql": ["MySQL"],
    "postgresql": ["PostgreSQL", "Postgres"],
    "mongodb": ["MongoDB"],
    "aws": ["AWS", "Amazon Web Services"],
    "azure": ["Azure"],
    "linux": ["Linux"],
    "english": ["tiếng Anh", "English"],
    "chinese": ["tiếng Trung", "Chinese", "tiếng Hoa"],
    "japanese": ["tiếng Nhật", "Japanese"],
    "korean": ["tiếng Hàn", "Korean"],
    "communication": ["giao tiếp", "communication skills"],
    "teamwork": ["làm việc nhóm", "teamwork", "team player"],
    "negotiation": ["đàm phán", "negotiation"],
    "presentation": ["thuyết trình", "presentation skills"],
    "problem_solving": ["giải quyết vấn đề", "problem-solving", "problem solving"],
    "time_management": ["quản lý thời gian", "time management"],
    "leadership": ["lãnh đạo", "leadership"],
    "planning": ["lập kế hoạch", "planning skills"],
    "autocad": ["AutoCAD"],
    "revit": ["Revit"],
    "solidworks": ["SolidWorks"],
    "photoshop": ["Photoshop"],
    "illustrator": ["Adobe Illustrator"],
    "figma": ["Figma"],
    "sap": ["SAP"],
    "erp": ["ERP"],
    "crm": ["CRM"],
    "salesforce": ["Salesforce"],
    "accounting_software": ["phần mềm kế toán", "accounting software"],
    "misa": ["MISA"],
    "ifrs": ["IFRS"],
    "vas": ["chuẩn mực kế toán Việt Nam", "Vietnamese Accounting Standards"],
    "iso9001": ["ISO 9001", "ISO9001"],
    "haccp": ["HACCP"],
    "gmp": ["GMP"],
    "cnc": ["CNC"],
    "seo": ["SEO"],
    "google_ads": ["Google Ads", "Google Adwords"],
    "facebook_ads": ["Facebook Ads"],
    "content_writing": ["viết nội dung", "content writing"],
}
SKILL_ALIASES = {alias.casefold(): code for code, aliases in SKILLS.items() for alias in aliases}
SKILL_PATTERN = re.compile(
    r"(?<!\w)(?:"
    + "|".join(re.escape(x) for x in sorted(SKILL_ALIASES, key=len, reverse=True))
    + r")(?!\w)",
    re.I,
)


def extract_skills(requirements, description):
    evidence = []
    for field, text in [("requirements", requirements), ("job_description", description)]:
        text = unicodedata.normalize("NFC", text or "")
        seen = set()
        for match in SKILL_PATTERN.finditer(text):
            code = SKILL_ALIASES[match.group().casefold()]
            if code in seen:
                continue
            seen.add(code)
            prefix = re.split(r"[.;\n]", text[max(0, match.start() - 55) : match.start()])[-1]
            negated = bool(re.search(r"không (?:yêu cầu|cần)|not required|no need", prefix, re.I))
            evidence.append(
                {
                    "skill_id": code,
                    "field": field,
                    "alias": match.group(),
                    "start": match.start(),
                    "end": match.end(),
                    "snippet": text[max(0, match.start() - 55) : match.end() + 70],
                    "polarity": "negated" if negated else "mention",
                }
            )
    return evidence


def enrich(location, industry, salary_raw, kind, exp, requirements, description):
    skills = extract_skills(requirements, description)
    return {
        "locations": resolve_locations(location),
        "industries": resolve_industries(industry),
        "salary": resolve_salary(salary_raw),
        "job_type": resolve_job_type(kind),
        "experience": experience(exp),
        "skills": skills,
        "skill_status": "dictionary_mentions_found"
        if any(s["polarity"] == "mention" for s in skills)
        else "no_positive_dictionary_match",
    }
