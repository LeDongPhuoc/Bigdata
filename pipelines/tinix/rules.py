"""Conservative Silver-core rules. Unknown values stay unknown."""

import hashlib
import re
import unicodedata
from decimal import Decimal, InvalidOperation

RULES_VERSION = "tinix-silver-core-v1"
PLACEHOLDERS = {"", "không", "chưa cập nhật", "đang cập nhật", "chưa xác định", "n/a"}


def clean(value):
    if value is None:
        return None
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", value)).strip() or None


def label(value):
    text = clean(value)
    return None if text is None or text.casefold() in PLACEHOLDERS else text


def key(namespace, value):
    return hashlib.sha256((namespace + ":" + value.casefold()).encode()).hexdigest()[:32]


# Internal source-label vocabulary, NOT current official administrative codes.
# Old province names are retained as historical labels, never silently merged.
PROVINCES = (
    "Hà Nội; Hồ Chí Minh; Hải Phòng; Đà Nẵng; Cần Thơ; Thừa Thiên Huế; Huế; "
    "An Giang; Bà Rịa Vũng Tàu; Bắc Giang; Bắc Kạn; Bạc Liêu; Bắc Ninh; Bến Tre; "
    "Bình Định; Bình Dương; Bình Phước; Bình Thuận; Cà Mau; Cao Bằng; Đắk Lắk; "
    "Đắk Nông; Điện Biên; Đồng Nai; Đồng Tháp; Gia Lai; Hà Giang; Hà Nam; Hà Tĩnh; "
    "Hải Dương; Hậu Giang; Hòa Bình; Hưng Yên; Khánh Hòa; Kiên Giang; Kon Tum; "
    "Lai Châu; Lâm Đồng; Lạng Sơn; Lào Cai; Long An; Nam Định; Nghệ An; Ninh Bình; "
    "Ninh Thuận; Phú Thọ; Phú Yên; Quảng Bình; Quảng Nam; Quảng Ngãi; Quảng Ninh; "
    "Quảng Trị; Sóc Trăng; Sơn La; Tây Ninh; Thái Bình; Thái Nguyên; Thanh Hóa; "
    "Tiền Giang; Trà Vinh; Tuyên Quang; Vĩnh Long; Vĩnh Phúc; Yên Bái"
).split("; ")
LOCATION_ALIASES = {p.casefold(): p for p in PROVINCES}
LOCATION_ALIASES.update(
    {
        "hcm": "Hồ Chí Minh",
        "tp.hcm": "Hồ Chí Minh",
        "tp hcm": "Hồ Chí Minh",
        "tp. hồ chí minh": "Hồ Chí Minh",
        "tp hồ chí minh": "Hồ Chí Minh",
        "hanoi": "Hà Nội",
        "ha noi": "Hà Nội",
        "hn": "Hà Nội",
        "bà rịa - vũng tàu": "Bà Rịa Vũng Tàu",
        "bà rịa-vũng tàu": "Bà Rịa Vũng Tàu",
        "hoà bình": "Hòa Bình",
        "thanh hoá": "Thanh Hóa",
    }
)


def locations(value):
    """Split ONLY semicolons. Recognize exact labels, not arbitrary addresses."""
    text = label(value)
    if text is None:
        return {"segments": [], "ids": [], "labels": [], "display": None, "status": "missing"}
    segments, ids, names, display = [], [], [], []
    for part in text.split(";"):
        part = clean(part)
        if part and part not in segments:
            segments.append(part)
            canonical = LOCATION_ALIASES.get(part.casefold())
            display_part = canonical or part
            if display_part.casefold() not in {p.casefold() for p in display}:
                display.append(display_part)
            if canonical and canonical not in names:
                names.append(canonical)
                ids.append(key("source_location_label_v1", canonical))
    if not segments:
        return {"segments": [], "ids": [], "labels": [], "display": None, "status": "missing"}
    status = (
        "resolved_labels"
        if all(p.casefold() in LOCATION_ALIASES for p in segments)
        else "unresolved"
    )
    return {
        "segments": segments,
        "ids": ids,
        "labels": names,
        "display": "; ".join(display),
        "status": status,
    }


