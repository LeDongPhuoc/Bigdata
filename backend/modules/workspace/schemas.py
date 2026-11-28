from typing import Literal

from pydantic import Field

from backend.core.schemas import Key, Schema


class ResumeSection(Schema):
    organization: str = Field(default="", max_length=160)
    role: str = Field(default="", max_length=160)
    period: str = Field(default="", max_length=80)
    description: str = Field(default="", max_length=3000)


class ResumeInput(Schema):
    name: str = Field(min_length=1, max_length=120)
    full_name: str = Field(default="", max_length=120)
    title: str = Field(default="", max_length=160)
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=40)
    location: str = Field(default="", max_length=160)
    summary: str = Field(default="", max_length=3000)
    skills: list[str] = Field(default_factory=list, max_length=100)
    experience: list[ResumeSection] = Field(default_factory=list, max_length=20)
    education: list[ResumeSection] = Field(default_factory=list, max_length=10)


class SaveJob(Schema):
    job_id: str = Field(pattern=r"^j[0-9]{1,20}$")
    version: str = Field(pattern=r"^[0-9a-f]{64}$")


class SavedChanges(Schema):
    stage: Literal["saved", "preparing", "ready"] = "saved"
    note: str = Field(default="", max_length=2000)
    resume_id: Key | None = None
