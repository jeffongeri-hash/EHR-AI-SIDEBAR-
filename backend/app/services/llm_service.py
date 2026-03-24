"""
LLM Service

Supports multiple providers:
  - Anthropic Claude (claude-sonnet-4-6, claude-opus-4-6, etc.)
  - Ollama (local: llama3, deepseek-r1, mistral, phi3, etc.)
  - HuggingFace Transformers (custom / fine-tuned models)

All providers expose a unified async interface.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import AsyncGenerator, Optional

import anthropic
import httpx
from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import settings
from app.core.token_counter import check_context_fits, estimate_tokens
from app.db.repositories import ConversationRepository
from app.models.schemas import (
    ChatMessage,
    ChatRequest,
    ChatResponse,
    ConversationHistory,
    MessageRole,
    ModelInfo,
    ModelProvider,
)

# ── Conversation repository (persistent DB store) ─────────────────────────────
_conv_repo = ConversationRepository()

# ── Context window limits per model (tokens) ─────────────────────────────────
_CONTEXT_WINDOWS: dict[str, int] = {
    # Claude models — 200 k context
    "claude-sonnet-4-6": 200_000,
    "claude-opus-4-6": 200_000,
    "claude-haiku-4-5-20251001": 200_000,
    # Common Ollama models — conservative defaults
    "llama3.2": 128_000,
    "llama3.1": 128_000,
    "llama3": 8_192,
    "llama2": 4_096,
    "mistral": 32_768,
    "deepseek-r1": 64_000,
    "phi3": 128_000,
    "gemma2": 8_192,
}
_DEFAULT_CONTEXT_WINDOW = 8_192  # conservative fallback for unknown models

# ── Default system prompt for EHR context ────────────────────────────────────
EHR_SYSTEM_PROMPT = """You are an intelligent EHR (Electronic Health Record) assistant with
expertise in medical documentation, clinical notes, lab results, and patient data analysis.

You can:
- Analyse uploaded medical documents (PDFs, images, scans)
- Answer questions about patient records, diagnoses, and treatments
- Extract structured information from unstructured clinical text
- Summarise lengthy documents
- Identify key medical findings, dates, medications, and lab values

