"""Request schemas for the local API."""

from pydantic import BaseModel, Field


class Profile(BaseModel):
    name: str = Field(default="", max_length=100)
    intro: str = Field(default="", max_length=2000)
    github: str = Field(default="", max_length=500)
    portfolio: str = Field(default="", max_length=500)
    linkedin: str = Field(default="", max_length=500)
    best_project: str = Field(default="", max_length=500)


class TemplateInput(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    body: str = Field(min_length=1, max_length=16000)
    custom_fields: dict[str, str] = Field(default_factory=dict)


class JobInput(BaseModel):
    url: str = Field(max_length=2000)
    email: str = Field(max_length=254)
    title: str = Field(default="", max_length=150)
    company: str = Field(default="", max_length=100)
    company_url: str = Field(default="", max_length=2000)
    company_context: str = Field(default="", max_length=12000)
    description: str = Field(default="", max_length=24000)


class SheetInput(BaseModel):
    url: str = Field(max_length=2000)


class JobEdit(BaseModel):
    title: str = Field(default="", max_length=150)
    company: str = Field(default="", max_length=100)
    company_url: str = Field(default="", max_length=2000)
    description: str = Field(default="", max_length=24000)


class DraftInput(BaseModel):
    resume_id: int | None = None
    use_ai: bool = False
    template_name: str | None = None
    template_fields: dict[str, str] = Field(default_factory=dict)


class DraftEdit(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=16000)
    resume_id: int


class ConfirmSend(BaseModel):
    confirmed: bool = False


class StatusInput(BaseModel):
    status: str


class ResearchURL(BaseModel):
    url: str = Field(max_length=2000)
