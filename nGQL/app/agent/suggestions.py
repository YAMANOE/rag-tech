from __future__ import annotations

from typing import Any

from app.agent.schemas import SuggestionItem


def build_suggestions(
    *,
    question: str,
    answer: str,
    retrieved_context: list[dict[str, Any]],
    lang: str = "ar",
) -> list[SuggestionItem]:
    del answer  # suggestions are based mainly on query intent and retrieved evidence

    suggestions: list[SuggestionItem] = []
    seen_prompts: set[str] = set()

    primary_doc_slug: str | None = None
    primary_title_ar: str | None = None
    primary_title_en: str | None = None
    for item in retrieved_context:
        primary_doc_slug = str(item.get("doc_slug", "") or item.get("target_doc_slug", "")).strip() or None
        primary_title_ar = str(item.get("title_ar", "")).strip() or None
        primary_title_en = str(item.get("title_en", "")).strip() or None
        if primary_doc_slug:
            break

    def add(kind: str, label: str, prompt: str, doc_slug: str | None = None, title_ar: str | None = None) -> None:
        if prompt in seen_prompts:
            return
        seen_prompts.add(prompt)
        suggestions.append(
            SuggestionItem(
                id=f"{kind}-{len(suggestions) + 1}",
                kind=kind,  # type: ignore[arg-type]
                label=label,
                prompt=prompt,
                doc_slug=doc_slug,
                title_ar=title_ar,
            )
        )

    if primary_doc_slug:
        if lang == "en":
            title_label = primary_title_en or primary_title_ar or primary_doc_slug
            add(
                "summary",
                "Brief Summary",
                f"Give me a concise summary of the legislation {title_label} with the key practical points.",
                primary_doc_slug,
                primary_title_ar,
            )
            add(
                "full_text",
                "Full Text",
                f"Show me the full text or the most important articles from {title_label}.",
                primary_doc_slug,
                primary_title_ar,
            )
        else:
            title_label = primary_title_ar or primary_doc_slug
            add(
                "summary",
                "تلخيص موجز",
                f"قدّم لي خلاصة مركزة للتشريع {title_label} مع أبرز النقاط العملية.",
                primary_doc_slug,
                primary_title_ar,
            )
            add(
                "full_text",
                "النص الكامل",
                f"اعرض لي النص الكامل أو المواد الأهم من التشريع {title_label}.",
                primary_doc_slug,
                primary_title_ar,
            )

    lowered_question = question.lower()
    if "تعارض" not in question and "conflict" not in lowered_question:
        if lang == "en":
            add(
                "conflict_check",
                "Check Conflicts",
                "Are there any conflicts or overlaps between this legislation and any related regulation?",
                primary_doc_slug,
                primary_title_ar,
            )
        else:
            add(
                "conflict_check",
                "فحص التعارض",
                "هل يوجد تعارض أو تداخل بين هذا التشريع وأي تشريع مرتبط به؟",
                primary_doc_slug,
                primary_title_ar,
            )

    if lang == "en":
        add(
            "follow_up",
            "Article Details",
            "Which articles or paragraphs are most relevant to this question?",
            primary_doc_slug,
            primary_title_ar,
        )
    else:
        add(
            "follow_up",
            "تفصيل المواد",
            "ما المواد أو الفقرات الأكثر ارتباطاً بهذا السؤال؟",
            primary_doc_slug,
            primary_title_ar,
        )

    return suggestions[:4]
