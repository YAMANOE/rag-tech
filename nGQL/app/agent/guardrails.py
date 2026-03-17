from __future__ import annotations

import re
from typing import Any

from app.agent.schemas import InputAssessment


_GREETING_TERMS = {
    "مرحبا",
    "أهلا",
    "اهلا",
    "السلام عليكم",
    "صباح الخير",
    "مساء الخير",
    "hi",
    "hello",
    "hey",
    "good morning",
    "good evening",
}

_LEGAL_TERMS = {
    "قانون",
    "تشريع",
    "التشريع",
    "الأنظمة",
    "النظام",
    "نظام",
    "تعليمات",
    "لائحة",
    "مادة",
    "فقرة",
    "بند",
    "قرار",
    "قرارا",
    "قرارًا",
    "تعارض",
    "تناقض",
    "إلغاء",
    "الغاء",
    "نسخ",
    "تعديل",
    "نافذ",
    "نفاذ",
    "أساس",
    "اساس",
    "قضية",
    "jurdan",
    "jordan",
    "law",
    "laws",
    "legal",
    "regulation",
    "regulations",
    "article",
    "articles",
    "clause",
    "conflict",
    "repeal",
    "amend",
}

_FOLLOW_UP_TERMS = {
    "هذا",
    "هذه",
    "ذلك",
    "تلك",
    "ما معنى",
    "اشرح",
    "فصّل",
    "لخص",
    "لخّص",
    "وضّح",
    "وضح",
    "اعطني النص الكامل",
    "النص الكامل",
    "full text",
    "summarize",
    "summary",
    "explain more",
    "what about",
    "and this",
}

_CLEAR_OFF_TOPIC_TERMS = {
    "طقس",
    "weather",
    "كرة",
    "football",
    "match",
    "recipe",
    "طبخ",
    "travel",
    "trip",
    "movie",
    "film",
    "music",
    "اغنية",
    "أغنية",
    "stock price",
    "crypto",
}


