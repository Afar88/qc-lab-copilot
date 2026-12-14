from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from typing import Any, Callable

import httpx

from app.config import Settings
from app.models import FaultInjectionConfig


class LLMUnavailableError(RuntimeError):
    """Raised when all configured LLM models fail or no API key is available."""


@dataclass
class LLMResult:
    data: dict[str, Any]
    model_used: str
    fallback_triggered: bool = False
    retries_used: int = 0


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


class GeminiLLMClient:
    """Resilient Gemini REST client with timeouts, exponential backoff, and model fallback."""

    def __init__(self, settings: Settings):
        self.settings = settings

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        faults: FaultInjectionConfig | None = None,
        inline_base64: str | None = None,
        inline_mime: str | None = None,
        on_event: Callable[[str, str, dict[str, Any]], None] | None = None,
    ) -> LLMResult:
        faults = faults or FaultInjectionConfig()

        if faults.simulate_all_llm_outage:
            if on_event:
                on_event(
                    "model_fallback",
                    "Fault injection: simulating total LLM outage -> switching to deterministic safe mode",
                    {"fault": "simulate_all_llm_outage"},
                )
            raise LLMUnavailableError("Simulated total LLM outage")

        if not self.settings.gemini_api_key:
            raise LLMUnavailableError("GEMINI_API_KEY not configured")

        models = [self.settings.gemini_primary_model, self.settings.gemini_fallback_model]
        total_retries = 0
        last_error: Exception | None = None

        for idx, model in enumerate(models):
            is_fallback = idx > 0
            for attempt in range(self.settings.llm_max_retries + 1):
                try:
                    # Fault injection: force 429 on primary model
                    if idx == 0 and faults.simulate_primary_rate_limit:
                        raise httpx.HTTPStatusError(
                            "Simulated 429 Too Many Requests on primary model",
                            request=httpx.Request("POST", "https://generativelanguage.googleapis.com"),
                            response=httpx.Response(429),
                        )

                    data = await self._call_gemini(
                        model=model,
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        inline_base64=inline_base64,
                        inline_mime=inline_mime,
                    )
                    return LLMResult(
                        data=data,
                        model_used=model,
                        fallback_triggered=is_fallback,
                        retries_used=total_retries,
                    )
                except (httpx.TimeoutException, httpx.HTTPStatusError, json.JSONDecodeError, ValueError) as exc:
                    last_error = exc
                    status_code = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
                    is_retryable = status_code in (429, 500, 502, 503, 504) or isinstance(
                        exc, (httpx.TimeoutException, json.JSONDecodeError, ValueError)
                    )

                    # On simulated 429, retry once quickly then fall back to secondary model
                    if idx == 0 and faults.simulate_primary_rate_limit:
                        total_retries += 1
                        if on_event:
                            on_event(
                                "model_fallback",
                                f"Primary model {model} returned 429 (simulated) -> falling back to {models[1]}",
                                {"from_model": model, "to_model": models[1], "status_code": 429},
                            )
                        break

                    if is_retryable and attempt < self.settings.llm_max_retries:
                        total_retries += 1
                        backoff = 0.4 * (2 ** attempt)
                        if on_event:
                            on_event(
                                "retry_scheduled",
                                f"Retrying {model} (attempt {attempt + 2}) after {type(exc).__name__}",
                                {"model": model, "backoff_s": backoff},
                            )
                        await asyncio.sleep(backoff)
                        continue

                    if not is_fallback and len(models) > 1:
                        if on_event:
                            on_event(
                                "model_fallback",
                                f"Model {model} failed ({type(exc).__name__}) -> falling back to {models[1]}",
                                {"from_model": model, "to_model": models[1]},
                            )
                    break
                except Exception as exc:
                    last_error = exc
                    if not is_fallback and len(models) > 1 and on_event:
                        on_event(
                            "model_fallback",
                            f"Model {model} error -> falling back to {models[1]}",
                            {"from_model": model, "to_model": models[1]},
                        )
                    break

        raise LLMUnavailableError(f"All Gemini models failed: {last_error}")

    async def _call_gemini(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        inline_base64: str | None = None,
        inline_mime: str | None = None,
    ) -> dict[str, Any]:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent?key={self.settings.gemini_api_key}"
        )
        parts: list[dict[str, Any]] = [{"text": user_prompt}]
        if inline_base64 and inline_mime:
            parts.append({"inline_data": {"mime_type": inline_mime, "data": inline_base64}})

        payload: dict[str, Any] = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "temperature": 0.15,
                "responseMimeType": "application/json",
            },
        }
        async with httpx.AsyncClient(timeout=self.settings.llm_timeout_seconds) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            body = resp.json()

        candidates = body.get("candidates") or []
        if not candidates:
            raise ValueError("Gemini returned empty candidates")
        text = candidates[0]["content"]["parts"][0]["text"]
        return _extract_json(text)
