from datetime import datetime
from typing import Literal
from pydantic import AnyUrl, BaseModel, Field


class CuratedResource(BaseModel):
    title: str
    url: AnyUrl
    domain: str
    source_type: Literal[
        "encyclopedia",
        "primary_text",
        "translation",
        "commentary",
        "peer_reviewed",
        "archive",
        "museum",
        "library_catalog",
        "dataset",
        "reference"
    ]
    trust_score: int = Field(ge=0, le=100)
    access: Literal["open", "paywalled", "registration", "unknown"]
    license: Literal["PD", "CC-BY", "CC-BY-SA", "other", "unknown"]
    ingestible: Literal["yes", "no"]
    format: Literal["html", "pdf", "txt", "epub", "audio", "unknown"]
    why_included: str
    found_by: Literal["seed", "gpt", "claude", "perplexity", "gemini", "auditor"]
    dedupe_fingerprint: str
    status: Literal["ok", "blocked", "broken", "needs_review"]
    final_approved: Literal["pending", "approved", "rejected"] = "pending"
    first_seen_at: datetime
    last_checked_at: datetime


class Subject(BaseModel):
    slug: str
    name: str
    url: AnyUrl
