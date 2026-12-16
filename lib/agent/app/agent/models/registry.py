"""
@title Model registry helpers
@notice Provider metadata without hardcoding.
@dev Reads the OpenAI-compatible `/v1/models` endpoint so the agent learns real
@dev model facts (context window today; pricing later) instead of config
@dev guesses. Results are cached per model id for the process lifetime.
"""

import httpx

# @notice Context window, in tokens, assumed when neither env nor provider
# @notice gives one.
FALLBACK_TOTAL = 32000

# @dev Model id -> resolved window, kept for the process lifetime.
_cache: dict = {}


def strip_provider(model_ref: str) -> str:
    """
    @notice Drops the client prefix (`openai:foo` -> `foo`) for provider lookup.
    @param model_ref `init_chat_model` id, with or without a provider prefix.
    @return The bare model id.
    """
    ref = str(model_ref or "")
    return ref.split(":", 1)[1] if ":" in ref else ref


def fetch_context_window(model_id: str, *, base_url: str, api_key: str,
                         timeout_s: float = 10.0) -> int | None:
    """
    @notice Asks the provider for one model's context window.
    @dev Reads `context_length`, then `capabilities.contextWindow`, from the
    @dev matching `/v1/models` entry. Any HTTP or parse failure means unknown.
    @param model_id Bare model id (see `strip_provider`).
    @param base_url Provider base URL; `/v1/models` is appended.
    @param api_key Bearer token for the provider.
    @param timeout_s Request timeout in seconds.
    @return The window in tokens, or None when unknown.
    """
    try:
        resp = httpx.get(f"{base_url.rstrip('/')}/v1/models",
                         headers={"Authorization": f"Bearer {api_key}"},
                         timeout=timeout_s)
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        return None
    items = data.get("data", []) if isinstance(data, dict) else []
    for item in items:
        if not isinstance(item, dict) or item.get("id") != model_id:
            continue
        for candidate in (item.get("context_length"),
                          (item.get("capabilities") or {}).get("contextWindow")):
            try:
                total = int(candidate)
            except (TypeError, ValueError):
                continue
            if total > 0:
                return total
    return None


def resolve_context_total(model_ref: str, *, explicit: int,
                          base_url: str, api_key: str) -> int:
    """
    @notice Total window tokens: explicit env wins, else provider, else fallback.
    @dev Without `base_url` the provider is not asked. The provider answer (or
    @dev the fallback) is cached per bare model id.
    @param model_ref Model id, prefix allowed.
    @param explicit Window from the environment; used when > 0.
    @param base_url Provider base URL.
    @param api_key Provider key.
    @return The context window in tokens.
    """
    if explicit and explicit > 0:
        return explicit
    key = strip_provider(model_ref)
    if key not in _cache:
        found = fetch_context_window(
            key, base_url=base_url or "", api_key=api_key or "") if base_url else None
        _cache[key] = found or FALLBACK_TOTAL
    return _cache[key]


def clear_cache() -> None:
    """@notice Drops cached lookups (tests only)."""
    _cache.clear()
