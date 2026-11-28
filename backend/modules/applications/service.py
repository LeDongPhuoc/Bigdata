from backend.core.errors import ApiError, missing, require
from backend.core.policy import actor_check, company_manager, revision
from backend.core.schemas import key, public
from backend.core.transactions import transaction
from backend.core.workflow import audit
from backend.modules.applications.repository import ApplicationRepository
from backend.modules.jobs.repository import JobRepository
from backend.modules.workspace.schemas import ResumeInput
from backend.modules.workspace.service import owned
from backend.modules.workspace.service import repo as workspace_repo


def view(doc):
    return {
        **public(doc),
        "candidate_id": key(doc["candidate_id"]),
        "job_id": key(doc["job_id"]),
        "has_resume": bool((doc.get("resume_ref") or "").startswith("resume_documents/")),
    }


class ApplicationService:
    def __init__(self, db, config, request_id):
        self.db, self.config, self.request_id = db, config, request_id

    @staticmethod
    def recruiter(db, actor, doc):
        try:
            require(doc["consent"])
            company_manager(JobRepository(db).company(doc["job_id"]), actor)
        except ApiError as error:
            raise missing() from error

    def detail(self, actor, application_key):
        doc = ApplicationRepository(self.db).get(application_key)
        if actor["_id"] != doc["candidate_id"]:
            self.recruiter(self.db, actor, doc)
        return doc

    def create(self, actor, job_key, data):
        with transaction(self.db) as tx:
            user = actor_check(tx, actor)
            require("candidate" in user["roles"])
            job_repo = JobRepository(tx)
            job = job_repo.get(job_key)
            require(
                job["status"] == "open" and job_repo.company(job["_id"])["status"] == "active",
                409,
                "job_unavailable",
                "Job is no longer open",
            )
            require(data.consent, 422, "consent_required", "Application requires consent")
            require(
                not (data.resume_id and data.resume_ref),
                422,
                "ambiguous_resume",
                "Choose one resume source",
            )
            require(
                not (data.resume_ref or "").startswith("resume_documents/"),
                422,
                "resume_id_required",
                "Use a private resume ID",
            )
            resume = owned(tx, "resume_documents", user, data.resume_id) if data.resume_id else None
            doc = ApplicationRepository(tx).insert(
                {
                    "consent": data.consent,
                    "resume_ref": resume["_id"] if resume else data.resume_ref,
                    "candidate_id": user["_id"],
                    "job_id": job["_id"],
                    "status": "submitted",
                },
            )
            if resume:
                workspace_repo(tx, "application_resumes").insert(
                    {
                        "application_id": doc["_id"],
                        "source_resume_id": resume["_id"],
                        "source_revision": resume["_rev"],
                        "data": {field: resume[field] for field in ResumeInput.model_fields},
                    }
                )
            audit(
                tx,
                user["_id"],
                "application.create",
                doc["_id"],
                self.request_id,
                status="submitted",
            )
            return doc

    def inbox(self, actor, job_key, offset, limit, candidate_job=None):
        repo = ApplicationRepository(self.db)
        if job_key is None:
            filters = {"candidate_id": actor["_id"]}
            if candidate_job is not None:
                filters["job_id"] = "jobs/" + candidate_job
            return repo.listing(filters, offset, limit)
        company_manager(JobRepository(self.db).company("jobs/" + job_key), actor)
        return repo.listing({"job_id": "jobs/" + job_key, "consent": True}, offset, limit)

    def change(self, actor, application_key, supplied, data=None, *, revoke_only=False):
        transitions = {
            "submitted": {"reviewing", "rejected"},
            "reviewing": {"interview", "rejected"},
            "interview": {"offered", "rejected"},
        }
        with transaction(self.db) as tx:
            user = actor_check(tx, actor)
            repo = ApplicationRepository(tx)
            doc = repo.get(application_key)
            if data is None:
                if doc["candidate_id"] != user["_id"]:
                    raise missing()
                require(
                    revoke_only or doc["status"] not in {"rejected", "withdrawn"},
                    409,
                    "invalid_state",
                    "Application is terminal",
                )
                changes = {"consent": False, "resume_ref": None}
                if not revoke_only:
                    changes["status"] = "withdrawn"
            else:
                self.recruiter(tx, user, doc)
                require(
                    data.status in transitions.get(doc["status"], set()),
                    409,
                    "invalid_state",
                    "Invalid application transition",
                )
                changes = {"status": data.status}
            revision(doc, supplied)
            if data is None:
                for snapshot in workspace_repo(tx, "application_resumes").listing(
                    {"application_id": doc["_id"]}, 0, 1
                ):
                    tx.collection("application_resumes").delete(snapshot, check_rev=True)
            doc = repo.update(doc, changes)
            audit(
                tx,
                user["_id"],
                "application.consent" if revoke_only else "application.status",
                doc["_id"],
                self.request_id,
                status=doc["status"],
            )
            return doc

    def resume_snapshot(self, actor, application_key):
        with transaction(self.db) as tx:
            user = actor_check(tx, actor)
            application = ApplicationService(tx, self.config, self.request_id).detail(
                user, application_key
            )
            snapshots = workspace_repo(tx, "application_resumes").listing(
                {"application_id": application["_id"]}, 0, 1
            )
            if not snapshots:
                raise missing()
            snapshot = snapshots[0]
            return {
                "data": snapshot["data"],
                "source_resume_id": key(snapshot["source_resume_id"]),
                "source_revision": snapshot["source_revision"],
            }
