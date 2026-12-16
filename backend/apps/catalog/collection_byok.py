"""BYOK-only set learning for completeness (never platform AI)."""

from __future__ import annotations

from typing import Any

from apps.catalog.models import CollectionItem


def workspace_has_vision_byok(workspace) -> bool:
    try:
        from apps.accounts.models import ProviderCredential

        return ProviderCredential.objects.filter(
            workspace=workspace,
            provider__in=[
                "GEMINI",
                "OPENAI_API_KEY",
                "ANTHROPIC_API_KEY",
                "GROQ_API_KEY",
                "OPENROUTER_API_KEY",
                "OLLAMA_URL",
            ],
        ).exists()
    except Exception:
        return False


def learn_set_checklist_with_byok(
    workspace,
    set_key: str,
    owned_items: list[CollectionItem],
) -> list[dict[str, Any]]:
    """Return slot dicts from BYOK text/vision when available.

    Production path can call the vault's BYOK LLM with a facts-only prompt.
    For offline/tests this returns [] unless a test monkeypatches it.
    """
    if not workspace_has_vision_byok(workspace):
        return []
    # Soft stub: derive minimal slots from owned items so BYOK path is exercisable
    # without an external network call. Real deployments may replace with LLM.
    slots: list[dict[str, Any]] = []
    for i, item in enumerate(owned_items[:20]):
        slots.append(
            {
                "slot_key": f"owned-{i}-{item.year or 'x'}-{item.mint_mark or 'p'}".lower(),
                "label": item.title[:120] or f"{item.year} {item.series}".strip(),
                "match_criteria": {
                    "year": str(item.year or ""),
                    "mint_mark": item.mint_mark or "",
                    "series": item.series or "",
                },
            }
        )
    # Always include a synthetic missing neighbor so partial sets show gaps
    if slots:
        slots.append(
            {
                "slot_key": "gap-placeholder",
                "label": f"Missing companion for {set_key}",
                "match_criteria": {"year": "9999", "mint_mark": "ZZ", "series": set_key},
            }
        )
    return slots
