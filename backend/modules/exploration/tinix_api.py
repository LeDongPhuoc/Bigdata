"""Authenticated, read-only historical dataset analytics, separate from the seed catalog."""

import re
import unicodedata
from typing import Annotated

from fastapi import APIRouter, Query, Request

from backend.core.dependencies import Actor
from backend.core.errors import ApiError
from backend.core.schemas import Key
from backend.modules.exploration.tinix_repository import (
    browse_rows,
    cohort_skills,
    job_graph,
    query,
    summary_rows,
)
from backend.modules.profiles.repository import ProfileRepository

router = APIRouter(prefix="/tinix", tags=["tinix analytics"])
Token = Annotated[str | None, Query(pattern=r"^[A-Za-z0-9_-]{1,100}$", max_length=100)]


def dataset(request, version=None):
    db = getattr(request.app.state, "tinix_db", None)
    if db is None:
        raise ApiError(503, "tinix_unavailable", "Tinix is not configured")
    marker = db.collection("tn_import_runs").get("source")
    if not marker or marker.get("status") != "validated":
        raise ApiError(503, "tinix_unavailable", "Tinix validation is incomplete")
    current = marker["manifest_sha256"]
    if version is not None and version != current:
        raise ApiError(409, "tinix_version_changed", "Reload dataset metadata")
    return db, {"version": current, "run": marker["dataset_run"], "historical": True}


@router.get("/metadata")
def metadata(request: Request, actor: Actor):
    db, scope = dataset(request)
    facets = {}
    for name, collection in [
        ("industries", "tn_industries"),
        ("locations", "tn_locations"),
        ("skills", "tn_skills"),
    ]:
        facets[name] = query(
            db, "FOR d IN @@c SORT d._key RETURN {id:d._key,label:d.label}", {"@c": collection}
        )
    stats = db.collection("tn_analytics").get("statistics")
    quality = db.collection("tn_analytics").get("quality")
    if (
        not stats
        or not quality
        or stats["dataset_run"] != scope["run"]
        or quality["dataset_run"] != scope["run"]
    ):
        raise ApiError(503, "tinix_unavailable", "Analytics version is unavailable")
    # Salary aggregates remain withheld pending business outlier review.
    statistics = {
        k: stats["data"][k] for k in ["denominator", "years", "locations", "industries", "skills"]
    }
    for key in ["locations", "industries", "skills"]:
        labels = {row["id"]: row["label"] for row in facets[key]}
        statistics[key] = [
            {"value": labels.get(row["value"], row["value"]), "count": row["count"]}
            for row in statistics[key]
        ]
    return {**scope, "facets": facets, "statistics": statistics, "quality": quality["data"]}


Year = Annotated[int | None, Query(ge=1900, le=2100)]
Version = Annotated[str, Query(pattern=r"^[0-9a-f]{64}$")]


def normalized_label(value):
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def match_declared_skills(own, dictionary, aliases):
    """Match explicit skill entries, not prose in a CV summary or experience."""
    names = {}
    for key, label in dictionary.items():
        for value in [key, label, *aliases.get(key, [])]:
            names.setdefault(normalized_label(value), set()).add(key)
    mapped, unmapped = set(), []
    for skill in own:
        canonical = skill["slug"].replace("-", "_")
        if canonical in dictionary:
            mapped.add(canonical)
            continue
        for value in re.split(r"[;,\r\n]+", skill["name"]):
            value = value.strip()
            if not value:
                continue
            matches = names.get(normalized_label(value), set())
            if len(matches) == 1:
                mapped.update(matches)
            elif value not in unmapped:
                unmapped.append(value)
    return sorted(mapped), unmapped


