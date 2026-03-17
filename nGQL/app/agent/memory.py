from __future__ import annotations

from typing import Any


def summarize_history(history: list[dict[str, str]], limit: int = 6) -> list[dict[str, str]]:
    trimmed = history[-limit:]
    summarized: list[dict[str, str]] = []
    for item in trimmed:
        role = str(item.get("role", "user"))
        content = str(item.get("content", "")).strip()
        if not content:
            continue
        summarized.append({"role": role, "content": content[:500]})
    return summarized


def extract_doc_slugs(retrieved_context: list[dict[str, Any]]) -> list[str]:
    doc_slugs: list[str] = []
    for item in retrieved_context:
        for key in ("doc_slug", "target_doc_slug"):
            value = str(item.get(key, "")).strip()
            if value and value not in doc_slugs:
                doc_slugs.append(value)
    return doc_slugs


def update_session_memory(
    existing_memory: dict[str, Any] | None,
    *,
    question: str,
    answer: str,
    retrieved_context: list[dict[str, Any]],
) -> dict[str, Any]:
    memory = dict(existing_memory or {})

    recent_questions = [str(item) for item in memory.get("recent_questions", []) if str(item).strip()]
    recent_questions.append(question.strip())
    memory["recent_questions"] = recent_questions[-5:]

    recent_answers = [str(item) for item in memory.get("recent_answers", []) if str(item).strip()]
    recent_answers.append(answer.strip()[:400])
    memory["recent_answers"] = recent_answers[-3:]

    recent_doc_slugs = [str(item) for item in memory.get("recent_doc_slugs", []) if str(item).strip()]
    for doc_slug in extract_doc_slugs(retrieved_context):
        if doc_slug not in recent_doc_slugs:
            recent_doc_slugs.append(doc_slug)
    memory["recent_doc_slugs"] = recent_doc_slugs[-8:]

    recent_topics = [str(item) for item in memory.get("recent_topics", []) if str(item).strip()]
    if question.strip():
        recent_topics.append(question.strip()[:140])
    memory["recent_topics"] = recent_topics[-5:]

    memory["last_question"] = question.strip()
    memory["last_answer_summary"] = answer.strip()[:280]
    memory["last_retrieval_count"] = len(retrieved_context)
    return memory
