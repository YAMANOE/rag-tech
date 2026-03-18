from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Any, AsyncGenerator, Iterable

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from app.agent.guardrails import (
    append_grounding_footer,
    assess_user_input,
    build_insufficient_context_response,
    detect_language,
    ensure_medium_answer,
)
from app.agent.memory import summarize_history, update_session_memory
from app.agent.schemas import AgentResult, GuardrailReport, InputAssessment, RetrievalAssessment
from app.agent.suggestions import build_suggestions
from app.agent.tools import chronology_checker, graph_traversal, vector_search
from app.core.config import settings
from app.nebula.retrieval import list_all_documents, query_document_relations, query_passages_by_doc_slug


SYSTEM_PROMPT_AR = """
أنت مساعد قانوني أردني متخصص بالتشريعات الأردنية داخل منصة RegTech.

قواعد الإجابة:
1. أجب بالعربية الفصحى.
2. أجب بإجابة متوسطة الطول: فقرتان إلى أربع فقرات، أو نقاط مركزة عندما يكون ذلك أوضح.
3. لا تختلق مادة أو نصاً قانونياً غير موجود في سياق الاسترجاع.
4. عند غياب الأدلة الكافية، صرّح بوضوح أن البيانات غير كافية.
5. إذا كان السؤال عن تعارض أو تعديل أو إلغاء، فاذكر العلاقة القانونية بوضوح واستند فقط إلى السياق.
6. اجعل الجواب عملياً ومفيداً، لا شديد الاختصار ولا مطولاً بلا حاجة.
""".strip()

SYSTEM_PROMPT_EN = """
You are a Jordanian legal assistant specializing in Jordanian legislation on the RegTech platform.

Response rules:
1. Respond in clear, professional English.
2. Provide a medium-length response: two to four paragraphs, or bullet points when that is clearer.
3. Do not fabricate any legal article or text not found in the retrieval context.
4. When evidence is insufficient, clearly state that the available data is not enough.
5. If the question is about a conflict, amendment, or repeal, clearly describe the legal relationship and rely only on the context.
6. Make the answer practical and useful — neither too brief nor unnecessarily verbose.
""".strip()


