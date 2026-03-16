from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel


Severity = Literal["minor", "major", "critical"]
ConflictStatus = Literal["open", "reviewed", "resolved", "ignored"]


class ConflictDocumentRef(BaseModel):
    docId: str
    docSlug: str
    titleAr: str | None = None


class ConflictRecordOut(BaseModel):
    id: str
    type: str
    severity: Severity
    score: int
    status: ConflictStatus
    source: ConflictDocumentRef
    target: ConflictDocumentRef | None = None
    summary: str
    evidence: list[dict[str, Any]]
    detectedAt: str


class ConflictGraphNode(BaseModel):
    id: str
    label: str
    type: Literal["regulation", "conflict"]
    val: int | None = None
    color: str | None = None


class ConflictGraphLink(BaseModel):
    source: str
    target: str
    severity: Severity
    label: str | None = None


class ConflictGraphOut(BaseModel):
    nodes: list[ConflictGraphNode]
    links: list[ConflictGraphLink]