def normalize_text(value: str) -> str:
    text = value.strip().lower()
    text = text.replace("\u0640", "")
    text = re.sub(r"[\u064b-\u065f]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text


def tokenize(value: str) -> list[str]:
    normalized = normalize_text(value)
    return [token for token in re.split(r"[^\w\u0600-\u06FF]+", normalized) if token]


def is_greeting(value: str) -> bool:
    normalized = normalize_text(value)
    if normalized in _GREETING_TERMS:
        return True
    return any(term in normalized for term in _GREETING_TERMS) and len(tokenize(value)) <= 8


def has_legal_signal(value: str) -> bool:
    normalized = normalize_text(value)
    tokens = tokenize(value)
    if any(term in normalized for term in _LEGAL_TERMS):
        return True
    return any(token in _LEGAL_TERMS for token in tokens)


def is_follow_up(value: str) -> bool:
    normalized = normalize_text(value)
    return any(term in normalized for term in _FOLLOW_UP_TERMS)


def has_recent_legal_context(history: list[dict[str, str]], session_memory: dict[str, Any] | None = None) -> bool:
    joined_history = " ".join(str(item.get("content", "")) for item in history[-6:])
    if has_legal_signal(joined_history):
        return True
    memory = session_memory or {}
    if memory.get("recent_doc_slugs"):
        return True
    if memory.get("recent_topics"):
        return True
    return False


def build_greeting_response() -> str:
    return (
        "مرحباً بك. أنا مساعد قانوني متخصص بالتشريعات الأردنية داخل منصة RegTech. "
        "يمكنني مساعدتك في شرح القوانين، تلخيص المواد، تتبع العلاقات بين التشريعات، "
        "وفحص التعارضات أو الأساس القانوني. إذا أردت، ابدأ باسم القانون أو رقمه أو صف سؤالك القانوني مباشرة."
    )


def build_off_topic_response() -> str:
    return (
        "يسعدني مساعدتك، لكن اختصاصي هنا محصور بالتشريعات الأردنية وتحليلها داخل منصة RegTech. "
        "أستطيع دعمك في شرح قانون، تلخيص مادة، مقارنة تشريعين، أو فحص التعارض والعلاقات القانونية. "
        "إذا أردت، أعد صياغة سؤالك بصيغة قانونية أو اذكر اسم التشريع أو رقمه وسأتابع معك."
    )


def assess_user_input(
    message: str,
    history: list[dict[str, str]],
    session_memory: dict[str, Any] | None = None,
) -> InputAssessment:
    normalized = normalize_text(message)
    recent_context = has_recent_legal_context(history, session_memory)
    greeting = is_greeting(message)
    legal_signal = has_legal_signal(message)
    follow_up = is_follow_up(message)
    clear_off_topic = any(term in normalized for term in _CLEAR_OFF_TOPIC_TERMS)

    if greeting and not legal_signal:
        return InputAssessment(
            intent="greeting",
            domain_score=0.2 if not recent_context else 0.5,
            should_retrieve=False,
            direct_response=build_greeting_response(),
            explanation="Greeting detected.",
        )

    if (clear_off_topic or not legal_signal) and not recent_context and not follow_up:
        return InputAssessment(
            intent="off_topic",
            domain_score=0.0 if clear_off_topic else 0.2,
            should_retrieve=False,
            direct_response=build_off_topic_response(),
            explanation="Question appears outside legal/product scope.",
        )

    if follow_up or (recent_context and not legal_signal):
        return InputAssessment(
            intent="follow_up",
            domain_score=0.75,
            should_retrieve=True,
            explanation="Follow-up detected from recent legal context.",
        )

    return InputAssessment(
        intent="legal_query",
        domain_score=0.95 if legal_signal else 0.6,
        should_retrieve=True,
        explanation="In-domain legal query.",
    )


def build_insufficient_context_response() -> str:
    return (
        "لا تتوفر لديّ حالياً أدلة كافية من قاعدة المعرفة للإجابة بثقة على هذا السؤال. "
        "يمكنك تزويدي باسم التشريع أو رقمه أو المادة المطلوبة، وسأحاول الاسترجاع بشكل أدق."
    )


def ensure_medium_answer(answer: str) -> str:
    cleaned = re.sub(r"\n{3,}", "\n\n", answer.strip())
    if len(cleaned) <= 1500:
        return cleaned

    parts = [part.strip() for part in re.split(r"(?<=[.!؟\n])\s+", cleaned) if part.strip()]
    if len(parts) <= 1:
        return cleaned[:1500].strip()

    clipped: list[str] = []
    total = 0
    for part in parts:
        if total >= 1300:
            break
        if total == 0 and len(part) > 1300:
            clipped.append(part[:1300].strip())
            total = len(clipped[0])
            break
        clipped.append(part)
        total += len(part) + 1
    return " ".join(clipped).strip() or cleaned[:1500].strip()


def append_grounding_footer(answer: str, retrieved_context: list[dict[str, Any]]) -> str:
    if not retrieved_context:
        return answer

    normalized_answer = normalize_text(answer)
    if "المراجع" in normalized_answer or "الاستناد" in normalized_answer:
        return answer

    doc_slugs: list[str] = []
    for item in retrieved_context:
        doc_slug = str(item.get("doc_slug", "") or item.get("target_doc_slug", "")).strip()
        if doc_slug and doc_slug not in doc_slugs:
            doc_slugs.append(doc_slug)
        if len(doc_slugs) >= 2:
            break

    if not doc_slugs:
        return answer

    footer = " \n\nالاستناد الرئيس: " + "، ".join(f"[{doc_slug}]" for doc_slug in doc_slugs)
    return answer.rstrip() + footer


def clamp_conflict_count(value: int) -> int:
    return max(0, min(int(value), 10))