INDUSTRIES = {
    "sales": ["Bán hàng - Kinh doanh", "Bán hàng – Kinh doanh", "Nhân viên kinh doanh"],
    "customer_service": ["Chăm sóc khách hàng"],
    "accounting": ["Kế toán / Kiểm toán", "Kế toán/Kiểm toán", "Kế toán - Kiểm toán"],
    "construction": ["Xây dựng"],
    "engineering": ["Khoa học - Kỹ thuật"],
    "education": ["Giáo dục - Đào tạo"],
    "software": ["IT phần mềm", "Công nghệ thông tin"],
    "marketing": ["Marketing - PR"],
    "consulting": ["Tư vấn"],
    "manufacturing": ["Sản xuất - Lắp ráp - Chế biến"],
    "mechanical": ["Cơ khí - Ô tô - Tự động hóa"],
    "general_labor": ["Lao động phổ thông"],
    "other": ["Nghề nghiệp khác"],
    "finance": ["Ngân hàng", "Tài chính / Đầu tư", "Tài chính - Đầu tư"],
    "hr": ["Nhân sự"],
}
INDUSTRY_ALIASES = {name.casefold(): code for code, names in INDUSTRIES.items() for name in names}


def industries(value):
    text = label(value)
    if text is None:
        return {"ids": [], "status": "missing"}
    if text.casefold() in INDUSTRY_ALIASES:
        return {"ids": [INDUSTRY_ALIASES[text.casefold()]], "status": "mapped"}
    # A whole accounting label is mapped above before any multi-label split.
    parts = [p.strip().casefold() for p in text.split("/")]
    ids = sorted({INDUSTRY_ALIASES[p] for p in parts if p in INDUSTRY_ALIASES})
    return {
        "ids": ids,
        "status": "mapped" if ids and all(p in INDUSTRY_ALIASES for p in parts) else "unresolved",
    }


def experience(value):
    result = {
        "min_years": None,
        "max_years": None,
        "lower_inclusive": None,
        "upper_inclusive": None,
        "status": "unresolved",
    }
    text = label(value)
    if text is None:
        return {**result, "status": "missing"}
    text = text.casefold()
    if text in {"không yêu cầu kinh nghiệm", "chưa có kinh nghiệm", "không cần kinh nghiệm"}:
        return {
            **result,
            "min_years": Decimal(0),
            "lower_inclusive": True,
            "status": "no_experience_required",
        }
    match = re.fullmatch(
        r"(?:(dưới|trên|hơn|từ)\s+)?(\d+(?:[.,]\d+)?)\s*năm(?:\s*(?:trở lên|kinh nghiệm))?", text
    )
    if match:
        qualifier, number = match.groups()
        number = Decimal(number.replace(",", "."))
        if number > 100:
            return result
        if qualifier == "dưới":
            return {
                **result,
                "max_years": number,
                "upper_inclusive": False,
                "status": "upper_bound",
            }
        return {
            **result,
            "min_years": number,
            "lower_inclusive": qualifier not in {"trên", "hơn"},
            "status": "lower_bound_from_label",
        }
    match = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*[-–]\s*(\d+(?:[.,]\d+)?)\s*năm", text)
    if match:
        lo, hi = [Decimal(n.replace(",", ".")) for n in match.groups()]
        if 0 <= lo <= hi <= 100:
            return {
                "min_years": lo,
                "max_years": hi,
                "lower_inclusive": True,
                "upper_inclusive": True,
                "status": "range",
            }
    return result


def job_type(value):
    text = (clean(value) or "").casefold()
    contracts = {
        "toàn thời gian": "full_time",
        "bán thời gian": "part_time",
        "thực tập": "internship",
        "thực tập sinh": "internship",
        "thời vụ": "temporary",
        "hợp đồng": "contract",
    }
    modes = {"remote": "remote", "từ xa": "remote", "hybrid": "hybrid", "onsite": "onsite"}
    return {
        "contract_type": contracts.get(text),
        "work_mode": modes.get(text),
        "status": "mapped" if text in contracts or text in modes else "unresolved",
    }


def money(number, currency, millions=False):
    if millions:
        if not re.fullmatch(r"\d+(?:[.,]\d{1,2})?", number):
            raise ValueError("ambiguous million separator")
        return Decimal(number.replace(",", ".")) * 1000000
    if currency == "VND":
        if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", number):
            return Decimal(number.replace(".", "").replace(",", ""))
        if re.fullmatch(r"\d+", number):
            return Decimal(number)
        raise ValueError("ambiguous VND separator")
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?", number):
        return Decimal(number.replace(",", ""))
    if re.fullmatch(r"\d+(?:\.\d{1,2})?", number):
        return Decimal(number)
    raise ValueError("ambiguous USD separator")


