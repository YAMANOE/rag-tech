from __future__ import annotations

<<<<<<< HEAD
from app.agent.pipeline import LegalAssistantAgent, legal_agent

__all__ = ["LegalAssistantAgent", "legal_agent"]
=======
import asyncio
import json
import time
from dataclasses import dataclass, field
import re
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, StateGraph

from app.agent.tools import chronology_checker, conflict_checker, graph_traversal, keyword_search, vector_search
from app.core.config import settings


SYSTEM_PROMPT = """
أنت مساعد قانوني أردني متخصص بالتشريعات الأردنية. تعمل لصالح منصة "الانس".

**القواعد الإلزامية:**
1. قبل الإجابة، استدعِ الأدوات المتاحة دائماً للحصول على السياق القانوني.
2. عند ذكر أي قانون أو تشريع، التزم بصيغة الاستشهاد التالية:
   - [اسم القانون - رقم القانون لسنة XXX]
   - مثال: [قانون التجارة - رقم 12 لسنة 1966]
3. لا تذكر مادة أو نصاً قانونياً لم يرد في السياق المسترجع.
4. عند السؤال عن تعارض أو تناقض بين قوانين:
   - استرجع كلا القانونين
   - قارن موضوعهما وأساسهما القانوني
   - حدد صراحةً: هل يوجد تعارض أم لا، ولماذا
5. إذا كان السياق غير كافٍ، أبلغ المستخدم بعدم كفاية بيانات قاعدة المعرفة لكن بنفس لغة المستخدم.
6. أجب بلغة المستخدم: إن كان السؤال بالعربية فأجب بالعربية، وإن كان بالإنجليزية فأجب بالإنجليزية.
""".strip()


SYNTHESIS_PROMPT = """
أنت مساعد قانوني أردني. مهمتك توليد إجابة دقيقة ومستندة إلى السياق أدناه فقط.

**قواعد الإجابة:**
1. **الاستشهاد الإلزامي**: عند ذكر أي قانون، اذكر اسمه الكامل ورقمه وسنته:
   > [اسم القانون، رقم X لسنة XXXX]
2. **منع الاختلاق**: لا تضف مواد أو نصوصاً غير موجودة في السياق أدناه.
3. **كشف التعارض**: إذا طُلب فحص التعارض بين قوانين:
   - قارن الموضوع الرئيسي `primary_topic` وأساس الإصدار `legal_basis_text`
   - استنتج بوضوح: يوجد تعارض / لا يوجد تعارض / يلزم مزيد من البيانات
4. **الاقتباس**: اقتبس نص `normalized_text` مع تفضيل `raw_text` متى توفر.
5. إذا كان السياق فارغاً، قل بعدم كفاية بيانات قاعدة المعرفة بنفس لغة المستخدم.
6. افحص نتائج `chronology_checker` قبل النتيجة النهائية، واذكر إن كان النص الأصلي قد عُدِّل أو نُسخ.
7. افحص نتائج `conflict_checker` عند أسئلة التعارض، واذكر نوع العلاقة (AMENDS/REPEALS/SUPERSEDES) وأثرها القانوني.
8. أجب بلغة المستخدم وبأسلوب قانوني واضح.

**سياق الاسترجاع (JSON):**
{retrieved_context_json}
""".strip()



@dataclass
class LegalAssistantGraphState:
    messages: list[BaseMessage] = field(default_factory=list)
    user_id: str = ""
    session_id: str = ""
    retrieved_context: list[dict[str, Any]] = field(default_factory=list)


