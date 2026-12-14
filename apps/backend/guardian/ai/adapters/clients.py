"""Narrow adapter interface for vetted free-tier AI inference endpoints."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Protocol, cast

import httpx

from guardian.ai.zero_cost_guard.guard import FreeRouteSpec
from guardian.core.exceptions import ProviderUnavailableError, QuotaExhaustedError
from guardian.core.redaction import redact_text


@dataclass(frozen=True, slots=True)
class ProviderCompletion:
    """Raw completion returned by a verified free provider adapter."""

    provider: str
    model_id: str
    text: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int


class FreeProviderClient(Protocol):
    """Protocol allowing real HTTPS calls or deterministic offline mocks in tests."""

    def complete_structured(
        self,
        *,
        route: FreeRouteSpec,
        system_prompt: str,
        user_prompt: str,
        api_key: str,
        timeout_sec: float = 15.0,
    ) -> ProviderCompletion: ...


class HttpxFreeProviderClient:
    """Adapter calling only pre-validated HTTPS free-tier APIs with no billing fallback."""

    def complete_structured(
        self,
        *,
        route: FreeRouteSpec,
        system_prompt: str,
        user_prompt: str,
        api_key: str,
        timeout_sec: float = 15.0,
    ) -> ProviderCompletion:
        if not route.billing_verified_zero:
            raise ProviderUnavailableError(
                f"Refusing to invoke unverified route '{route.provider}'.",
            )

        started = time.perf_counter()
        endpoint_url, headers, body = self._build_request(
            route, system_prompt, user_prompt, api_key
        )

        try:
            with httpx.Client(timeout=timeout_sec) as client:
                response = client.post(endpoint_url, headers=headers, json=body)
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError(
                f"Provider '{route.provider}' request error: {redact_text(str(exc))}",
            ) from exc

        latency_ms = max(1, int((time.perf_counter() - started) * 1000))

        if response.status_code == 429:
            raise QuotaExhaustedError(
                f"Free-tier rate limit/quota reached on '{route.provider}'.",
            )
        if response.status_code in {401, 402, 403}:
            raise ProviderUnavailableError(
                f"Provider '{route.provider}' rejected credential or free-tier access "
                f"(HTTP {response.status_code}).",
            )
        if response.status_code >= 400:
            raise ProviderUnavailableError(
                f"Provider '{route.provider}' returned HTTP {response.status_code}.",
            )

        data = cast(dict[str, object], response.json())
        text, prompt_toks, completion_toks = self._extract_response(route, data)
        return ProviderCompletion(
            provider=route.provider,
            model_id=route.model_id,
            text=text,
            prompt_tokens=prompt_toks,
            completion_tokens=completion_toks,
            latency_ms=latency_ms,
        )

    @staticmethod
    def _build_request(
        route: FreeRouteSpec,
        system_prompt: str,
        user_prompt: str,
        api_key: str,
    ) -> tuple[str, dict[str, str], dict[str, object]]:
        if route.provider == "gemini":
            return (
                route.endpoint_url,
                {"Content-Type": "application/json", "x-goog-api-key": api_key},
                {
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"parts": [{"text": user_prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json"},
                },
            )

        if route.provider == "cloudflare":
            account_id = os.environ.get("GUARDIAN_CLOUDFLARE_ACCOUNT_ID", "").strip()
            token = api_key
            if ":" in api_key:
                raw_acct, raw_tok = api_key.split(":", 1)
                if raw_acct.strip() and raw_tok.strip():
                    account_id = raw_acct.strip()
                    token = raw_tok.strip()
            endpoint_url = (
                f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{route.model_id}"
                if account_id
                else route.endpoint_url
            )
            return (
                endpoint_url,
                {"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
                {
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ]
                },
            )

        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
        payload: dict[str, object] = {
            "model": route.model_id,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.1,
        }
        if route.provider == "groq":
            payload["response_format"] = {"type": "json_object"}
        if route.provider == "openrouter":
            headers["HTTP-Referer"] = "https://guardian.local"
            headers["X-Title"] = "Guardian AI"
        return (route.endpoint_url, headers, payload)

    @staticmethod
    def _extract_response(
        route: FreeRouteSpec,
        data: dict[str, object],
    ) -> tuple[str, int, int]:
        if route.provider == "gemini":
            candidates = cast(list[dict[str, object]], data.get("candidates") or [])
            if not candidates:
                raise ProviderUnavailableError("Gemini returned empty candidates list.")
            content = cast(dict[str, object], candidates[0].get("content") or {})
            parts = cast(list[dict[str, object]], content.get("parts") or [])
            text = str(parts[0].get("text") or "") if parts else ""
            usage_meta = cast(dict[str, object], data.get("usageMetadata") or {})
            return (
                text,
                int(cast(int, usage_meta.get("promptTokenCount") or 0)),
                int(cast(int, usage_meta.get("candidatesTokenCount") or 0)),
            )

        if route.provider == "cloudflare":
            result = cast(dict[str, object], data.get("result") or {})
            raw_resp = result.get("response")
            text = (
                json.dumps(raw_resp) if isinstance(raw_resp, (dict, list)) else str(raw_resp or "")
            )
            cf_usage = cast(dict[str, object], result.get("usage") or {})
            return (
                text,
                int(cast(int, cf_usage.get("prompt_tokens") or 0)),
                int(cast(int, cf_usage.get("completion_tokens") or 0)),
            )

        choices = cast(list[dict[str, object]], data.get("choices") or [])
        if not choices:
            raise ProviderUnavailableError(f"Provider '{route.provider}' returned empty choices.")
        message = cast(dict[str, object], choices[0].get("message") or {})
        text = str(message.get("content") or "")
        usage = cast(dict[str, object], data.get("usage") or {})
        return (
            text,
            int(cast(int, usage.get("prompt_tokens") or 0)),
            int(cast(int, usage.get("completion_tokens") or 0)),
        )