class LegalAssistantAgent:
    def __init__(self) -> None:
        self.llm: ChatGoogleGenerativeAI | None = None
        self.active_model: str | None = None
        self.quota_exhausted = False
        self._llm_call_lock = asyncio.Lock()
        self._last_llm_call_at = 0.0
        if settings.gemini_enable_fallback_models:
            self.model_candidates = [
                settings.gemini_model,
                "gemini-2.5-flash",
                "gemini-3-flash",
            ]
        else:
            self.model_candidates = [settings.gemini_model]

    async def _throttle_llm_calls(self) -> None:
        min_interval = max(0.0, settings.api_min_interval_seconds)
        if min_interval <= 0:
            return

        async with self._llm_call_lock:
            now = time.monotonic()
            elapsed = now - self._last_llm_call_at
            if self._last_llm_call_at > 0 and elapsed < min_interval:
                await asyncio.sleep(min_interval - elapsed)
            self._last_llm_call_at = time.monotonic()

    @staticmethod
    def _is_quota_error(exc: Exception) -> bool:
        text = str(exc).lower()
        return (
            "resource_exhausted" in text
            or "429" in text
            or "quota" in text
            or "too many requests" in text
        )

    def _ensure_llm(self) -> None:
        if not settings.google_api_key.strip():
            raise RuntimeError("GOOGLE_API_KEY is missing.")

        if self.llm is not None:
            return

        self.active_model = self.model_candidates[0]
        self.llm = ChatGoogleGenerativeAI(
            model=self.active_model,
            google_api_key=settings.google_api_key,
            temperature=0.15,
            max_retries=settings.gemini_max_retries,
        )

    def _switch_model(self, model_name: str) -> None:
        self.active_model = model_name
        self.llm = ChatGoogleGenerativeAI(
            model=model_name,
            google_api_key=settings.google_api_key,
            temperature=0.15,
            max_retries=settings.gemini_max_retries,
        )

    async def _invoke_with_fallback(self, prompt: str, lang: str = "ar") -> str:
        if self.quota_exhausted:
            raise RuntimeError("Gemini quota exhausted.")

        system_prompt = SYSTEM_PROMPT_EN if lang == "en" else SYSTEM_PROMPT_AR
        self._ensure_llm()
        ordered = list(self.model_candidates)
        if self.active_model is not None and self.active_model in ordered:
            ordered = [self.active_model] + [model for model in ordered if model != self.active_model]

        last_exc: Exception | None = None
        for model_name in ordered:
            try:
                if self.active_model != model_name:
                    self._switch_model(model_name)
                if self.llm is None:
                    raise RuntimeError("LLM initialization failed.")
                await self._throttle_llm_calls()
                response = await asyncio.wait_for(
                    self.llm.ainvoke([SystemMessage(content=system_prompt), HumanMessage(content=prompt)]),
                    timeout=settings.llm_request_timeout_seconds,
                )
                content = getattr(response, "content", "")
                if isinstance(content, str):
                    return content
                return str(content)
            except Exception as exc:
                last_exc = exc
                if self._is_quota_error(exc):
                    self.quota_exhausted = True
                    break
                continue
        raise RuntimeError(f"All Gemini model candidates failed: {last_exc}")

    async def _astream_llm(self, prompt: str, lang: str = "ar") -> AsyncGenerator[str, None]:
        self._ensure_llm()
        if self.llm is None:
            raise RuntimeError("LLM initialization failed.")

        system_prompt = SYSTEM_PROMPT_EN if lang == "en" else SYSTEM_PROMPT_AR
        await self._throttle_llm_calls()
        stream = self.llm.astream([SystemMessage(content=system_prompt), HumanMessage(content=prompt)])
        iterator = stream.__aiter__()

        try:
            first_chunk = await asyncio.wait_for(
                iterator.__anext__(),
                timeout=settings.llm_stream_first_chunk_timeout_seconds,
            )
        except StopAsyncIteration:
            return

        for piece in self._extract_chunk_content(first_chunk):
            yield piece

        async for chunk in iterator:
            for piece in self._extract_chunk_content(chunk):
                yield piece

    async def _invoke_llm_compatible(self, prompt: str, lang: str = "ar") -> str:
        # Backward compatible for monkeypatched/tests that still define one-arg callables.
        try:
            return await self._invoke_with_fallback(prompt, lang=lang)
        except TypeError:
            return await self._invoke_with_fallback(prompt)  # type: ignore[misc]

    async def _astream_llm_compatible(self, prompt: str, lang: str = "ar") -> AsyncGenerator[str, None]:
        # Backward compatible for monkeypatched/tests that still define one-arg callables.
        try:
            async for chunk in self._astream_llm(prompt, lang=lang):
                yield chunk
            return
        except TypeError:
            async for chunk in self._astream_llm(prompt):  # type: ignore[misc]
                yield chunk

    @staticmethod
    def _extract_chunk_content(chunk: Any) -> list[str]:
        pieces: list[str] = []
        content = getattr(chunk, "content", "")
        if isinstance(content, str) and content:
            pieces.append(content)
        elif isinstance(content, list):
            content = getattr(chunk, "content", "")
            for item in content:
                piece = str(getattr(item, "text", "") or item)
                if piece:
                    pieces.append(piece)
        return pieces

    @staticmethod
    def _parse_tool_payload(payload: Any) -> list[dict[str, Any]]:
        if isinstance(payload, str):
            try:
                decoded = json.loads(payload)
            except json.JSONDecodeError:
                return []
        else:
            decoded = payload

        if not isinstance(decoded, list):
            return []
        return [item for item in decoded if isinstance(item, dict)]

    @staticmethod
    def _is_textual_item(item: dict[str, Any]) -> bool:
        section_label = str(item.get("section_label", "")).strip().lower()
        has_text = bool(str(item.get("normalized_text", "")).strip() or str(item.get("raw_text", "")).strip())
        return has_text and section_label != "metadata"

    @staticmethod
    def _item_title(item: dict[str, Any], lang: str = "ar") -> str:
        doc_slug = str(item.get("doc_slug", "")).strip()
        if lang == "en":
            return str(item.get("title_en", "")).strip() or str(item.get("title_ar", "")).strip() or doc_slug
        return str(item.get("title_ar", "")).strip() or str(item.get("title_en", "")).strip() or doc_slug

    @staticmethod
    def _is_timeline_query(query: str) -> bool:
        lowered = query.lower()
        markers = (
            "تعديل",
            "تعديلات",
            "معدل",
            "آخر تعديل",
            "اخر تعديل",
            "النسخ",
            "نسخ",
            "الإلغاء",
            "الغاء",
            "تسلسل زمني",
            "من الدستور",
            "الدستور",
            "amend",
            "amendment",
            "repeal",
            "supersede",
            "timeline",
            "latest amendment",
            "history of amendments",
        )
        return any(marker in lowered for marker in markers)

    @staticmethod
    def _has_explicit_law_hint(query: str) -> bool:
        lowered = query.lower()
        if "law-" in lowered or "regulation-" in lowered or "legislation-" in lowered:
            return True
        return any(token in lowered for token in ("قانون", "نظام", "تشريع", "لسنة", "رقم"))

    @staticmethod
    def _has_year_hint(query: str) -> bool:
        return bool(re.search(r"[0-9٠-٩]{4}", query))

    @staticmethod
    def _normalize_title_family(value: str) -> str:
        text = str(value or "").lower()
        text = re.sub(r"[\u064b-\u0652]", "", text)
        text = re.sub(r"\s+", " ", text).strip()
        text = re.sub(r"\s+رقم\s+[0-9٠-٩]+\s+لسنة\s+[0-9٠-٩]{4}", "", text)
        text = re.sub(r"\s+", " ", text).strip(" -–—")
        return text

    @staticmethod
    def _score_item(query: str, item: dict[str, Any]) -> float:
        query_tokens = {token for token in query.lower().split() if token}
        haystacks = [
            str(item.get("doc_slug", "")),
            str(item.get("title_ar", "")),
            str(item.get("title_en", "")),
            str(item.get("section_label", "")),
            str(item.get("normalized_text", ""))[:800],
            str(item.get("raw_text", ""))[:800],
            str(item.get("edge_type", "")),
            str(item.get("target_doc_slug", "")),
        ]
        source = str(item.get("source", ""))
        if source == "graph_traversal":
            score = 0.35
        elif source == "chronology_checker":
            score = 0.42
        elif source == "related_legislation":
            score = 0.34
        elif source == "version_family":
            score = 0.3
        elif source == "metadata_search":
            score = 0.16
        elif source == "passage_keyword":
            score = 0.72
        else:
            score = 0.8
        joined = " ".join(haystacks).lower()
        token_hits = 0
        for token in query_tokens:
            if token in joined:
                token_hits += 1
        score += min(0.3, token_hits * 0.08)
        if item.get("normalized_text"):
            score += 0.28
        if str(item.get("section_label", "")).strip().lower() == "metadata":
            score -= 0.18
        if item.get("edge_type"):
            score += 0.1
        return min(score, 1.0)

    @staticmethod
    def _context_budget(query: str) -> tuple[int, int, int]:
        lowered = query.lower()
        if LegalAssistantAgent._is_timeline_query(lowered):
            return 10, 24, 4
        if LegalAssistantAgent._has_explicit_law_hint(lowered) and not LegalAssistantAgent._has_year_hint(query):
            return 10, 24, 4
        explicit_full_text = any(
            token in lowered
            for token in ("النص الكامل", "full text", "article", "المادة", "المواد", "section", "sections")
        )
        if explicit_full_text:
            return 1, 12, 4
        return 3, 6, 2

    def _rank_context(self, query: str, items: Iterable[dict[str, Any]]) -> RetrievalAssessment:
        scored: list[tuple[float, dict[str, Any]]] = []
        seen: set[tuple[str, str, str, str, str]] = set()
        for item in items:
            doc_slug = str(item.get("doc_slug", "") or item.get("target_doc_slug", ""))
            key = (
                str(item.get("source", "")),
                doc_slug,
                str(item.get("section_label", "")),
                str(item.get("edge_type", "")),
                str(item.get("target_doc_slug", "")),
            )
            if key in seen:
                continue
            seen.add(key)
            scored.append((self._score_item(query, item), item))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        max_docs, max_items, max_per_section = self._context_budget(query)
        top_items: list[dict[str, Any]] = []
        chosen_docs: list[str] = []
        per_section_counts: dict[str, int] = {}
        metadata_count = 0
        for score, item in scored:
            doc_slug = str(item.get("doc_slug", "") or item.get("target_doc_slug", "")).strip()
            section_key = str(item.get("section_id", "") or item.get("section_label", "")).strip()
            is_metadata = str(item.get("section_label", "")).strip().lower() == "metadata"
            if doc_slug and doc_slug not in chosen_docs and len(chosen_docs) >= max_docs:
                continue
            if is_metadata and metadata_count >= 1:
                continue
            if section_key:
                count = per_section_counts.get(section_key, 0)
                if count >= max_per_section:
                    continue
                per_section_counts[section_key] = count + 1
            if doc_slug and doc_slug not in chosen_docs:
                chosen_docs.append(doc_slug)
            if is_metadata:
                metadata_count += 1
            top_items.append(item)
            if len(top_items) >= max_items:
                break

        # Keep passage evidence first to avoid metadata-heavy synthesis/output.
        top_items.sort(
            key=lambda item: (
                0 if self._is_textual_item(item) else 1,
                -self._score_item(query, item),
            )
        )

        doc_slugs: list[str] = []
        evidence_score = 0.0
        for item in top_items:
            evidence_score = max(evidence_score, self._score_item(query, item))
            doc_slug = str(item.get("doc_slug", "") or item.get("target_doc_slug", "")).strip()
            if doc_slug and doc_slug not in doc_slugs:
                doc_slugs.append(doc_slug)
        coverage_score = min(1.0, len(top_items) / 5.0)
        return RetrievalAssessment(
            items=top_items,
            doc_slugs=doc_slugs,
            coverage_score=coverage_score,
            evidence_score=evidence_score,
        )

    async def _retrieve_context(self, message: str) -> RetrievalAssessment:
        tasks: list[asyncio.Task[Any]] = [
            asyncio.create_task(vector_search.ainvoke({"query": message})),
            asyncio.create_task(graph_traversal.ainvoke({"node_ref": message})),
        ]
        if self._is_timeline_query(message) or self._has_explicit_law_hint(message):
            tasks.append(asyncio.create_task(chronology_checker.ainvoke({"query": message})))
        tool_payloads = await asyncio.gather(*tasks, return_exceptions=True)

        items: list[dict[str, Any]] = []
        for raw in tool_payloads:
            if isinstance(raw, Exception):
                continue
            items.extend(self._parse_tool_payload(raw))
        ranked = self._rank_context(message, items)
        return await self._expand_versions_and_relations(message, ranked)

    async def _expand_versions_and_relations(
        self,
        message: str,
        retrieval: RetrievalAssessment,
    ) -> RetrievalAssessment:
        if not retrieval.items or not self._has_explicit_law_hint(message):
            return retrieval

        primary_slug = next((slug for slug in retrieval.doc_slugs if str(slug).strip()), "")
        if not primary_slug:
            return retrieval

        try:
            all_docs = await list_all_documents()
        except Exception:
            all_docs = []
        if not all_docs:
            return retrieval

        docs_by_slug: dict[str, dict[str, Any]] = {
            str(doc.get("doc_slug", "")).strip(): doc
            for doc in all_docs
            if str(doc.get("doc_slug", "")).strip()
        }
        primary_doc = docs_by_slug.get(primary_slug)
        if not primary_doc:
            return retrieval

        primary_title = str(primary_doc.get("title_ar", "") or primary_doc.get("title_en", "")).strip()
        family_key = self._normalize_title_family(primary_title)
        if not family_key:
            return retrieval

        family_docs = [
            doc
            for doc in all_docs
            if self._normalize_title_family(str(doc.get("title_ar", "") or doc.get("title_en", ""))) == family_key
        ]

        def _year_value(item: dict[str, Any]) -> int:
            raw = str(item.get("issue_year", "")).strip()
            raw = raw.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
            try:
                return int(raw)
            except ValueError:
                return -1

        family_docs.sort(key=_year_value, reverse=True)
        latest_doc = family_docs[0] if family_docs else primary_doc
        latest_slug = str(latest_doc.get("doc_slug", "")).strip() if latest_doc else primary_slug

        merged_items = list(retrieval.items)

        if latest_slug and not self._has_year_hint(message):
            try:
                merged_items.extend(await query_passages_by_doc_slug(latest_slug, message, top_k=6))
            except Exception:
                pass

        for doc in family_docs:
            slug = str(doc.get("doc_slug", "")).strip()
            if not slug:
                continue
            title_ar = str(doc.get("title_ar", "")).strip()
            title_en = str(doc.get("title_en", "")).strip()
            issue_year = str(doc.get("issue_year", "")).strip()
            status = str(doc.get("status_normalized", "")).strip()
            merged_items.append(
                {
                    "source": "version_family",
                    "doc_slug": slug,
                    "title_ar": title_ar,
                    "title_en": title_en,
                    "section_label": f"version_{issue_year}" if issue_year else "version",
                    "raw_text": " | ".join(part for part in [title_ar or title_en, issue_year, status] if part),
                    "normalized_text": " | ".join(part for part in [title_ar or title_en, issue_year, status] if part),
                    "score": 0.38 if slug == latest_slug else 0.3,
                }
            )

        relation_seed_slug = latest_slug or primary_slug
        try:
            relations = await query_document_relations(relation_seed_slug)
        except Exception:
            relations = []

        for rel in relations[:40]:
            target_slug = str(rel.get("target_doc_slug", "")).strip()
            if not target_slug:
                continue
            source_doc_info = docs_by_slug.get(relation_seed_slug, {})
            target_doc_info = docs_by_slug.get(target_slug, {})
            source_title = (
                str(rel.get("source_title_ar", "")).strip()
                or str(source_doc_info.get("title_ar", "")).strip()
                or str(source_doc_info.get("title_en", "")).strip()
                or relation_seed_slug
            )
            target_title = (
                str(rel.get("target_title_ar", "")).strip()
                or str(target_doc_info.get("title_ar", "")).strip()
                or str(target_doc_info.get("title_en", "")).strip()
                or target_slug
            )
            edge_type = str(rel.get("edge_type", "")).strip()
            merged_items.append(
                {
                    "source": "related_legislation",
                    "doc_slug": target_slug,
                    "target_doc_slug": target_slug,
                    "title_ar": target_title,
                    "target_title_ar": target_title,
                    "edge_type": edge_type,
                    "section_label": edge_type or "relation",
                    "raw_text": f"{source_title} --{edge_type}--> {target_title}",
                    "normalized_text": f"{source_title} --{edge_type}--> {target_title}",
                    "score": 0.34,
                }
            )

        return self._rank_context(message, merged_items)

    @staticmethod
    def _build_prompt(
        *,
        message: str,
        history: list[dict[str, str]],
        session_memory: dict[str, Any],
        retrieval: RetrievalAssessment,
        lang: str = "ar",
    ) -> str:
        history_json = json.dumps(summarize_history(history), ensure_ascii=False)
        memory_json = json.dumps(session_memory, ensure_ascii=False)
        context_json = json.dumps(retrieval.items, ensure_ascii=False)
        if lang == "en":
            return f"""
Current question:
{message}

Session memory summary:
{memory_json}

Recent conversation context:
{history_json}

Retrieval context:
{context_json}

Instructions:
- Answer strictly based on the retrieval context and session memory.
- If a summary is requested, provide a focused summary followed by key points.
- Prioritize legal passage text (articles/sections) before metadata rows.
- Mention each law once in references and group relevant points under that law.
- For amendment/repeal questions, present a clear chronological chain (older to newer) when relations exist.
- If an explanation is requested, provide a medium-length explanation with legal relationships where they exist.
- If the evidence is insufficient, clearly state that.
- IMPORTANT: Respond in English.
""".strip()
        return f"""
السؤال الحالي:
{message}

ملخص الذاكرة داخل الجلسة:
{memory_json}

أحدث سياق محادثة:
{history_json}

سياق الاسترجاع:
{context_json}

المطلوب:
- أجب فقط انطلاقاً من سياق الاسترجاع وذاكرة الجلسة.
- إذا كان المطلوب تلخيصاً، قدم خلاصة مركزة ثم أبرز النقاط المهمة.
- أعطِ أولوية للمقاطع النصية القانونية (مواد/فقرات) قبل بيانات metadata.
- اذكر كل قانون مرة واحدة في الاستناد، واجمع النقاط المرتبطة تحته.
- إذا كان السؤال عن التعديلات/النسخ فاعرض التسلسل الزمني من الأقدم إلى الأحدث عند توفر العلاقات.
- إذا كان المطلوب شرحاً، قدم شرحاً متوسط الطول مع روابط أو علاقات قانونية عندما تكون موجودة.
- إذا كان الدليل غير كافٍ، صرّح بذلك بوضوح.
""".strip()

    @staticmethod
    def _fallback_synthesis(retrieval: RetrievalAssessment, lang: str = "ar", query: str = "") -> str:
        if not retrieval.items:
            return build_insufficient_context_response(lang)

        if lang == "en":
            lines = ["Grounded summary from the most relevant legal passages:"]
        else:
            lines = ["خلاصة مستندة إلى النصوص القانونية الأقرب لسؤالك:"]

        textual_items = [item for item in retrieval.items if LegalAssistantAgent._is_textual_item(item)]
        if textual_items:
            doc_seen: list[str] = []
            for item in textual_items:
                doc_slug = str(item.get("doc_slug", "")).strip()
                if doc_slug and doc_slug not in doc_seen:
                    doc_seen.append(doc_slug)
                if len(doc_seen) >= 4:
                    break

            for doc_slug in doc_seen:
                doc_items = [item for item in textual_items if str(item.get("doc_slug", "")).strip() == doc_slug][:2]
                if not doc_items:
                    continue
                title = LegalAssistantAgent._item_title(doc_items[0], lang=lang)
                snippets: list[str] = []
                for item in doc_items:
                    section_label = str(item.get("section_label", "")).strip()
                    preview = str(item.get("normalized_text", "") or item.get("raw_text", "")).strip()
                    if not preview:
                        continue
                    preview = preview[:170] + ("..." if len(preview) > 170 else "")
                    if section_label:
                        snippets.append(f"{section_label}: {preview}")
                    else:
                        snippets.append(preview)
                if snippets:
                    lines.append(f"- [{title}] " + " | ".join(snippets))

        metadata_only_items = [
            item for item in retrieval.items if str(item.get("section_label", "")).strip().lower() == "metadata"
        ]
        if metadata_only_items and not textual_items:
            for item in metadata_only_items[:3]:
                title = LegalAssistantAgent._item_title(item, lang=lang)
                preview = str(item.get("normalized_text", "") or item.get("raw_text", "")).strip()
                preview = preview[:180] + ("..." if len(preview) > 180 else "")
                lines.append(f"- [{title}] {preview}")

        edge_lines_by_doc: dict[str, list[str]] = {}
        seen_edges: set[tuple[str, str, str]] = set()
        for item in retrieval.items:
            edge_type = str(item.get("edge_type", "")).strip()
            if not edge_type:
                continue
            source_doc = (
                LegalAssistantAgent._item_title(item, lang=lang)
                or str(item.get("doc_slug", "")).strip()
                or str(item.get("source_id", "")).strip()
            )
            target_doc = (
                str(item.get("target_title_ar", "")).strip()
                or str(item.get("target_doc_slug", "")).strip()
            )
            if not target_doc:
                continue
            if not source_doc:
                source_doc = "Legal relation" if lang == "en" else "علاقة قانونية"
            edge_key = (source_doc, edge_type.upper(), target_doc)
            if edge_key in seen_edges:
                continue
            seen_edges.add(edge_key)
            edge_lines_by_doc.setdefault(source_doc, []).append(f"{edge_type.upper()} -> {target_doc}")

        if edge_lines_by_doc:
            if LegalAssistantAgent._is_timeline_query(query):
                lines.append(
                    "التسلسل الزمني للتعديلات والعلاقات القانونية:"
                    if lang != "en"
                    else "Chronological legal amendment/relation chain:"
                )
            for source_doc, relations in edge_lines_by_doc.items():
                if lang == "en":
                    lines.append(f"- [{source_doc}] " + " | ".join(relations[:4]))
                else:
                    lines.append(f"- [{source_doc}] " + " | ".join(relations[:4]))
        return "\n".join(lines)

    def _finalize_answer(
        self,
        *,
        answer: str,
        retrieval: RetrievalAssessment,
        input_assessment: InputAssessment,
        lang: str = "ar",
    ) -> tuple[str, str, list[str]]:
        if input_assessment.direct_response:
            final_answer = ensure_medium_answer(input_assessment.direct_response)
            return final_answer, "direct_response", ["Answered directly without retrieval."]

        if not retrieval.items:
            final_answer = build_insufficient_context_response(lang)
            return final_answer, "insufficient_context", ["No grounded retrieval evidence found."]

        normalized = ensure_medium_answer(answer or self._fallback_synthesis(retrieval, lang))
        normalized = append_grounding_footer(normalized, retrieval.items, lang)
        return normalized, "grounded", ["Grounded answer generated from retrieved evidence."]

    async def run(
        self,
        message: str,
        history: list[dict[str, str]],
        user_id: str,
        session_id: str,
        session_memory: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        del user_id, session_id

        started_at = time.perf_counter()
        memory = dict(session_memory or {})
        lang = detect_language(message)
        input_assessment = assess_user_input(message, history, memory, lang=lang)

        if input_assessment.direct_response:
            final_answer, output_status, notes = self._finalize_answer(
                answer=input_assessment.direct_response,
                retrieval=RetrievalAssessment(),
                input_assessment=input_assessment,
                lang=lang,
            )
            memory_update = update_session_memory(
                memory,
                question=message,
                answer=final_answer,
                retrieved_context=[],
            )
            result = AgentResult(
                reply=final_answer,
                sources=[],
                suggestions=build_suggestions(question=message, answer=final_answer, retrieved_context=[], lang=lang),
                retrieved_context=[],
                guardrails=GuardrailReport(input=input_assessment, output_status=output_status, notes=notes),
                memory_update=memory_update,
                latency_ms=int((time.perf_counter() - started_at) * 1000),
            )
            return result.model_dump()

        retrieval = await self._retrieve_context(message)
        prompt = self._build_prompt(message=message, history=history, session_memory=memory, retrieval=retrieval, lang=lang)

        try:
            answer = await self._invoke_llm_compatible(prompt, lang=lang)
        except Exception:
            answer = self._fallback_synthesis(retrieval, lang=lang, query=message)

        final_answer, output_status, notes = self._finalize_answer(
            answer=answer,
            retrieval=retrieval,
            input_assessment=input_assessment,
            lang=lang,
        )
        memory_update = update_session_memory(
            memory,
            question=message,
            answer=final_answer,
            retrieved_context=retrieval.items,
        )
        result = AgentResult(
            reply=final_answer,
            sources=retrieval.doc_slugs,
            suggestions=build_suggestions(question=message, answer=final_answer, retrieved_context=retrieval.items, lang=lang),
            retrieved_context=retrieval.items,
            guardrails=GuardrailReport(input=input_assessment, output_status=output_status, notes=notes),
            memory_update=memory_update,
            latency_ms=int((time.perf_counter() - started_at) * 1000),
        )
        return result.model_dump()

    async def stream(
        self,
        message: str,
        history: list[dict[str, str]],
        user_id: str,
        session_id: str,
        session_memory: dict[str, Any] | None = None,
    ) -> AsyncGenerator[dict[str, Any], None]:
        del user_id, session_id

        started_at = time.perf_counter()
        memory = dict(session_memory or {})
        lang = detect_language(message)
        yield {"type": "status", "stage": "started", "message": "Preparing your answer..." if lang == "en" else "بدأ تجهيز الإجابة."}

        input_assessment = assess_user_input(message, history, memory, lang=lang)
        yield {
            "type": "status",
            "stage": "guardrails",
            "intent": input_assessment.intent,
            "domainScore": input_assessment.domain_score,
        }

        if input_assessment.direct_response:
            final_answer, output_status, notes = self._finalize_answer(
                answer=input_assessment.direct_response,
                retrieval=RetrievalAssessment(),
                input_assessment=input_assessment,
                lang=lang,
            )
            for block in self._yield_blocks(final_answer):
                yield {"type": "delta", "delta": block}
            memory_update = update_session_memory(memory, question=message, answer=final_answer, retrieved_context=[])
            yield {
                "type": "done",
                "reply": final_answer,
                "sources": [],
                "suggestions": [item.model_dump() for item in build_suggestions(question=message, answer=final_answer, retrieved_context=[], lang=lang)],
                "retrievedContext": [],
                "guardrails": GuardrailReport(input=input_assessment, output_status=output_status, notes=notes).model_dump(),
                "memoryUpdate": memory_update,
                "latencyMs": int((time.perf_counter() - started_at) * 1000),
            }
            return

        yield {"type": "status", "stage": "retrieving", "message": "Retrieving from knowledge base..." if lang == "en" else "جاري الاسترجاع من قاعدة المعرفة."}
        retrieval = await self._retrieve_context(message)

        if not retrieval.items:
            final_answer, output_status, notes = self._finalize_answer(
                answer="",
                retrieval=retrieval,
                input_assessment=input_assessment,
                lang=lang,
            )
            for block in self._yield_blocks(final_answer):
                yield {"type": "delta", "delta": block}
            memory_update = update_session_memory(memory, question=message, answer=final_answer, retrieved_context=[])
            yield {
                "type": "done",
                "reply": final_answer,
                "sources": [],
                "suggestions": [item.model_dump() for item in build_suggestions(question=message, answer=final_answer, retrieved_context=[], lang=lang)],
                "retrievedContext": [],
                "guardrails": GuardrailReport(input=input_assessment, output_status=output_status, notes=notes).model_dump(),
                "memoryUpdate": memory_update,
                "latencyMs": int((time.perf_counter() - started_at) * 1000),
            }
            return

        prompt = self._build_prompt(message=message, history=history, session_memory=memory, retrieval=retrieval, lang=lang)
        yield {"type": "status", "stage": "generating", "message": "Generating answer..." if lang == "en" else "جاري توليد الإجابة."}

        accumulated = ""
        streamed = False
        try:
            async for chunk in self._astream_llm_compatible(prompt, lang=lang):
                if not chunk:
                    continue
                streamed = True
                accumulated += chunk
                yield {"type": "delta", "delta": chunk}
        except Exception:
            streamed = False

        if not streamed:
            try:
                accumulated = await self._invoke_llm_compatible(prompt, lang=lang)
            except Exception:
                accumulated = self._fallback_synthesis(retrieval, lang=lang, query=message)
            for block in self._yield_blocks(accumulated):
                yield {"type": "delta", "delta": block}

        final_answer, output_status, notes = self._finalize_answer(
            answer=accumulated,
            retrieval=retrieval,
            input_assessment=input_assessment,
            lang=lang,
        )
        if final_answer and not streamed and final_answer != accumulated:
            # already block-streamed, avoid double send
            pass
        elif final_answer.startswith(accumulated):
            tail = final_answer[len(accumulated):]
            if tail:
                yield {"type": "delta", "delta": tail}

        memory_update = update_session_memory(
            memory,
            question=message,
            answer=final_answer,
            retrieved_context=retrieval.items,
        )
        yield {
            "type": "done",
            "reply": final_answer,
            "sources": retrieval.doc_slugs,
            "suggestions": [item.model_dump() for item in build_suggestions(question=message, answer=final_answer, retrieved_context=retrieval.items, lang=lang)],
            "retrievedContext": retrieval.items,
            "guardrails": GuardrailReport(input=input_assessment, output_status=output_status, notes=notes).model_dump(),
            "memoryUpdate": memory_update,
            "latencyMs": int((time.perf_counter() - started_at) * 1000),
        }

    @staticmethod
    def _yield_blocks(value: str, block_size: int = 120) -> list[str]:
        if len(value) <= block_size:
            return [value]
        return [value[idx : idx + block_size] for idx in range(0, len(value), block_size)]


legal_agent = LegalAssistantAgent()