@router.get("/profile-matches")
def profile_matches(request: Request, actor: Actor, version: Version, resume_id: Key | None = None):
    db, scope = dataset(request, version)
    if resume_id:
        from backend.modules.workspace.service import owned

        resume = owned(request.app.state.db, "resume_documents", actor, resume_id)
        own = [
            {"name": name, "slug": name.casefold().replace(" ", "-")} for name in resume["skills"]
        ]
        basis = "resume"
        industry_text = ""
    else:
        own = ProfileRepository(request.app.state.db).query(
            "FOR e IN has_skill FILTER e._from==@user LET s=DOCUMENT(e._to) "
            "FILTER s.status=='active' RETURN {name:s.name,slug:s.normalized_name}",
            user=actor["_id"],
        )
        basis = "profile"
        industry_text = actor.get("profile", {}).get("industry", "").strip()
    dictionary = {row["_key"]: row["label"] for row in db.collection("tn_skills").all()}
    rules_doc = db.collection("tn_analytics").get("rules")
    rules = (rules_doc or {}).get("data", {})
    mapped, unmapped = match_declared_skills(own, dictionary, rules.get("skills", {}))
    per_skill = max(200, min(5000, 30000 // max(1, len(mapped))))
    sectors = rules.get("sectors", {})
    sector_keys = (
        [
            key
            for key, aliases in sectors.items()
            if normalized_label(industry_text)
            in {normalized_label(key), *(normalized_label(alias) for alias in aliases)}
        ]
        if industry_text
        else []
    )
    industry_status = (
        "not_declared"
        if not industry_text
        else "matched"
        if len(sector_keys) == 1
        else "not_mapped"
    )
    rows = []
    if mapped and industry_status != "not_mapped":
        sector_filter = (
            " FILTER LENGTH(FOR s IN tn_job_industries "
            "FILTER s._from==id AND s._to==@sector RETURN 1)>0 "
            if sector_keys
            else " "
        )
        sector_bind = {"sector": "tn_industries/" + sector_keys[0]} if sector_keys else {}
        rows = query(
            db,
            "LET pools=(FOR ref IN @refs RETURN (FOR e IN tn_job_skills FILTER e._to==ref "
            "SORT e._from LIMIT @cap RETURN e._from)) "
            "FOR id IN UNIQUE(FLATTEN(pools)) "
            + sector_filter
            + "LET linked=(FOR e IN tn_job_skills FILTER e._from==id RETURN e._to) "
            "LET overlap=LENGTH(INTERSECTION(linked,@refs)) "
            + "SORT overlap DESC,id LIMIT 20 LET j=DOCUMENT(id) "
            "RETURN {id:j._key,title:j.job_title,company:j.company_name,year:j.year,"
            "location:j.normalized_v2.locations.display,salary_source:j.salary,"
            "matched:INTERSECTION(j.skill_ids,@skills),"
            "additional:MINUS(j.skill_ids,@skills),overlap}",
            {
                "refs": ["tn_skills/" + key for key in mapped],
                "cap": per_skill,
                "skills": mapped,
                **sector_bind,
            },
        )
    return {
        **scope,
        "items": rows,
        "mapped_skills": [{"id": key, "label": dictionary[key]} for key in mapped],
        "unmapped_skills": unmapped,
        "profile_skills_count": len(own),
        "candidate_limit_per_skill": per_skill,
        "exhaustive_ranking": False,
        "criteria_used": ["declared_skill_mentions"] + (["industry_filter"] if sector_keys else []),
        "criteria_not_used": ["salary", "seniority", "experience", "location"],
        "skill_labels": dictionary,
        "industry": industry_text,
        "industry_status": industry_status,
        "basis": basis,
    }


@router.get("/summary")
def summary(
    request: Request,
    actor: Actor,
    version: Version,
    year: Year = None,
    industry: Token = None,
    location: Token = None,
    skill: Token = None,
):
    db, scope = dataset(request, version)
    years = summary_rows(db, year, industry, location, skill)
    return {
        **scope,
        "engine": "ArangoDB AQL",
        "total": sum(r["count"] for r in years),
        "years": years,
    }


@router.get("/jobs")
def jobs(
    request: Request,
    actor: Actor,
    version: Version,
    year: Year = None,
    industry: Token = None,
    location: Token = None,
    skill: Token = None,
    after: Annotated[str, Query(pattern=r"^(j[0-9]+)?$", max_length=30)] = "",
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
):
    db, scope = dataset(request, version)
    rows = browse_rows(db, year, industry, location, skill, after, limit)
    return {
        **scope,
        "items": rows[:limit],
        "next": rows[limit - 1]["id"] if len(rows) > limit else None,
    }


@router.get("/cohort-skills")
def skills_in_cohort(
    request: Request,
    actor: Actor,
    version: Version,
    year: Year = None,
    industry: Token = None,
    location: Token = None,
    skill: Token = None,
):
    db, scope = dataset(request, version)
    return {**scope, **cohort_skills(db, year, industry, location, skill)}


@router.get("/jobs/{job_id}/graph")
def source_graph(request: Request, actor: Actor, job_id: str, version: Version):
    import re

    if not re.fullmatch(r"j[0-9]{1,20}", job_id):
        raise ApiError(404, "not_found", "Content unavailable")
    db, scope = dataset(request, version)
    doc = db.collection("tn_jobs").get(job_id)
    if not doc:
        raise ApiError(404, "not_found", "Content unavailable")
    return {**scope, **job_graph(db, doc)}


@router.get("/jobs/{job_id}")
def detail(request: Request, actor: Actor, job_id: str, version: Version):
    import re

    if not re.fullmatch(r"j[0-9]{1,20}", job_id):
        raise ApiError(404, "not_found", "Content unavailable")
    db, scope = dataset(request, version)
    doc = db.collection("tn_jobs").get(job_id)
    if not doc:
        raise ApiError(404, "not_found", "Content unavailable")
    fields = [
        "id",
        "job_title",
        "company_name",
        "year",
        "salary",
        "location",
        "job_industry",
        "job_type",
        "experience_level",
        "education_level",
        "job_position",
        "job_description",
        "requirements",
        "benefits",
        "duplicate_count",
        "normalized_v2",
        "positive_skill_ids",
    ]
    return {**scope, "job": {key: doc.get(key) for key in fields}}
