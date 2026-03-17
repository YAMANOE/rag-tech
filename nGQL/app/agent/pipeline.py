from __future__ import annotations

import asyncio
import json
import time
from typing import Any, AsyncGenerator, Iterable

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from app.agent.guardrails import (
    append_grounding_footer,
    assess_user_input,
    build_insufficient_context_response,
    ensure_medium_answer,
)
from app.agent.memory import summarize_history, update_session_memory
from app.agent.schemas import AgentResult, GuardrailReport, InputAssessment, RetrievalAssessment
from app.agent.suggestions import build_suggestions
from app.agent.tools import graph_traversal, vector_search
from app.core.config import settings


SYSTEM_PROMPT = """
أنت مساعد قانوني أردني متخصص بالتشريعات الأردنية داخل منصة RegTech.

قواعد الإجابة:
1. أجب بالعربية الفصحى.
2. أجب بإجابة متوسطة الطول: فقرتان إلى أربع فقرات، أو نقاط مركزة عندما يكون ذلك أوضح.
3. لا تختلق مادة أو نصاً قانونياً غير موجود في سياق الاسترجاع.
4. عند غياب الأدلة الكافية، صرّح بوضوح أن البيانات غير كافية.
5. إذا كان السؤال عن تعارض أو تعديل أو إلغاء، فاذكر العلاقة القانونية بوضوح واستند فقط إلى السياق.
6. اجعل الجواب عملياً ومفيداً، لا شديد الاختصار ولا مطولاً بلا حاجة.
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

    async def _invoke_with_fallback(self, prompt: str) -> str:
        if self.quota_exhausted:
            raise RuntimeError("Gemini quota exhausted.")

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
                    self.llm.ainvoke([SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=prompt)]),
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

    async def _astream_llm(self, prompt: str) -> AsyncGenerator[str, None]:
        self._ensure_llm()
        if self.llm is None:
            raise RuntimeError("LLM initialization failed.")

        await self._throttle_llm_calls()
        stream = self.llm.astream([SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=prompt)])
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
        elif source == "metadata_search":
            score = 0.5
        elif source == "passage_keyword":
            score = 0.62
        else:
            score = 0.68
        joined = " ".join(haystacks).lower()
        for token in query_tokens:
            if token in joined:
                score += 0.15
        if item.get("normalized_text"):
            score += 0.2
        if item.get("edge_type"):
            score += 0.1
        return min(score, 1.0)

    @staticmethod
    def _context_budget(query: str) -> tuple[int, int, int]:
        lowered = query.lower()
        explicit_full_text = any(
            token in lowered
            for token in ("النص الكامل", "full text", "article", "المادة", "المواد", "section", "sections")
        )
        if explicit_full_text:
            return 1, 12, 4
        return 3, 6, 2

    def _rank_context(self, query: str, items: Iterable[dict[str, Any]]) -> RetrievalAssessment:
        scored: list[tuple[float, dict[str, Any]]] = []
        seen: set[tuple[str, str, str, str]] = set()
        for item in items:
            doc_slug = str(item.get("doc_slug", "") or item.get("target_doc_slug", ""))
            key = (
                str(item.get("source", "")),
                doc_slug,
                str(item.get("section_label", "")),
                str(item.get("edge_type", "")),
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
        for score, item in scored:
            doc_slug = str(item.get("doc_slug", "") or item.get("target_doc_slug", "")).strip()
            section_key = str(item.get("section_id", "") or item.get("section_label", "")).strip()
            if doc_slug and doc_slug not in chosen_docs and len(chosen_docs) >= max_docs:
                continue
            if section_key:
                count = per_section_counts.get(section_key, 0)
                if count >= max_per_section:
                    continue
                per_section_counts[section_key] = count + 1
            if doc_slug and doc_slug not in chosen_docs:
                chosen_docs.append(doc_slug)
            top_items.append(item)
            if len(top_items) >= max_items:
                break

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
        vector_task = asyncio.create_task(vector_search.ainvoke({"query": message}))
        graph_task = asyncio.create_task(graph_traversal.ainvoke({"node_ref": message}))
        vector_raw, graph_raw = await asyncio.gather(vector_task, graph_task, return_exceptions=True)

        items: list[dict[str, Any]] = []
        for raw in (vector_raw, graph_raw):
            if isinstance(raw, Exception):
                continue
            items.extend(self._parse_tool_payload(raw))
        return self._rank_context(message, items)

    @staticmethod
    def _build_prompt(
        *,
        message: str,
        history: list[dict[str, str]],
        session_memory: dict[str, Any],
        retrieval: RetrievalAssessment,
    ) -> str:
        history_json = json.dumps(summarize_history(history), ensure_ascii=False)
        memory_json = json.dumps(session_memory, ensure_ascii=False)
        context_json = json.dumps(retrieval.items, ensure_ascii=False)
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
- إذا كان المطلوب شرحاً، قدم شرحاً متوسط الطول مع روابط أو علاقات قانونية عندما تكون موجودة.
- إذا كان الدليل غير كافٍ، صرّح بذلك بوضوح.
""".strip()

    @staticmethod
    def _fallback_synthesis(retrieval: RetrievalAssessment) -> str:
        if not retrieval.items:
            return build_insufficient_context_response()

        lines = ["استناداً إلى ما توفر في قاعدة المعرفة، هذه خلاصة أولية:"]
        for item in retrieval.items[:4]:
            if item.get("normalized_text"):
                preview = str(item.get("normalized_text", "")).strip()
                preview = preview[:220] + ("..." if len(preview) > 220 else "")
                section_label = str(item.get("section_label", "")).strip()
                doc_slug = str(item.get("doc_slug", "")).strip()
                lines.append(f"- [{doc_slug}] {section_label}: {preview}")
            elif item.get("edge_type"):
                lines.append(
                    f"- علاقة قانونية: {item.get('edge_type')} -> {item.get('target_doc_slug', '')}"
                )
        return "\n".join(lines)

    def _finalize_answer(
        self,
        *,
        answer: str,
        retrieval: RetrievalAssessment,
        input_assessment: InputAssessment,
    ) -> tuple[str, str, list[str]]:
        if input_assessment.direct_response:
            final_answer = ensure_medium_answer(input_assessment.direct_response)
            return final_answer, "direct_response", ["Answered directly without retrieval."]

        if not retrieval.items:
            final_answer = build_insufficient_context_response()
            return final_answer, "insufficient_context", ["No grounded retrieval evidence found."]

        normalized = ensure_medium_answer(answer or self._fallback_synthesis(retrieval))
        normalized = append_grounding_footer(normalized, retrieval.items)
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
        input_assessment = assess_user_input(message, history, memory)

        if input_assessment.direct_response:
            final_answer, output_status, notes = self._finalize_answer(
                answer=input_assessment.direct_response,
                retrieval=RetrievalAssessment(),
                input_assessment=input_assessment,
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
                suggestions=build_suggestions(question=message, answer=final_answer, retrieved_context=[]),
                retrieved_context=[],
                guardrails=GuardrailReport(input=input_assessment, output_status=output_status, notes=notes),
                memory_update=memory_update,
                latency_ms=int((time.perf_counter() - started_at) * 1000),
            )
            return result.model_dump()

        retrieval = await self._retrieve_context(message)
        prompt = self._build_prompt(message=message, history=history, session_memory=memory, retrieval=retrieval)

        try:
            answer = await self._invoke_with_fallback(prompt)
        except Exception:
            answer = self._fallback_synthesis(retrieval)

        final_answer, output_status, notes = self._finalize_answer(
            answer=answer,
            retrieval=retrieval,
            input_assessment=input_assessment,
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
            suggestions=build_suggestions(question=message, answer=final_answer, retrieved_context=retrieval.items),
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
        yield {"type": "status", "stage": "started", "message": "بدأ تجهيز الإجابة."}

        input_assessment = assess_user_input(message, history, memory)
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
            )
            for block in self._yield_blocks(final_answer):
                yield {"type": "delta", "delta": block}
            memory_update = update_session_memory(memory, question=message, answer=final_answer, retrieved_context=[])
            yield {
                "type": "done",
                "reply": final_answer,
                "sources": [],
                "suggestions": [item.model_dump() for item in build_suggestions(question=message, answer=final_answer, retrieved_context=[])],
                "retrievedContext": [],
                "guardrails": GuardrailReport(input=input_assessment, output_status=output_status, notes=notes).model_dump(),
                "memoryUpdate": memory_update,
                "latencyMs": int((time.perf_counter() - started_at) * 1000),
            }
            return

        yield {"type": "status", "stage": "retrieving", "message": "جاري الاسترجاع من قاعدة المعرفة."}
        retrieval = await self._retrieve_context(message)

        if not retrieval.items:
            final_answer, output_status, notes = self._finalize_answer(
                answer="",
                retrieval=retrieval,
                input_assessment=input_assessment,
            )
            for block in self._yield_blocks(final_answer):
                yield {"type": "delta", "delta": block}
            memory_update = update_session_memory(memory, question=message, answer=final_answer, retrieved_context=[])
            yield {
                "type": "done",
                "reply": final_answer,
                "sources": [],
                "suggestions": [item.model_dump() for item in build_suggestions(question=message, answer=final_answer, retrieved_context=[])],
                "retrievedContext": [],
                "guardrails": GuardrailReport(input=input_assessment, output_status=output_status, notes=notes).model_dump(),
                "memoryUpdate": memory_update,
                "latencyMs": int((time.perf_counter() - started_at) * 1000),
            }
            return

        prompt = self._build_prompt(message=message, history=history, session_memory=memory, retrieval=retrieval)
        yield {"type": "status", "stage": "generating", "message": "جاري توليد الإجابة."}

        accumulated = ""
        streamed = False
        try:
            async for chunk in self._astream_llm(prompt):
                if not chunk:
                    continue
                streamed = True
                accumulated += chunk
                yield {"type": "delta", "delta": chunk}
        except Exception:
            streamed = False

        if not streamed:
            try:
                accumulated = await self._invoke_with_fallback(prompt)
            except Exception:
                accumulated = self._fallback_synthesis(retrieval)
            for block in self._yield_blocks(accumulated):
                yield {"type": "delta", "delta": block}

        final_answer, output_status, notes = self._finalize_answer(
            answer=accumulated,
            retrieval=retrieval,
            input_assessment=input_assessment,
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
            "suggestions": [item.model_dump() for item in build_suggestions(question=message, answer=final_answer, retrieved_context=retrieval.items)],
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
