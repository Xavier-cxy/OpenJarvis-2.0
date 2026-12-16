"""FallbackEngine - tries several providers in order until one answers.

Default order: local Ollama (Qwen) -> Gemini -> NVIDIA.  When a provider fails
(quota, rate limit, outage, network, bad key) the next one is used.

Configuration (all optional, read from the environment or a ``.env`` file):
    FALLBACK_ORDER         comma list, default "ollama,gemini,nvidia"
    FALLBACK_LOCAL_MODEL   default "qwen3.5:4b"
    FALLBACK_GEMINI_MODEL  default "gemini-2.5-flash"
    FALLBACK_NVIDIA_MODEL  default "meta/llama-3.1-8b-instruct"
Keys: GEMINI_API_KEY (or GOOGLE_API_KEY), NIM_API_KEY (or NVIDIA_API_KEY).
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List, Optional, Sequence

import httpx

from openjarvis.core.registry import EngineRegistry
from openjarvis.core.types import Message
from openjarvis.engine._base import EngineConnectionError, messages_to_dicts
from openjarvis.engine._stubs import InferenceEngine

logger = logging.getLogger(__name__)


def _quiet_logging() -> None:
    """Send provider warnings to ~/.openjarvis/fallback.log instead of the terminal."""
    if getattr(logger, "_quiet", False):
        return
    logger._quiet = True  # type: ignore[attr-defined]
    logger.propagate = False
    logger.setLevel(logging.INFO)
    try:
        path = Path.home() / ".openjarvis" / "fallback.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(path, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        logger.addHandler(handler)
    except OSError:
        logger.addHandler(logging.NullHandler())


_quiet_logging()

_PASSTHROUGH = ("tools", "tool_choice", "top_p", "stop", "seed", "response_format")
_SIGNATURE_LIMIT = 256


def _after_tool(messages) -> bool:
    """True when the conversation already contains a tool result."""
    for m in messages:
        role = getattr(m, "role", None)
        if str(getattr(role, "value", role)).lower() == "tool":
            return True
    return False


def _load_dotenv(roots: Optional[List[Path]] = None) -> None:
    """Load KEY=VALUE lines from trusted .env files without overriding real env vars."""
    if roots is None:
        roots = [Path(__file__).resolve().parents[3], Path.home() / ".openjarvis"]
    for root in roots:
        path = root / ".env"
        if not path.is_file():
            continue
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            value = value.strip().strip('"').strip("'")
            os.environ.setdefault(key.strip(), value)


@dataclass
class _Provider:
    name: str
    base_url: str
    api_key: Optional[str]
    model: str
    timeout: float

    def headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}


def _build_providers() -> List[_Provider]:
    _load_dotenv()
    env = os.environ.get
    available: Dict[str, _Provider] = {
        "ollama": _Provider(
            "ollama",
            env("FALLBACK_OLLAMA_BASE")
            or (env("OLLAMA_HOST") or "http://localhost:11434").rstrip("/") + "/v1",
            None,
            env("FALLBACK_LOCAL_MODEL", "qwen3.5:4b"),
            1800.0,
        )
    }
    gem = env("GEMINI_API_KEY") or env("GOOGLE_API_KEY")
    if gem:
        available["gemini"] = _Provider(
            "gemini",
            env("FALLBACK_GEMINI_BASE")
            or "https://generativelanguage.googleapis.com/v1beta/openai",
            gem,
            env("FALLBACK_GEMINI_MODEL", "gemini-2.5-flash"),
            120.0,
        )
    nv = env("NIM_API_KEY") or env("NVIDIA_API_KEY")
    if nv:
        available["nvidia"] = _Provider(
            "nvidia",
            env("FALLBACK_NVIDIA_BASE") or "https://integrate.api.nvidia.com/v1",
            nv,
            env("FALLBACK_NVIDIA_MODEL", "meta/llama-3.1-8b-instruct"),
            120.0,
        )
    order = [x.strip() for x in env("FALLBACK_ORDER", "ollama,gemini,nvidia").split(",")]
    return [available[n] for n in order if n in available]


@EngineRegistry.register("fallback")
class FallbackEngine(InferenceEngine):
    """Try each configured provider in order; move on when one fails."""

    engine_id = "fallback"

    def __init__(self, host: str | None = None) -> None:
        self._providers = _build_providers()
        self.last_provider: Optional[str] = None
        self._sigs: Dict[Any, Any] = {}

    def _remember_signature(self, key: Any, value: Any) -> None:
        if not value:
            return
        if len(self._sigs) >= _SIGNATURE_LIMIT:
            for stale in list(self._sigs)[:len(self._sigs) - _SIGNATURE_LIMIT + 1]:
                self._sigs.pop(stale, None)
        self._sigs[key] = value

    def _candidates(self, messages: Sequence[Message], model: str) -> List[_Provider]:
        providers = self._providers_for(messages)
        if not model:
            return providers
        cloud_models = {p.model for p in self._providers if p.name != "ollama"}
        if model in cloud_models:
            return providers
        return [replace(p, model=model) if p.name == "ollama" else p for p in providers]

    # -- helpers ---------------------------------------------------------
    def _payload(
        self,
        prov: _Provider,
        messages: Sequence[Message],
        temperature: float,
        max_tokens: int,
        stream: bool,
        kwargs: Dict[str, Any],
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "model": prov.model,
            "messages": self._messages_for(messages),
            "temperature": temperature,
            "max_tokens": max_tokens if prov.name == "ollama" else max(max_tokens, 4096),
            "stream": stream,
        }
        for key in _PASSTHROUGH:
            if key in kwargs:
                payload[key] = kwargs[key]
        if prov.name == "gemini":
            effort = os.environ.get("FALLBACK_GEMINI_THINKING", "low")
            if effort and effort.lower() != "off":
                payload["reasoning_effort"] = effort
        if "tools" in payload and "tool_choice" not in payload:
            payload["tool_choice"] = "auto"
        return payload

    def _use_native_ollama(self, prov) -> bool:
        return prov.name == "ollama" and not os.environ.get("FALLBACK_OLLAMA_BASE")

    def _native_ollama(self):
        from openjarvis.engine.ollama import OllamaEngine

        host = os.environ.get("OLLAMA_HOST")
        return OllamaEngine(host=host) if host else OllamaEngine()

    def _messages_for(self, messages: Sequence[Message]) -> List[Dict[str, Any]]:
        """OpenAI-style messages, re-attaching Gemini thought signatures to tool calls."""
        out = messages_to_dicts(messages)
        for d in out:
            images = d.pop("images", None)
            if images:
                d["content"] = [
                    {"type": "text", "text": d["content"] or ""},
                    *({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image}"}}
                      for image in images),
                ]
            for tc in d.get("tool_calls") or []:
                fn = tc.get("function", {})
                sig = self._sigs.get(tc.get("id", "")) or self._sigs.get(
                    (fn.get("name", ""), fn.get("arguments", "{}"))
                )
                if sig:
                    tc["extra_content"] = sig
        return out

    def _generate_one(self, prov, messages, temperature, max_tokens, kwargs):
        if self._use_native_ollama(prov):
            result = self._native_ollama().generate(
                messages,
                model=prov.model,
                temperature=temperature,
                max_tokens=max_tokens,
                **{k: v for k, v in kwargs.items() if k in _PASSTHROUGH},
            )
            result["provider"] = "ollama"
            if not (result.get("content") or "").strip() and not result.get("tool_calls"):
                if _after_tool(messages):
                    result["content"] = "Done."
                else:
                    raise EngineConnectionError("ollama returned an empty answer")
            return result
        payload = self._payload(prov, messages, temperature, max_tokens, False, kwargs)
        with httpx.Client(base_url=prov.base_url, timeout=prov.timeout) as client:
            resp = client.post("/chat/completions", json=payload, headers=prov.headers())
            resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise EngineConnectionError(f"{prov.name} returned no choices")
        choice = choices[0]
        usage = data.get("usage", {}) or {}
        prompt = usage.get("prompt_tokens", 0)
        completion = usage.get("completion_tokens", 0)
        result: Dict[str, Any] = {
            "content": choice["message"].get("content") or "",
            "usage": {
                "prompt_tokens": prompt,
                "completion_tokens": completion,
                "total_tokens": prompt + completion,
            },
            "model": data.get("model", prov.model),
            "finish_reason": choice.get("finish_reason", "stop"),
            "provider": prov.name,
        }
        if not result["content"].strip() and not choice["message"].get("tool_calls"):
            if _after_tool(messages):
                result["content"] = "Done."
            else:
                raise EngineConnectionError(f"{prov.name} returned an empty answer")
        raw_calls = choice["message"].get("tool_calls") or []
        for tc in raw_calls:
            extra = tc.get("extra_content")
            if extra:
                fn = tc.get("function", {})
                self._remember_signature(tc.get("id", ""), extra)
                self._remember_signature((fn.get("name", ""), fn.get("arguments", "{}")), extra)
        if raw_calls:
            result["tool_calls"] = [
                {
                    "id": tc.get("id", ""),
                    "name": tc.get("function", {}).get("name", ""),
                    "arguments": tc.get("function", {}).get("arguments", "{}"),
                }
                for tc in raw_calls
            ]
        return result

    def _providers_for(self, messages: Sequence[Message]) -> List[_Provider]:
        if not any(message.images for message in messages):
            return self._providers
        # Send screenshots only to the explicitly supported vision provider.
        providers = [provider for provider in self._providers if provider.name == "gemini"]
        if not providers:
            raise EngineConnectionError("Image requests require Gemini in FALLBACK_ORDER with a configured key")
        return providers

    # -- InferenceEngine API ---------------------------------------------
    def generate(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        temperature: float = 0.7,
        max_tokens: int = 1024,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        errors: List[str] = []
        for prov in self._candidates(messages, model):
            try:
                result = self._generate_one(prov, messages, temperature, max_tokens, kwargs)
                self.last_provider = prov.name
                return result
            except Exception as exc:  # noqa: BLE001 - any failure -> next provider
                detail = str(exc)
                resp = getattr(exc, "response", None)
                if resp is not None:
                    try:
                        detail = f"{exc.response.status_code}: {resp.text[:300]}"
                    except Exception:  # noqa: BLE001
                        pass
                logger.warning("Provider %s failed (%s); trying next", prov.name, detail)
                errors.append(f"{prov.name}: {detail}")
        raise EngineConnectionError("All providers failed: " + " | ".join(errors))

    async def stream(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        temperature: float = 0.7,
        max_tokens: int = 1024,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        errors: List[str] = []
        for prov in self._candidates(messages, model):
            started = False
            try:
                if self._use_native_ollama(prov):
                    async for piece in self._native_ollama().stream(
                        messages,
                        model=prov.model,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        **{k: v for k, v in kwargs.items() if k in _PASSTHROUGH},
                    ):
                        if piece:
                            started = True
                            self.last_provider = prov.name
                            yield piece
                    if not started:
                        raise EngineConnectionError("ollama returned an empty answer")
                    return
                payload = self._payload(prov, messages, temperature, max_tokens, True, kwargs)
                async with httpx.AsyncClient(base_url=prov.base_url, timeout=prov.timeout) as client:
                    async with client.stream(
                        "POST", "/chat/completions", json=payload, headers=prov.headers()
                    ) as resp:
                        resp.raise_for_status()
                        async for line in resp.aiter_lines():
                            if not line.startswith("data:"):
                                continue
                            body = line[5:].strip()
                            if body == "[DONE]":
                                break
                            try:
                                chunk = json.loads(body)
                            except json.JSONDecodeError:
                                continue
                            choices = chunk.get("choices") or []
                            if not choices:
                                continue
                            delta = choices[0].get("delta") or {}
                            for tc in delta.get("tool_calls") or []:
                                extra = tc.get("extra_content")
                                if extra:
                                    fn = tc.get("function", {})
                                    self._remember_signature(tc.get("id", ""), extra)
                                    self._remember_signature(
                                        (fn.get("name", ""), fn.get("arguments", "{}")), extra)
                            text = delta.get("content")
                            if text:
                                started = True
                                self.last_provider = prov.name
                                yield text
                return
            except Exception as exc:  # noqa: BLE001
                if started:
                    raise
                logger.warning("Provider %s failed (%s); trying next", prov.name, exc)
                errors.append(f"{prov.name}: {exc}")
        raise EngineConnectionError("All providers failed: " + " | ".join(errors))

    def provider_models(self):
        return [(provider.name, provider.model) for provider in self._providers]

    def list_models(self) -> List[str]:
        return [p.model for p in self._providers]

    def health(self) -> bool:
        return bool(self._providers)


__all__ = ["FallbackEngine"]