Always be accurate, cite the document when quoting, and flag any ambiguities.
Do NOT provide diagnoses or treatment recommendations — refer clinical decisions to qualified practitioners."""


# ── Base provider ─────────────────────────────────────────────────────────────

class BaseLLMProvider:
    async def chat(self, request: ChatRequest, context: str = "") -> ChatResponse:
        raise NotImplementedError

    async def stream_chat(
        self, request: ChatRequest, context: str = ""
    ) -> AsyncGenerator[str, None]:
        raise NotImplementedError

    async def list_models(self) -> list[ModelInfo]:
        raise NotImplementedError


# ── Anthropic Claude ──────────────────────────────────────────────────────────

class ClaudeProvider(BaseLLMProvider):
    def __init__(self):
        self.client = anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
    async def chat(self, request: ChatRequest, context: str = "") -> ChatResponse:
        model = request.model_name or settings.CLAUDE_MODEL
        messages = await self._build_messages(request, context)
        system = request.system_prompt or EHR_SYSTEM_PROMPT

        ctx_window = _CONTEXT_WINDOWS.get(model, _DEFAULT_CONTEXT_WINDOW)
        check_context_fits(
            estimated_input_tokens=estimate_tokens(messages, system),
            model_name=model,
            context_window=ctx_window,
            max_output_tokens=request.max_tokens,
        )

        response = await self.client.messages.create(
            model=model,
            max_tokens=request.max_tokens,
            temperature=request.temperature,
            system=system,
            messages=messages,
        )

        content = response.content[0].text if response.content else ""
        usage = {
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
        }

        return self._build_response(request, content, model, usage)

    async def stream_chat(
        self, request: ChatRequest, context: str = ""
    ) -> AsyncGenerator[str, None]:
        model = request.model_name or settings.CLAUDE_MODEL
        messages = await self._build_messages(request, context)
        system = request.system_prompt or EHR_SYSTEM_PROMPT

        ctx_window = _CONTEXT_WINDOWS.get(model, _DEFAULT_CONTEXT_WINDOW)
        check_context_fits(
            estimated_input_tokens=estimate_tokens(messages, system),
            model_name=model,
            context_window=ctx_window,
            max_output_tokens=request.max_tokens,
        )

        async with self.client.messages.stream(
            model=model,
            max_tokens=request.max_tokens,
            temperature=request.temperature,
            system=system,
            messages=messages,
        ) as stream:
            async for text in stream.text_stream:
                yield text

    async def list_models(self) -> list[ModelInfo]:
        return [
            ModelInfo(name="claude-sonnet-4-6", provider=ModelProvider.CLAUDE,
                      display_name="Claude Sonnet 4.6", context_length=200000,
                      supports_vision=True, description="Latest Claude Sonnet – fast & powerful"),
            ModelInfo(name="claude-opus-4-6", provider=ModelProvider.CLAUDE,
                      display_name="Claude Opus 4.6", context_length=200000,
                      supports_vision=True, description="Most capable Claude model"),
            ModelInfo(name="claude-haiku-4-5-20251001", provider=ModelProvider.CLAUDE,
                      display_name="Claude Haiku 4.5", context_length=200000,
                      supports_vision=True, description="Fastest Claude model"),
        ]

    # ── helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    async def _build_messages(request: ChatRequest, context: str) -> list[dict]:
        history = None
        if request.conversation_id:
            history = await _conv_repo.get(request.conversation_id)
        if history is None:
            history = ConversationHistory(
                conversation_id=request.conversation_id or "",
                messages=[],
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
            )

        msgs: list[dict] = []
        for msg in history.messages[-20:]:  # keep last 20 turns
            msgs.append({"role": msg.role.value, "content": msg.content})

        # Inject document context
        user_content = request.message
        if context:
            user_content = (
                f"<document_context>\n{context}\n</document_context>\n\n{request.message}"
            )

        msgs.append({"role": "user", "content": user_content})
        return msgs

    @staticmethod
    def _build_response(
        request: ChatRequest, content: str, model: str, usage: dict
    ) -> ChatResponse:
        conv_id = request.conversation_id or str(uuid.uuid4())
        msg = ChatMessage(role=MessageRole.ASSISTANT, content=content)
        return ChatResponse(
            conversation_id=conv_id,
            message=msg,
            model_used=model,
            usage=usage,
        )


# ── Ollama (local) ────────────────────────────────────────────────────────────

class OllamaProvider(BaseLLMProvider):
    BASE = settings.OLLAMA_BASE_URL

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8))
    async def chat(self, request: ChatRequest, context: str = "") -> ChatResponse:
        model = request.model_name or settings.OLLAMA_DEFAULT_MODEL
        messages = await self._build_messages(request, context)

        ctx_window = _CONTEXT_WINDOWS.get(model, _DEFAULT_CONTEXT_WINDOW)
        check_context_fits(
            estimated_input_tokens=estimate_tokens(messages),
            model_name=model,
            context_window=ctx_window,
            max_output_tokens=request.max_tokens,
        )

        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(
                f"{self.BASE}/api/chat",
                json={
                    "model": model,
                    "messages": messages,
                    "stream": False,
                    "options": {
                        "temperature": request.temperature,
                        "num_predict": request.max_tokens,
                    },
                },
            )
            resp.raise_for_status()
            data = resp.json()

        content = data.get("message", {}).get("content", "")
        usage = {
            "input_tokens": data.get("prompt_eval_count", 0),
            "output_tokens": data.get("eval_count", 0),
        }

        conv_id = request.conversation_id or str(uuid.uuid4())
        msg = ChatMessage(role=MessageRole.ASSISTANT, content=content)
        return ChatResponse(
            conversation_id=conv_id, message=msg, model_used=model, usage=usage
        )

    async def stream_chat(
        self, request: ChatRequest, context: str = ""
    ) -> AsyncGenerator[str, None]:
        model = request.model_name or settings.OLLAMA_DEFAULT_MODEL
        messages = await self._build_messages(request, context)

        ctx_window = _CONTEXT_WINDOWS.get(model, _DEFAULT_CONTEXT_WINDOW)
        check_context_fits(
            estimated_input_tokens=estimate_tokens(messages),
            model_name=model,
            context_window=ctx_window,
            max_output_tokens=request.max_tokens,
        )

        async with httpx.AsyncClient(timeout=300.0) as client:
            async with client.stream(
                "POST",
                f"{self.BASE}/api/chat",
                json={"model": model, "messages": messages, "stream": True},
            ) as resp:
                async for line in resp.aiter_lines():
                    if line:
                        try:
                            chunk = json.loads(line)
                            text = chunk.get("message", {}).get("content", "")
                            if text:
                                yield text
                        except json.JSONDecodeError:
                            pass

    async def list_models(self) -> list[ModelInfo]:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(f"{self.BASE}/api/tags")
                resp.raise_for_status()
                data = resp.json()
            models = []
            for m in data.get("models", []):
                name = m.get("name", "")
                size_gb = m.get("size", 0) / 1e9
                models.append(ModelInfo(
                    name=name,
                    provider=ModelProvider.OLLAMA,
                    display_name=name,
                    context_length=8192,
                    supports_vision="llava" in name or "vision" in name,
                    is_local=True,
                    size_gb=round(size_gb, 1),
                ))
            return models
        except Exception as exc:
            logger.warning(f"Could not reach Ollama: {exc}")
            return []

    @staticmethod
    async def _build_messages(request: ChatRequest, context: str) -> list[dict]:
        msgs: list[dict] = [
            {"role": "system", "content": request.system_prompt or EHR_SYSTEM_PROMPT}
        ]
        if request.conversation_id:
            history = await _conv_repo.get(request.conversation_id)
            if history:
                for msg in history.messages[-18:]:
                    msgs.append({"role": msg.role.value, "content": msg.content})

        user_content = request.message
        if context:
            user_content = f"<document_context>\n{context}\n</document_context>\n\n{request.message}"
        msgs.append({"role": "user", "content": user_content})
        return msgs


# ── LLM Service (router) ──────────────────────────────────────────────────────

class LLMService:
    def __init__(self):
        self._providers: dict[ModelProvider, BaseLLMProvider] = {}

    def _get_provider(self, provider: ModelProvider) -> BaseLLMProvider:
        if provider not in self._providers:
            if provider == ModelProvider.CLAUDE:
                self._providers[provider] = ClaudeProvider()
            elif provider == ModelProvider.OLLAMA:
                self._providers[provider] = OllamaProvider()
            else:
                raise ValueError(f"Unknown provider: {provider}")
        return self._providers[provider]

    async def chat(
        self,
        request: ChatRequest,
        document_context: str = "",
    ) -> ChatResponse:
        provider = self._get_provider(request.model_provider)
        response = await provider.chat(request, document_context)

        # Persist conversation
        await self._update_history(request, response)
        return response

    async def stream_chat(
        self,
        request: ChatRequest,
        document_context: str = "",
    ) -> AsyncGenerator[str, None]:
        provider = self._get_provider(request.model_provider)
        collected = []
        async for chunk in provider.stream_chat(request, document_context):
            collected.append(chunk)
            yield chunk

        # Persist after stream completes
        full_content = "".join(collected)
        conv_id = request.conversation_id or str(uuid.uuid4())
        synthetic_response = ChatResponse(
            conversation_id=conv_id,
            message=ChatMessage(role=MessageRole.ASSISTANT, content=full_content),
            model_used=request.model_name or "unknown",
        )
        await self._update_history(request, synthetic_response)

    async def list_all_models(self) -> list[ModelInfo]:
        claude = await self._get_provider(ModelProvider.CLAUDE).list_models()
        ollama = await self._get_provider(ModelProvider.OLLAMA).list_models()
        return claude + ollama

    async def get_conversation(self, conv_id: str) -> Optional[ConversationHistory]:
        return await _conv_repo.get(conv_id)

    async def clear_conversation(self, conv_id: str) -> bool:
        return await _conv_repo.delete(conv_id)

    # ── private ───────────────────────────────────────────────────────────────

    @staticmethod
    async def _update_history(request: ChatRequest, response: ChatResponse) -> None:
        conv_id = response.conversation_id
        history = await _conv_repo.get(conv_id)
        if history is None:
            history = ConversationHistory(
                conversation_id=conv_id,
                messages=[],
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
            )
        history.messages.append(ChatMessage(role=MessageRole.USER, content=request.message))
        history.messages.append(response.message)
        history.updated_at = datetime.utcnow()
        if request.document_ids:
            for did in request.document_ids:
                if did not in history.document_ids:
                    history.document_ids.append(did)
        await _conv_repo.save(history)
