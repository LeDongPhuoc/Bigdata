from backend.core.errors import missing, require
from backend.core.policy import actor_check, revision
from backend.core.repository import Repository
from backend.core.schemas import public
from backend.core.transactions import transaction
from backend.core.workflow import audit


def repo(db, collection):
    value = Repository(db)
    value.collection = collection
    return value


def owned(db, collection, actor, key):
    doc = repo(db, collection).get(key)
    if doc["user_id"] != actor["_id"]:
        raise missing()
    return doc


def view(doc):
    result = public(doc, omit=("user_id",))
    if "resume_id" in result and result["resume_id"]:
        result["resume_id"] = result["resume_id"].split("/")[-1]
    return result


class Workspace:
    def __init__(self, db, request_id):
        self.db, self.request_id = db, request_id

    def list(self, actor, collection, offset, limit, **filters):
        return repo(self.db, collection).listing({**filters, "user_id": actor["_id"]}, offset, limit)

    def resume(self, actor, data, key=None, supplied=None):
        with transaction(self.db) as tx:
            actor_check(tx, actor)
            values = data.model_dump()
            require(
                all(isinstance(s, str) and 1 <= len(s.strip()) <= 120 for s in values["skills"]),
                422,
                "invalid_skill",
                "Skill label length",
            )
            values["skills"] = list(dict.fromkeys(s.strip() for s in values["skills"]))
            repository = repo(tx, "resume_documents")
            if key:
                old = owned(tx, "resume_documents", actor, key)
                revision(old, supplied)
                doc = repository.update(old, values)
            else:
                count = repository.query(
                    "FOR d IN resume_documents FILTER d.user_id==@user COLLECT WITH COUNT "
                    "INTO n RETURN n",
                    user=actor["_id"],
                )[0]
                require(count < 5, 409, "resume_limit", "At most five resumes")
                doc = repository.insert({"user_id": actor["_id"], **values})
            audit(tx, actor["_id"], "resume.save", doc["_id"], self.request_id)
            return doc

    def remove(self, actor, collection, key, supplied):
        with transaction(self.db) as tx:
            actor_check(tx, actor)
            doc = owned(tx, collection, actor, key)
            revision(doc, supplied)
            if collection == "resume_documents":
                for saved in repo(tx, "saved_opportunities").query(
                    "FOR d IN saved_opportunities FILTER d.user_id==@user AND "
                    "d.resume_id==@ref RETURN d",
                    user=actor["_id"],
                    ref=doc["_id"],
                ):
                    repo(tx, "saved_opportunities").update(saved, {"resume_id": None})
            tx.collection(collection).delete(doc, check_rev=True)
            audit(tx, actor["_id"], "workspace.remove", doc["_id"], self.request_id)

    def save_job(self, actor, source, scope):
        with transaction(self.db) as tx:
            actor_check(tx, actor)
            repository = repo(tx, "saved_opportunities")
            filters = {
                "user_id": actor["_id"],
                "source_job_id": source["_key"],
                "source_version": scope["version"],
            }
            existing = repository.listing(filters, 0, 1)
            if existing:
                return existing[0]
            count = repository.query(
                "FOR d IN saved_opportunities FILTER d.user_id==@user COLLECT WITH COUNT INTO "
                "n RETURN n",
                user=actor["_id"],
            )[0]
            require(count < 500, 409, "saved_limit", "At most 500 saved opportunities")
            doc = repository.insert(
                {
                    **filters,
                    "source_run": scope["run"],
                    "title": str(source.get("job_title") or "")[:1000],
                    "company": str(source.get("company_name") or "")[:1000],
                    "location": str(
                        source.get("normalized_v2", {}).get("locations", {}).get("display") or ""
                    )[:4000],
                    "year": source["year"],
                    "stage": "saved",
                    "note": "",
                    "resume_id": None,
                }
            )
            audit(tx, actor["_id"], "opportunity.save", doc["_id"], self.request_id)
            return doc

    def update_saved(self, actor, key, data, supplied):
        with transaction(self.db) as tx:
            actor_check(tx, actor)
            doc = owned(tx, "saved_opportunities", actor, key)
            revision(doc, supplied)
            resume = (
                owned(tx, "resume_documents", actor, data.resume_id) if data.resume_id else None
            )
            changes = {**data.model_dump(), "resume_id": resume["_id"] if resume else None}
            result = repo(tx, "saved_opportunities").update(doc, changes)
            audit(tx, actor["_id"], "opportunity.prepare", doc["_id"], self.request_id)
            return result
