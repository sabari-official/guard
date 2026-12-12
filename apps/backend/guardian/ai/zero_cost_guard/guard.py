"""Fail-closed ₹0 billing guard and verified free route registry (VAL-004)."""

from __future__ import annotations

from dataclasses import dataclass

from guardian.ai.schemas import ProviderName
from guardian.core.config import GuardianSettings
from guardian.core.exceptions import PermissionDeniedError


@dataclass(frozen=True, slots=True)
class FreeRouteSpec:
    """Explicitly vetted zero-cost route descriptor."""

    provider: ProviderName
    model_id: str
    endpoint_url: str
    tier: str
    billing_verified_zero: bool
    requires_account_id: bool = False


VERIFIED_FREE_ROUTES: dict[ProviderName, FreeRouteSpec] = {
    "gemini": FreeRouteSpec(
        provider="gemini",
        model_id="gemini-2.5-flash",
        endpoint_url=(
            "https://generativelanguage.googleapis.com/v1beta/models/"
            "gemini-2.5-flash:generateContent"
        ),
        tier="free-tier",
        billing_verified_zero=True,
    ),
    "groq": FreeRouteSpec(
        provider="groq",
        model_id="llama-3.3-70b-versatile",
        endpoint_url="https://api.groq.com/openai/v1/chat/completions",
        tier="free-tier",
        billing_verified_zero=True,
    ),
    "openrouter": FreeRouteSpec(
        provider="openrouter",
        model_id="meta-llama/llama-3.3-70b-instruct:free",
        endpoint_url="https://openrouter.ai/api/v1/chat/completions",
        tier=":free-variant",
        billing_verified_zero=True,
    ),
    "cloudflare": FreeRouteSpec(
        provider="cloudflare",
        model_id="@cf/meta/llama-3.3-70b-instruct-fp8-fast",
        endpoint_url=(
            "https://api.cloudflare.com/client/v4/accounts/free-tier/ai/run/"
            "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
        ),
        tier="workers-ai-free-neurons",
        billing_verified_zero=True,
        requires_account_id=True,
    ),
}


class ZeroCostGuard:
    """Enforce fail-closed ₹0 free-only provider rules before any outbound request."""

    def assert_route_permitted(
        self,
        *,
        settings: GuardianSettings,
        provider: str,
        model_id: str | None = None,
        billing_verified_zero: bool = True,
    ) -> FreeRouteSpec:
        """Reject any paid, unknown, ambiguous, or unverified route."""
        if settings.paid_providers_allowed:
            raise PermissionDeniedError(
                "Paid providers are strictly prohibited by Guardian ₹0 policy.",
            )

        if provider not in VERIFIED_FREE_ROUTES:
            raise PermissionDeniedError(
                f"Provider '{provider}' is not an approved ₹0 free-only route.",
            )

        spec = VERIFIED_FREE_ROUTES[provider]
        target_model = model_id or spec.model_id

        if not billing_verified_zero or not spec.billing_verified_zero:
            raise PermissionDeniedError(
                f"Route '{provider}/{target_model}' failed zero-billing verification.",
            )

        if target_model != spec.model_id:
            raise PermissionDeniedError(
                f"Model '{target_model}' is not vetted as zero-cost on '{provider}'.",
            )

        if provider == "openrouter" and not target_model.endswith(":free"):
            raise PermissionDeniedError(
                "OpenRouter models without explicit ':free' suffix are forbidden.",
            )

        return spec
