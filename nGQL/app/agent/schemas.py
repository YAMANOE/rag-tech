from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class SuggestionItem(BaseModel):
    id: str
    kind: Literal["follow_up", "summary", "full_text", "conflict_check"]
    label: str
    prompt: str
    doc_slug: str | None = None
    title_ar: str | None = None


class InputAssessment(BaseModel):
    intent: Literal["greeting", "legal_query", "follow_up", "off_topic"]
    domain_score: float = Field(ge=0.0, le=1.0)
    should_retrieve: bool
    direct_response: str | None = None
    explanation: str = ""


class RetrievalAssessment(BaseModel):
    items: list[dict[str, Any]] = Field(default_factory=list)
    doc_slugs: list[str] = Field(default_factory=list)
    coverage_score: float = Field(default=0.0, ge=0.0, le=1.0)
    evidence_score: float = Field(default=0.0, ge=0.0, le=1.0)


class GuardrailReport(BaseModel):
    input: InputAssessment
    output_status: Literal["grounded", "insufficient_context", "direct_response", "fallback"]
    notes: list[str] = Field(default_factory=list)


class AgentResult(BaseModel):
    reply: str
    sources: list[str] = Field(default_factory=list)
    suggestions: list[SuggestionItem] = Field(default_factory=list)
    retrieved_context: list[dict[str, Any]] = Field(default_factory=list)
    guardrails: GuardrailReport
    memory_update: dict[str, Any] = Field(default_factory=dict)
    latency_ms: int = 0
