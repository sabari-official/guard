"""Fail-closed ₹0 free-only provider router with automatic free failover."""

from __future__ import annotations

from dataclasses import dataclass

from guardian.ai.adapters.clients import (
    FreeProviderClient,
    HttpxFreeProviderClient,
    ProviderCompletion,
)
from guardian.ai.quotas.service import QuotaService
from guardian.ai.schemas import ProviderName, ProviderStatusItem
from guardian.ai.zero_cost_guard.guard import VERIFIED_FREE_ROUTES, FreeRouteSpec, ZeroCostGuard
from guardian.core.config import GuardianSettings
from guardian.core.exceptions import (
    PermissionDeniedError,
    ProviderUnavailableError,
    QuotaExhaustedError,
)
from guardian.infrastructure.encryption.credential_store import SecretStore

_DEFAULT_PRIORITY: tuple[ProviderName, ...] = ("gemini", "groq", "openrouter", "cloudflare")


@dataclass(frozen=True, slots=True)
class RoutedCompletion:
    """Result or queued status returned by FreeProviderRouter."""

    completion: ProviderCompletion | None
    queued_reason: str | None


class FreeProviderRouter:
    """Route structured AI calls across eligible ₹0 providers only."""

    def __init__(
        self,
        *,
        settings: GuardianSettings,
        secret_store: SecretStore,
        quota_service: QuotaService,
        client: FreeProviderClient | None = None,
        guard: ZeroCostGuard | None = None,
        priority_order: tuple[ProviderName, ...] = _DEFAULT_PRIORITY,
    ) -> None:
        self._settings = settings
        self._secrets = secret_store
        self._quotas = quota_service
        self._client = client or HttpxFreeProviderClient()
        self._guard = guard or ZeroCostGuard()
        self._priority = priority_order

    def get_provider_statuses(self) -> list[ProviderStatusItem]:
        """Inspect credential presence and zero-billing eligibility without reading keys."""
        items: list[ProviderStatusItem] = []
        for provider in self._priority:
            spec = VERIFIED_FREE_ROUTES[provider]
            has_cred = self._secrets.has_secret(provider)
            eligible = False
            reason = "No free-tier API key saved in Windows Credential Manager."

            if self._settings.paid_providers_allowed:
                reason = "Blocked by billing policy guard."
            elif has_cred:
                try:
                    self._guard.assert_route_permitted(
                        settings=self._settings,
                        provider=provider,
                        model_id=spec.model_id,
                        billing_verified_zero=spec.billing_verified_zero,
                    )
                    eligible = True
                    reason = "Verified ₹0 free-tier route ready."
                except PermissionDeniedError as exc:
                    reason = exc.message

            items.append(
                ProviderStatusItem(
                    provider=provider,
                    model_id=spec.model_id,
                    tier=spec.tier,
                    has_credential=has_cred,
                    billing_verified_zero=spec.billing_verified_zero,
                    eligible=eligible,
                    reason=reason,
                )
            )
        return items

    def complete_with_failover(
        self,
        *,
        project_id: str,
        incident_id: str | None,
        fingerprint: str,
        system_prompt: str,
        user_prompt: str,
    ) -> RoutedCompletion:
        """Attempt eligible verified free routes in order; queue cleanly if exhausted."""
        if not self._settings.ai_enabled:
            return RoutedCompletion(
                completion=None,
                queued_reason="Global AI is disabled (GUARDIAN_AI_ENABLED=False).",
            )

        if self._settings.paid_providers_allowed:
            raise PermissionDeniedError("Paid provider routes are permanently forbidden.")

        eligible_routes: list[tuple[FreeRouteSpec, str]] = []
        for provider in self._priority:
            api_key = self._secrets.get_secret(provider)
            if not api_key:
                continue
            spec = self._guard.assert_route_permitted(
                settings=self._settings,
                provider=provider,
            )
            eligible_routes.append((spec, api_key))

        if not eligible_routes:
            return RoutedCompletion(
                completion=None,
                queued_reason=(
                    "No eligible ₹0 free-tier provider key configured in Windows Credential "
                    "Manager. Task queued while deterministic monitoring continues."
                ),
            )

        errors: list[str] = []
        for spec, api_key in eligible_routes:
            try:
                completion = self._client.complete_structured(
                    route=spec,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    api_key=api_key,
                )
            except QuotaExhaustedError as exc:
                self._quotas.record_usage(
                    project_id=project_id,
                    incident_id=incident_id,
                    fingerprint=fingerprint,
                    provider_name=spec.provider,
                    model_id=spec.model_id,
                    outcome="quota_exhausted",
                    error_code=exc.code.value,
                )
                errors.append(f"{spec.provider}: quota exhausted")
                continue
            except ProviderUnavailableError as exc:
                self._quotas.record_usage(
                    project_id=project_id,
                    incident_id=incident_id,
                    fingerprint=fingerprint,
                    provider_name=spec.provider,
                    model_id=spec.model_id,
                    outcome="provider_unavailable",
                    error_code=exc.code.value,
                )
                errors.append(f"{spec.provider}: unavailable")
                continue

            self._quotas.record_usage(
                project_id=project_id,
                incident_id=incident_id,
                fingerprint=fingerprint,
                provider_name=spec.provider,
                model_id=spec.model_id,
                outcome="succeeded",
                prompt_tokens=completion.prompt_tokens,
                completion_tokens=completion.completion_tokens,
                latency_ms=completion.latency_ms,
            )
            return RoutedCompletion(completion=completion, queued_reason=None)

        return RoutedCompletion(
            completion=None,
            queued_reason=(
                "All eligible free providers unavailable or quota exhausted ("
                + "; ".join(errors)
                + "). Task queued cleanly without affecting deterministic monitoring."
            ),
        )
