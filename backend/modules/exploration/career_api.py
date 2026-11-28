"""Business queries over the published dataset and Spark aggregates."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from backend.core.dependencies import Actor
from backend.core.errors import ApiError
from backend.modules.exploration.tinix_api import Token, Version, Year, dataset
from backend.modules.exploration.tinix_repository import cohort, query

router = APIRouter(prefix="/tinix", tags=["career discovery"])


@router.get("/discover")
def discover(
    request: Request,
    actor: Actor,
    version: Version,
    keyword: Annotated[str, Query(max_length=160)] = "",
    industry: Token = None,
    location: Token = None,
    after: Annotated[str, Query(pattern=r"^(j[0-9]+)?$", max_length=30)] = "",
    limit: Annotated[int, Query(ge=1, le=30)] = 12,
):
    db, scope = dataset(request, version)
    prefix, bind = cohort(None, industry, location, None)
    if keyword.strip():
        search = (
            "LET hits=(FOR j IN tn_job_search SEARCH ANALYZER(PHRASE(j.job_title,@q) "
            "OR PHRASE(j.company_name,@q),'job_terms_v1') "
            "RETURN CONCAT('tn_jobs/',j._key)) "
        )
        prefix = search + prefix
        source = "FOR id IN " + ("INTERSECTION(ids,hits)" if industry or location else "hits")
        bind["q"] = keyword.strip()
    elif prefix:
        source = "FOR id IN ids"
    else:
        source = "FOR j IN tn_jobs FILTER j._key>@after SORT j._key LIMIT @limit"
    if keyword.strip() or prefix:
        source += " FILTER id>@after_id SORT id LIMIT @limit LET j=DOCUMENT(id)"
        bind["after_id"] = "tn_jobs/" + after
    else:
        bind["after"] = after
    rows = query(
        db,
        prefix
        + " "
        + source
        + " RETURN {id:j._key,title:j.job_title,company:j.company_name,year:j.year,"
        "location:j.normalized_v2.locations.display,salary_source:j.salary}",
        {**bind, "limit": limit + 1},
    )
    return {
        **scope,
        "items": rows[:limit],
        "next": rows[limit - 1]["id"] if len(rows) > limit else None,
        "engine": "ArangoSearch + AQL",
    }


def market_data(db, scope):
    doc = db.collection("tn_analytics").get("market_v1")
    receipt = db.collection("tn_analytics").get("market_v1_receipt")
    if (
        not doc
        or not receipt
        or doc["data"]["source_manifest_sha256"] != scope["version"]
        or receipt["data"]["source_manifest_sha256"] != scope["version"]
        or receipt["data"].get("status") != "validated_market_v1"
        or receipt["data"].get("source_rows") != doc["data"]["denominator"]
    ):
        raise ApiError(503, "market_unavailable", "Published market aggregates unavailable")
    return doc["data"], receipt["data"]


@router.get("/market")
def market(
    request: Request, actor: Actor, version: Version, industry: Token = None, year: Year = None
):
    db, scope = dataset(request, version)
    data, receipt = market_data(db, scope)
    labels = {d["_key"]: d["label"] for d in db.collection("tn_skills").all()}
    if industry or year:
        # Industry labels overlap. Requiring one industry prevents summing overlapping jobs.
        if not industry:
            raise ApiError(422, "industry_required", "Choose an industry for year filtering")
        cubes = [
            r
            for r in data["industry_year"]
            if r["industry"] == industry and (year is None or r["year"] == year)
        ]
        denominator, counts = sum(r["jobs"] for r in cubes), {}
        for row in cubes:
            for skill in row["skills"]:
                counts[skill["id"]] = counts.get(skill["id"], 0) + skill["count"]
    else:
        denominator, counts = data["denominator"], data["skill_counts"]
    return {
        **scope,
        "denominator": denominator,
        "skills": [
            {"id": k, "label": labels.get(k, k), "count": v}
            for k, v in sorted(counts.items(), key=lambda r: (-r[1], r[0]))
        ],
        "pairs": [
            {**r, "a_label": labels.get(r["a"], r["a"]), "b_label": labels.get(r["b"], r["b"])}
            for r in sorted(data["co_mentions"], key=lambda r: -r["count"])[:20]
        ],
        "pairs_scope": "whole_dataset",
        "receipt": receipt,
    }


@router.get("/jobs/{job_id}/similar")
def similar(job_id: str, request: Request, actor: Actor, version: Version):
    import re

    if not re.fullmatch(r"j[0-9]{1,20}", job_id):
        raise ApiError(404, "not_found", "Content unavailable")
    db, scope = dataset(request, version)
    root = db.collection("tn_jobs").get(job_id)
    if not root:
        raise ApiError(404, "not_found", "Content unavailable")
    skills = root.get("skill_ids", [])
    cap = max(200, min(1500, 20000 // max(1, len(skills))))
    rows = (
        query(
            db,
            "LET refs=(FOR e IN tn_job_skills FILTER e._from==@root RETURN DISTINCT e._to) "
            "LET pools=(FOR ref IN refs RETURN (FOR e IN tn_job_skills FILTER e._to==ref SORT "
            "e._from LIMIT @cap RETURN DISTINCT e._from)) "
            "FOR id IN UNIQUE(FLATTEN(pools)) FILTER id!=@root LET j=DOCUMENT(id) "
            "LET overlap=LENGTH(INTERSECTION(@skills,j.skill_ids)) "
            "LET unionCount=LENGTH(UNION_DISTINCT(@skills,j.skill_ids)) "
            "LET score=unionCount>0?overlap/unionCount:0 FILTER score>0 SORT score "
            "DESC,overlap DESC,id LIMIT 8 "
            "RETURN "
            "{id:j._key,title:j.job_title,company:j.company_name,location:j.normalized_v2.locations.display,year:j.year,salary_source:j.salary,overlap,score}",
            {"root": root["_id"], "skills": skills, "cap": cap},
        )
        if skills
        else []
    )
    return {
        **scope,
        "items": rows,
        "engine": "ArangoDB two-hop skill edges",
        "candidate_limit_per_skill": cap,
        "exhaustive": False,
    }
