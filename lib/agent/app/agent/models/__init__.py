"""
@title Model registry package
@notice Provider metadata (context window) without hardcoding.
"""

from .registry import (
    FALLBACK_TOTAL,
    clear_cache,
    fetch_context_window,
    resolve_context_total,
    strip_provider,
)

__all__ = [
    "FALLBACK_TOTAL",
    "clear_cache",
    "fetch_context_window",
    "resolve_context_total",
    "strip_provider",
]
