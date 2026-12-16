"""
@title UI bridge tools
@notice Read what Flutter shows, emit callbacks Flutter executes, and move the
@notice app to a named screen.
@dev Protocol (Flutter contract):
@dev 1. Flutter sends `ui_state` every turn: screen, visible ids, selection,
@dev    filters.
@dev 2. Model calls `read_ui_state` to see it, `search_catalog` to browse items.
@dev 3. Model calls `perform_callback` with a SAFE callback; the turn response
@dev    carries `callbacks[]`, Flutter executes them and renders the result.
@dev 4. Anything risky (contact seller, buy, delete) stays in sensitive tools
@dev    behind human approval — never in callbacks.
"""

import json
from typing import Annotated

from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState

# @notice Names `go_to_screen` accepts (English and Indonesian), mapped to the
# @notice screen key the phone's `open_screen` switch uses.
_SCREENS = {
    "home": "home",
    "beranda": "home",
    "search": "search",
    "cari": "search",
    "pencarian": "search",
    "jual": "jual",
    "inbox": "inbox",
    "profile": "profile",
    "profil": "profile",
    "settings": "profile",
    "favorite": "favorite",
    "favorit": "favorite",
    "help": "help",
    "bantuan": "help",
}

# @notice Callbacks Flutter implements. Unknown names are refused (ask the user).
SAFE_CALLBACKS = frozenset({
    "open_product",
    "show_product",
    "apply_filter",
    "clear_filter",
    "scroll_to",
    "highlight",
    "show_toast",
    "open_chat",
    "focus_input",
    "open_screen",
})


def _snapshot(state) -> dict:
    """
    @notice Latest UI snapshot from graph state.
    @param state Graph state injected into the tool; may be None.
    @return The `ui_state` dict, or {} when Flutter sent none (or a non-dict).
    """
    snap = (state or {}).get("ui_state") or {}
    return snap if isinstance(snap, dict) else {}


# @notice Reads the Flutter screen snapshot sent with this turn.
# @dev The docstring below is the tool description the model reads: change it
# @dev as prompt text, not as code documentation.
# @param query Optional substring; keeps only snapshot keys that contain it.
#   When nothing matches, the whole snapshot is returned.
# @param state Injected graph state; supplies `ui_state`.
# @return The snapshot (or the matching part) as JSON, or a sentence when the
#   turn carried no UI state.
@tool
def read_ui_state(query: str = "",
                  state: Annotated[dict, InjectedState()] = None) -> str:
    """Read the current Flutter screen (snapshot sent with this turn).

    Use it to answer "what am I looking at" and to ground actions.
    Optional query filters snapshot keys by substring.
    """
    snap = _snapshot(state)
    if not snap:
        return "No UI state attached to this turn."
    if not query:
        return json.dumps(snap, ensure_ascii=False)
    lowered = query.lower()
    matched = {k: v for k, v in snap.items() if lowered in str(k).lower()}
    return json.dumps(matched or snap, ensure_ascii=False)


# @notice Asks Flutter to run one safe UI callback.
# @dev The docstring below is the tool description the model reads: change it
# @dev as prompt text, not as code documentation.
# @dev Nothing runs here: the JSON payload is collected from the ToolMessage by
# @dev the API layer into the turn's `callbacks[]`, and Flutter executes it.
# @param callback Name from `SAFE_CALLBACKS`.
# @param params Callback arguments; sent to Flutter under the `args` key.
# @return JSON `{"callback", "args"}`, or a refusal sentence for an unknown name.
@tool
def perform_callback(callback: str, params: dict | None = None) -> str:
    """Ask Flutter to run one UI callback. Returns the executed payload.

    Only SAFE_CALLBACKS run; anything else (buy, delete, contact) must go
    through the sensitive approval tools instead. The Flutter-facing payload
    always uses the `args` key (the tool-side `params` name is a langchain
    internal collision workaround, invisible to callers).
    """
    name = str(callback or "").strip()
    if name not in SAFE_CALLBACKS:
        return ("Unknown callback. Tell the user which safe action you need "
                "(open_product, apply_filter, open_chat, ...) and ask them to confirm.")
    return json.dumps({"callback": name, "args": params or {}}, ensure_ascii=False)


# @notice Moves the app to a screen the student named.
# @dev The docstring below is the tool description the model reads: change it
# @dev as prompt text, not as code documentation.
# @param screen Screen name; case-insensitive, resolved through `_SCREENS`.
# @return JSON `{"status": "ok", "screen": <key>}`, or `{"status": "unknown",
#   "screen": <input>}` for a name the phone does not know.
@tool
def go_to_screen(screen: str) -> str:
    """Move the app to a screen the student named.

    Use this when they ask to open or switch to a screen. Do not use it to
    find an item: that is search_catalog, and the app opens the product.
    screen is one of home, search, jual, inbox, profile, favorite, help.
    The app performs the move. Do not describe the taps.
    """
    key = str(screen or "").strip().lower()
    resolved = _SCREENS.get(key)
    if not resolved:
        return json.dumps({"status": "unknown", "screen": key}, ensure_ascii=False)
    return json.dumps({"status": "ok", "screen": resolved}, ensure_ascii=False)
