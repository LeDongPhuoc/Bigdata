"""Bound AQL using graph endpoint indexes; counts never read long job descriptions."""


def query(db, aql, bind=None):
    return list(db.aql.execute(aql, bind_vars=bind or {}, max_runtime=4, memory_limit=60000000))


def cohort(year, industry, location, skill):
    statements, names, bind = [], [], {}
    if year is not None:
        statements.append(
            "LET by_year=(FOR j IN tn_jobs "
            "OPTIONS {indexHint:'idx_tinix_year_keys',forceIndexHint:true} "
            "FILTER j.year==@year RETURN CONCAT('tn_jobs/',j._key))"
        )
        names.append("by_year")
        bind["year"] = year
    for name, value, edge, target in [
        ("industry", industry, "tn_job_industries", "tn_industries"),
        ("location", location, "tn_job_locations", "tn_locations"),
        ("skill", skill, "tn_job_skills", "tn_skills"),
    ]:
        if value is not None:
            statements.append(
                f"LET by_{name}=(FOR e IN {edge} FILTER e._to==@{name} RETURN e._from)"
            )
            names.append("by_" + name)
            bind[name] = target + "/" + value
    if names:
        intersection = (
            f"INTERSECTION({','.join(names)})" if len(names) > 1 else f"UNIQUE({names[0]})"
        )
        statements.append("LET ids=" + intersection)
    return " ".join(statements), bind


def summary_rows(db, year=None, industry=None, location=None, skill=None):
    prefix, bind = cohort(year, industry, location, skill)
    if not prefix:
        return query(
            db,
            "FOR j IN tn_jobs COLLECT value=j.year WITH COUNT INTO n "
            "SORT value RETURN {value,count:n}",
        )
    if year is not None:
        return query(db, prefix + " RETURN {value:@year,count:LENGTH(ids)}", bind)
    stats = db.collection("tn_analytics").get("statistics")["data"]
    return query(
        db,
        prefix + " FOR y IN @years "
        "LET by_year=(FOR j IN tn_jobs "
        "OPTIONS {indexHint:'idx_tinix_year_keys',forceIndexHint:true} "
        "FILTER j.year==y RETURN CONCAT('tn_jobs/',j._key)) "
        "LET n=LENGTH(INTERSECTION(ids,by_year)) FILTER n>0 "
        "SORT y RETURN {value:y,count:n}",
        {**bind, "years": [r["value"] for r in stats["years"]]},
    )


def browse_rows(db, year=None, industry=None, location=None, skill=None, after="", limit=20):
    prefix, bind = cohort(year, industry, location, skill)
    if prefix:
        source = (
            prefix + " FOR id IN ids FILTER id > @after_id SORT id LIMIT @limit LET j=DOCUMENT(id)"
        )
        bind["after_id"] = "tn_jobs/" + after
    else:
        source = "FOR j IN tn_jobs FILTER j._key > @after SORT j._key LIMIT @limit"
        bind["after"] = after
    return query(
        db,
        source + " RETURN {id:j._key,title:j.job_title,"
        "company:j.company_name,year:j.year,location:j.normalized_v2.locations.display,"
        "salary_source:j.salary,duplicate_count:j.duplicate_count}",
        {**bind, "limit": limit + 1},
    )


def cohort_skills(db, year=None, industry=None, location=None, skill=None):
    prefix, bind = cohort(year, industry, location, skill)
    labels = {d["_key"]: d["label"] for d in db.collection("tn_skills").all()}
    if not prefix:
        stats = db.collection("tn_analytics").get("statistics")["data"]
        return {
            "denominator": stats["denominator"],
            "skills": [
                {"value": labels.get(r["value"], r["value"]), "count": r["count"]}
                for r in stats["skills"]
            ],
            "engine": "Spark persisted aggregates",
        }
    # Only short IDs cross the driver boundary, never the long source descriptions.
    # Distinct IDs form disjoint batches, so per-skill distinct counts are additive.
    ids = query(db, prefix + " FOR id IN ids RETURN id", bind)
    counts = {}
    for start in range(0, len(ids), 20000):
        rows = query(
            db,
            "FOR e IN tn_job_skills FILTER e._from IN @ids "
            "COLLECT ref=e._to AGGREGATE n=COUNT_DISTINCT(e._from) OPTIONS {method:'hash'} "
            "RETURN {id:PARSE_IDENTIFIER(ref).key,count:n}",
            {"ids": ids[start : start + 20000]},
        )
        for row in rows:
            counts[row["id"]] = counts.get(row["id"], 0) + row["count"]
    return {
        "denominator": len(ids),
        "skills": [
            {"value": labels.get(key, key), "count": value}
            for key, value in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        ],
        "engine": "ArangoDB AQL",
    }


def job_graph(db, doc):
    rows = query(
        db,
        "FOR v,e IN 1..1 OUTBOUND @root tn_job_skills,tn_job_locations,"
        "tn_job_industries,tn_job_company_labels "
        "OPTIONS {order:'bfs',uniqueVertices:'global'} LIMIT 81 "
        "RETURN {id:v._id,label:v.label,edge:e._id}",
        {"root": doc["_id"]},
    )
    kinds = {
        "tn_skills": "skill",
        "tn_locations": "location",
        "tn_industries": "industry",
        "tn_company_labels": "company_label",
    }
    nodes = [{"id": doc["_id"], "label": doc.get("job_title") or "Chưa có tiêu đề", "kind": "job"}]
    nodes.extend(
        {"id": r["id"], "label": r["label"], "kind": kinds[r["id"].split("/")[0]]}
        for r in rows[:80]
    )
    return {
        "nodes": nodes,
        "edges": [{"id": r["edge"], "source": doc["_id"], "target": r["id"]} for r in rows[:80]],
        "truncated": len(rows) > 80,
        "node_limit": 81,
    }
