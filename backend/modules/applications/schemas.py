from typing import Literal

from pydantic import Field

from backend.core.schemas import Key, Revisioned, Schema
from backend.modules.workspace.schemas import ResumeInput


class ApplicationCreate(Schema):
    resume_id: Key | None = None
    resume_ref: str | None = Field(
        default=None, max_length=500, pattern=r"^[A-Za-z0-9][A-Za-z0-9_./:-]*$"
    )
    consent: bool


class ApplicationStatus(Schema):
    status: Literal["reviewing", "interview", "offered", "rejected"]


class Application(Revisioned):
    candidate_id: Key
    job_id: Key
    status: str
    resume_ref: str | None
    consent: bool
    has_resume: bool = False


class SubmittedResume(Schema):
    data: ResumeInput
    source_resume_id: Key
    source_revision: str