def salary(value):
    result = {
        "min_original": None,
        "max_original": None,
        "currency": None,
        "pay_period": None,
        "gross_net": None,
        "min_vnd": None,
        "max_vnd": None,
        "min_million_vnd": None,
        "max_million_vnd": None,
        "lower_inclusive": None,
        "upper_inclusive": None,
        "status": "unresolved",
        "fx_status": "not_applicable",
    }
    text = clean(value)
    if text is None:
        return {**result, "status": "missing"}
    text = text.casefold().replace("–", "-").replace("—", "-")
    if re.search(r"thỏa thuận|thoả thuận|cạnh tranh|đang cập nhật|chưa cập nhật", text):
        return {**result, "status": "negotiable_or_unspecified"}
    periods = {
        name
        for name, pattern in {
            "month": r"/\s*(?:tháng|month)\b",
            "year": r"/\s*(?:năm|year)\b",
            "day": r"/\s*(?:ngày|day)\b",
            "hour": r"/\s*(?:giờ|hour)\b",
        }.items()
        if re.search(pattern, text)
    }
    if len(periods) > 1:
        return {**result, "status": "ambiguous_period"}
    result["pay_period"] = next(iter(periods), None)
    gross, net = bool(re.search(r"\bgross\b", text)), bool(re.search(r"\bnet\b", text))
    result["gross_net"] = "gross" if gross and not net else "net" if net and not gross else None
    text = re.sub(r"/\s*(?:tháng|month|năm|year|ngày|day|giờ|hour)\b", "", text)
    text = re.sub(r"\(?\b(?:gross|net)\b\)?", "", text).strip()
    usd = bool(re.search(r"\busd\b|\$", text))
    vnd = bool(re.search(r"\bvnd\b|vnđ|đồng|triệu|\bđ\b", text))
    if usd and vnd:
        return {**result, "status": "ambiguous_currency"}
    currency = "USD" if usd else "VND" if vnd else None
    if currency is None:
        return {**result, "status": "unknown_currency"}
    result["currency"] = currency
    millions = "triệu" in text
    text = re.sub(r"usd|\$|vnd|vnđ|đồng|triệu|\bđ\b", "", text).strip()
    match = re.fullmatch(
        r"(?:(trên|dưới|từ|đến|tới|up to)\s+)?([\d.,]+)(?:\s*-\s*([\d.,]+))?", text
    )
    if not match:
        return result
    qualifier, first, second = match.groups()
    try:
        a = money(first, currency, millions)
        b = money(second, currency, millions) if second is not None else a
        if min(a, b) <= 0:
            return {**result, "status": "nonpositive_bound"}
        if a > b:
            return {**result, "status": "reversed_bounds"}
        if max(a, b) >= Decimal("10000000000000000"):
            return {**result, "status": "overflow"}
        if qualifier and second is not None:
            return {**result, "status": "ambiguous_bounds"}
        lo = None if qualifier in {"dưới", "đến", "tới", "up to"} else a
        hi = None if qualifier in {"trên", "từ"} else b
        result.update(
            min_original=lo,
            max_original=hi,
            lower_inclusive=None if lo is None else qualifier != "trên",
            upper_inclusive=None if hi is None else qualifier != "dưới",
            status="one_sided" if qualifier else "range" if second else "single_value",
        )
        if currency == "VND":
            result.update(
                min_vnd=lo,
                max_vnd=hi,
                min_million_vnd=None if lo is None else lo / 1000000,
                max_million_vnd=None if hi is None else hi / 1000000,
                fx_status="not_required",
            )
        else:
            result["fx_status"] = "pending_rate_confirmation"
        return result
    except (InvalidOperation, ValueError):
        return {**result, "status": "ambiguous_separators"}


def normalize_record(
    title, company, location, industry, exp, salary_raw, kind, education, position
):
    title_clean, company_clean = label(title), label(company)
    loc, sector, years, pay, contract = (
        locations(location),
        industries(industry),
        experience(exp),
        salary(salary_raw),
        job_type(kind),
    )
    flags = []
    if title_clean is None:
        flags.append("missing_title")
    if company_clean is None:
        flags.append("missing_company")
    for field, item, accepted in [
        ("location", loc, {"resolved_labels"}),
        ("industry", sector, {"mapped"}),
        (
            "experience",
            years,
            {"no_experience_required", "upper_bound", "lower_bound_from_label", "range"},
        ),
        ("salary", pay, {"range", "single_value", "one_sided"}),
    ]:
        if item["status"] not in accepted:
            flags.append(field + "_" + item["status"])
    if pay["pay_period"] is None:
        flags.append("salary_period_unknown")
    if pay["fx_status"] == "pending_rate_confirmation":
        flags.append("salary_fx_pending")
    return {
        "title": title_clean,
        "company_label": company_clean,
        "company_label_id": None
        if company_clean is None
        else key("source_company_label_v1", company_clean),
        "locations": loc,
        "industries": sector,
        "experience": years,
        "salary": pay,
        "job_type": contract,
        "education": label(education),
        "position": label(position),
        "quality_flags": flags,
    }
