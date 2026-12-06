from typing import Annotated

from fastapi import APIRouter, Query, Request, Response

from backend.core.dependencies import Actor, Limit, Match, Offset, page, tagged
from backend.core.errors import missing
from backend.core.schemas import Key
from backend.modules.exploration.tinix_api import dataset
from backend.modules.workspace.schemas import ResumeInput, SavedChanges, SaveJob
from backend.modules.workspace.service import Workspace, owned, view

router = APIRouter(prefix="/workspace", tags=["candidate workspace"])


def service(request):
    return Workspace(request.app.state.db, request.state.request_id)


@router.get("/resumes")
def resumes(request: Request, actor: Actor, offset: Offset = 0, limit: Limit = 20):
    return page(
        service(request).list(actor, "resume_documents", offset, limit), offset, limit, view
    )


@router.get("/resumes/{resume_id}")
def resume_detail(resume_id: Key, request: Request, response: Response, actor: Actor):
    doc = owned(request.app.state.db, "resume_documents", actor, resume_id)
    tagged(response, doc)
    return view(doc)


@router.post("/resumes", status_code=201)
def create_resume(data: ResumeInput, request: Request, response: Response, actor: Actor):
    doc = service(request).resume(actor, data)
    tagged(response, doc)
    return view(doc)


@router.put("/resumes/{resume_id}")
def update_resume(
    resume_id: Key,
    data: ResumeInput,
    request: Request,
    response: Response,
    actor: Actor,
    if_match: Match = None,
):
    doc = service(request).resume(actor, data, resume_id, if_match)
    tagged(response, doc)
    return view(doc)


@router.delete("/resumes/{resume_id}", status_code=204)
def remove_resume(resume_id: Key, request: Request, actor: Actor, if_match: Match = None):
    service(request).remove(actor, "resume_documents", resume_id, if_match)


@router.get("/saved")
def saved(
    request: Request,
    actor: Actor,
    offset: Offset = 0,
    limit: Limit = 20,
    job_id: Key | None = None,
    version: Annotated[str | None, Query(pattern=r"^[0-9a-f]{64}$")] = None,
):
    filters = {}
    if job_id is not None:
        filters["source_job_id"] = job_id
    if version is not None:
        filters["source_version"] = version
    rows = service(request).list(actor, "saved_opportunities", offset, limit, **filters)
    return page(rows, offset, limit, view)


@router.post("/saved", status_code=201)
def save(data: SaveJob, request: Request, response: Response, actor: Actor):
    source, scope = dataset(request, data.version)
    doc = source.collection("tn_jobs").get(data.job_id)
    if not doc:
        raise missing()
    result = service(request).save_job(actor, doc, scope)
    tagged(response, result)
    return view(result)


@router.patch("/saved/{saved_id}")
def update(
    saved_id: Key,
    data: SavedChanges,
    request: Request,
    response: Response,
    actor: Actor,
    if_match: Match = None,
):
    doc = service(request).update_saved(actor, saved_id, data, if_match)
    tagged(response, doc)
    return view(doc)


@router.delete("/saved/{saved_id}", status_code=204)
def unsave(saved_id: Key, request: Request, actor: Actor, if_match: Match = None):
    service(request).remove(actor, "saved_opportunities", saved_id, if_match)