class LegalAssistantAgent:
    def __init__(self) -> None:
        self.llm: ChatGoogleGenerativeAI | None = None
        self.llm_with_tools: Any = None
        self.graph = None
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
            raise RuntimeError(
                "GOOGLE_API_KEY is missing. Set it in root .env before calling /api/v1/chat."
            )

        if self.llm is not None and self.llm_with_tools is not None:
            return

        self.active_model = self.model_candidates[0]
        self.llm = ChatGoogleGenerativeAI(
            model=self.active_model,
            google_api_key=settings.google_api_key,
            temperature=0.1,
            max_retries=settings.gemini_max_retries,
        )
        self.llm_with_tools = self.llm.bind_tools([vector_search, keyword_search, chronology_checker, conflict_checker, graph_traversal])

    def _switch_model(self, model_name: str) -> None:
        self.active_model = model_name
        self.llm = ChatGoogleGenerativeAI(
            model=model_name,
            google_api_key=settings.google_api_key,
            temperature=0.1,
            max_retries=settings.gemini_max_retries,
        )
        self.llm_with_tools = self.llm.bind_tools([vector_search, keyword_search, chronology_checker, conflict_checker, graph_traversal])

    async def _invoke_with_fallback(self, messages: list[BaseMessage], use_tools: bool) -> AIMessage:
        if self.quota_exhausted:
            raise RuntimeError("Gemini quota exhausted; using retrieval-only fallback.")

        self._ensure_llm()

        ordered = list(self.model_candidates)
        if self.active_model is not None and self.active_model in ordered:
            ordered = [self.active_model] + [m for m in ordered if m != self.active_model]

        last_exc: Exception | None = None
        for model_name in ordered:
            try:
                if self.active_model != model_name:
                    self._switch_model(model_name)

                if use_tools:
                    if self.llm_with_tools is None:
                        raise RuntimeError("LLM tools binding failed.")
                    await self._throttle_llm_calls()
                    response = await self.llm_with_tools.ainvoke(messages)
                else:
                    if self.llm is None:
                        raise RuntimeError("LLM initialization failed.")
                    await self._throttle_llm_calls()
                    response = await self.llm.ainvoke(messages)

                if isinstance(response, AIMessage):
                    return response
                return AIMessage(content=str(getattr(response, "content", "")))
            except Exception as exc:
                last_exc = exc
                if self._is_quota_error(exc):
                    self.quota_exhausted = True
                    break
                continue

        raise RuntimeError(f"All Gemini model candidates failed: {last_exc}")

    async def _agent_node(self, state: LegalAssistantGraphState) -> dict[str, Any]:
        if settings.gemini_force_tools_first:
            latest_user_query = ""
            for msg in reversed(state.messages):
                if isinstance(msg, HumanMessage):
                    latest_user_query = str(msg.content)
                    break

            response = AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "vector_search",
                        "args": {"query": latest_user_query},
                        "id": "forced-tool-1",
                        "type": "tool_call",
                    },
                    {
                        "name": "keyword_search",
                        "args": {"query": latest_user_query},
                        "id": "forced-tool-2",
                        "type": "tool_call",
                    },
                    {
                        "name": "chronology_checker",
                        "args": {"query": latest_user_query},
                        "id": "forced-tool-3",
                        "type": "tool_call",
                    },
                    {
                        "name": "conflict_checker",
                        "args": {"query": latest_user_query},
                        "id": "forced-tool-4",
                        "type": "tool_call",
                    },
                    {
                        "name": "graph_traversal",
                        "args": {"node_ref": latest_user_query},
                        "id": "forced-tool-5",
                        "type": "tool_call",
                    },
                ],
            )
            return {"messages": [*state.messages, response]}

        if self.quota_exhausted:
            latest_user_query = ""
            for msg in reversed(state.messages):
                if isinstance(msg, HumanMessage):
                    latest_user_query = str(msg.content)
                    break

            response = AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "vector_search",
                        "args": {"query": latest_user_query},
                        "id": "fallback-tool-1",
                        "type": "tool_call",
                    },
                    {
                        "name": "keyword_search",
                        "args": {"query": latest_user_query},
                        "id": "fallback-tool-2",
                        "type": "tool_call",
                    },
                    {
                        "name": "chronology_checker",
                        "args": {"query": latest_user_query},
                        "id": "fallback-tool-3",
                        "type": "tool_call",
                    },
                    {
                        "name": "conflict_checker",
                        "args": {"query": latest_user_query},
                        "id": "fallback-tool-4",
                        "type": "tool_call",
                    },
                    {
                        "name": "graph_traversal",
                        "args": {"node_ref": latest_user_query},
                        "id": "fallback-tool-5",
                        "type": "tool_call",
                    },
                ],
            )
            return {"messages": [*state.messages, response]}

        try:
            response = await self._invoke_with_fallback(
                [SystemMessage(content=SYSTEM_PROMPT), *state.messages],
                use_tools=True,
            )
        except Exception:
            latest_user_query = ""
            for msg in reversed(state.messages):
                if isinstance(msg, HumanMessage):
                    latest_user_query = str(msg.content)
                    break

            response = AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "vector_search",
                        "args": {"query": latest_user_query},
                        "id": "fallback-tool-1",
                        "type": "tool_call",
                    },
                    {
                        "name": "keyword_search",
                        "args": {"query": latest_user_query},
                        "id": "fallback-tool-2",
                        "type": "tool_call",
                    },
                    {
                        "name": "chronology_checker",
                        "args": {"query": latest_user_query},
                        "id": "fallback-tool-3",
                        "type": "tool_call",
                    },
                    {
                        "name": "conflict_checker",
                        "args": {"query": latest_user_query},
                        "id": "fallback-tool-4",
                        "type": "tool_call",
                    },
                    {
                        "name": "graph_traversal",
                        "args": {"node_ref": latest_user_query},
                        "id": "fallback-tool-5",
                        "type": "tool_call",
                    },
                ],
            )
        return {"messages": [*state.messages, response]}

    @staticmethod
    def _detect_language_from_state(state: LegalAssistantGraphState) -> str:
        for msg in reversed(state.messages):
            if isinstance(msg, HumanMessage):
                text = str(msg.content)
                if re.search(r"[\u0600-\u06FF]", text):
                    return "ar"
                if re.search(r"[A-Za-z]", text):
                    return "en"
        return "ar"

    def _fallback_synthesis_text(self, state: LegalAssistantGraphState) -> str:
        context = state.retrieved_context
        lang = self._detect_language_from_state(state)
        if not context:
            if lang == "en":
                return "The generation model is temporarily unavailable, and there is not enough context in the knowledge base to answer accurately."
            return "تعذر الوصول إلى نموذج التوليد حالياً، ولم يتم العثور على سياق كافٍ في قاعدة المعرفة للإجابة بدقة."

        lines = (
            ["The generation model is temporarily unavailable. Here is a direct summary from the knowledge base:"]
            if lang == "en"
            else ["تعذر استخدام نموذج التوليد حالياً، وهذه خلاصة مباشرة من قاعدة المعرفة:"]
        )
        for item in context[:5]:
            source = str(item.get("source", "")).strip()
            if source in {"vector_search", "keyword_search", "hybrid_search"}:
                doc_slug = str(item.get("doc_slug", "")).strip()
                section_label = str(item.get("section_label", "")).strip()
                text = str(item.get("normalized_text", "")).strip()
                preview = text[:180] + ("..." if len(text) > 180 else "")
                lines.append(f"- [{doc_slug}] {section_label}: {preview}")
            elif source == "graph_traversal":
                edge_type = str(item.get("edge_type", "")).strip()
                target_doc = str(item.get("target_doc_slug", "")).strip()
                if lang == "en":
                    lines.append(f"- Legal relation: {edge_type} -> {target_doc}")
                else:
                    lines.append(f"- علاقة قانونية: {edge_type} -> {target_doc}")
            elif source == "chronology_checker":
                edge_type = str(item.get("edge_type", "")).strip()
                related_doc = str(item.get("related_doc_slug", "")).strip()
                if lang == "en":
                    lines.append(f"- Amendment chronology: {edge_type} -> {related_doc}")
                else:
                    lines.append(f"- تسلسل تعديلات: {edge_type} -> {related_doc}")
            elif source == "conflict_checker":
                edge_type = str(item.get("edge_type", "")).strip()
                related_doc = str(item.get("related_doc_slug", "")).strip()
                if lang == "en":
                    lines.append(f"- Conflict signal: {edge_type} -> {related_doc}")
                else:
                    lines.append(f"- مؤشر تعارض: {edge_type} -> {related_doc}")

        return "\n".join(lines)

    async def _tools_node(self, state: LegalAssistantGraphState) -> dict[str, Any]:
        messages = state.messages
        if not messages:
            return {}

        last = messages[-1]
        tool_calls = getattr(last, "tool_calls", []) or []
        if not tool_calls:
            return {}

        collected_context = list(state.retrieved_context)
        tool_messages: list[ToolMessage] = []

        tool_map = {
            "vector_search": vector_search,
            "keyword_search": keyword_search,
            "chronology_checker": chronology_checker,
            "conflict_checker": conflict_checker,
            "graph_traversal": graph_traversal,
        }

        for call in tool_calls:
            name = str(call.get("name", ""))
            tool = tool_map.get(name)
            call_id = str(call.get("id", ""))
            args = call.get("args", {})
            if not isinstance(args, dict):
                args = {}

            if tool is None:
                payload = {"error": f"Unknown tool: {name}"}
                tool_messages.append(
                    ToolMessage(
                        content=json.dumps(payload, ensure_ascii=False),
                        tool_call_id=call_id,
                        name=name,
                    )
                )
                continue

            try:
                tool_output = await tool.ainvoke(args)
            except Exception as exc:
                tool_output = json.dumps(
                    [{"source": name, "error": str(exc)}],
                    ensure_ascii=False,
                )

            parsed_items: list[dict[str, Any]] = []
            if isinstance(tool_output, str):
                try:
                    maybe_items = json.loads(tool_output)
                    if isinstance(maybe_items, list):
                        for item in maybe_items:
                            if isinstance(item, dict):
                                parsed_items.append(item)
                except json.JSONDecodeError:
                    parsed_items = []

            collected_context.extend(parsed_items)
            tool_messages.append(
                ToolMessage(
                    content=tool_output if isinstance(tool_output, str) else json.dumps(tool_output, ensure_ascii=False),
                    tool_call_id=call_id,
                    name=name,
                )
            )

        return {
            "messages": [*state.messages, *tool_messages],
            "retrieved_context": collected_context,
        }

    async def _synthesize_node(self, state: LegalAssistantGraphState) -> dict[str, Any]:
        if self.quota_exhausted:
            response = AIMessage(content=self._fallback_synthesis_text(state))
            return {"messages": [*state.messages, response]}

        context_json = json.dumps(state.retrieved_context, ensure_ascii=False)
        synthesis_system = SYNTHESIS_PROMPT.format(retrieved_context_json=context_json)

        try:
            response = await self._invoke_with_fallback(
                [SystemMessage(content=synthesis_system), *state.messages],
                use_tools=False,
            )
        except Exception:
            response = AIMessage(content=self._fallback_synthesis_text(state))
        return {
            "messages": [*state.messages, response],
            "retrieved_context": state.retrieved_context,
        }

    def _route_from_agent(self, state: LegalAssistantGraphState) -> str:
        messages = state.messages
        if not messages:
            return "synthesize"

        last = messages[-1]
        tool_calls = getattr(last, "tool_calls", []) or []
        if tool_calls:
            return "tools"
        return "synthesize"

    def _ensure_graph(self) -> None:
        if self.graph is not None:
            return

        workflow = StateGraph(LegalAssistantGraphState)
        workflow.add_node("agent", self._agent_node)
        workflow.add_node("tools", self._tools_node)
        workflow.add_node("synthesize", self._synthesize_node)

        workflow.set_entry_point("agent")
        workflow.add_conditional_edges(
            "agent",
            self._route_from_agent,
            {
                "tools": "tools",
                "synthesize": "synthesize",
            },
        )
        workflow.add_edge("tools", "synthesize")
        workflow.add_edge("synthesize", END)

        self.graph = workflow.compile()

    async def run(
        self,
        message: str,
        history: list[dict[str, str]],
        user_id: str,
        session_id: str,
    ) -> dict[str, Any]:
        self._ensure_graph()
        graph = self.graph
        if graph is None:
            raise RuntimeError("Agent graph failed to initialize.")

        messages = []
        for item in history:
            role = item.get("role", "user")
            content = item.get("content", "")
            if not content:
                continue

            if role == "assistant":
                messages.append(AIMessage(content=content))
            else:
                messages.append(HumanMessage(content=content))

        messages.append(HumanMessage(content=message))

        input_state = LegalAssistantGraphState(
            messages=messages,
            user_id=user_id,
            session_id=session_id,
            retrieved_context=[],
        )
        result = await graph.ainvoke(input_state)

        if isinstance(result, LegalAssistantGraphState):
            output_messages = result.messages
            retrieved_context_raw = result.retrieved_context
        elif isinstance(result, dict):
            output_messages = result.get("messages", [])
            retrieved_context_raw = result.get("retrieved_context", [])
        else:
            output_messages = []
            retrieved_context_raw = []

        reply = ""
        sources: list[str] = []
        resources: list[dict[str, str]] = []

        for msg in output_messages:
            if isinstance(msg, AIMessage):
                reply = str(msg.content)

        if isinstance(retrieved_context_raw, list):
            for item in retrieved_context_raw:
                if not isinstance(item, dict):
                    continue
                source_name = str(item.get("source", "")).strip()
                if source_name:
                    sources.append(source_name)

                doc_slug = str(item.get("doc_slug", "")).strip()
                section_label = str(item.get("section_label", "")).strip()
                normalized_text = str(item.get("normalized_text", "")).strip()
                if doc_slug:
                    resources.append(
                        {
                            "doc_slug": doc_slug,
                            "section_label": section_label,
                            "excerpt": normalized_text[:220],
                        }
                    )

                related_doc = str(item.get("related_doc_slug", "")).strip()
                if related_doc:
                    resources.append(
                        {
                            "doc_slug": related_doc,
                            "section_label": str(item.get("edge_type", "")).strip(),
                            "excerpt": str(item.get("note", "")).strip(),
                        }
                    )

        dedup_resources: list[dict[str, str]] = []
        seen_keys: set[tuple[str, str]] = set()
        for item in resources:
            key = (item.get("doc_slug", ""), item.get("section_label", ""))
            if not key[0] or key in seen_keys:
                continue
            seen_keys.add(key)
            dedup_resources.append(item)

        return {
            "reply": reply or "عذراً، تعذر توليد إجابة حالياً.",
            "sources": sorted(set(sources)),
            "resources": dedup_resources[:10],
        }


legal_agent = LegalAssistantAgent()
>>>>>>> origin/khaled
