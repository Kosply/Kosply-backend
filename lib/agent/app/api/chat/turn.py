"""
@title Chat-turn shaping
@notice Turn logic shared by the JSON route and the SSE route: precheck,
@notice graph branch, graph input and the card in the response.
@dev Photos travel beside the text message. The 4000-character message cap
@dev applies to the caption only.
"""

from langchain_core.messages import HumanMessage

from app.agent.listing.card import listing_message_content
from app.agent.policy import check_user_message
from app.api.chat.schemas import ChatRequest


def precheck(req: ChatRequest):
    """
    @notice Return a rejection verdict, or None when the turn may run.
    @dev A photo turn and a price/stock turn may omit the caption. A chatbot
    @dev turn still needs text, and a caption is still screened for injection.
    @param req The validated turn.
    @return The failing `Verdict` from `check_user_message`, or None.
    """
    text = req.message or ""
    completing = req.price is not None and req.stock is not None
    if not text.strip() and (req.image_urls or completing):
        return None
    verdict = check_user_message(text)
    if verdict.allowed:
        return None
    return verdict


def listing_mode_of(req: ChatRequest) -> str:
    """
    @notice Select the graph branch for this turn.
    @dev A listing-card turn still wins when photos arrive without
    @dev `see_photos`. `see_photos` keeps the chatbot and only attaches the
    @dev pictures, so a seller can ask the assistant to look at the item and
    @dev talk.
    @param req The validated turn.
    @return "photos", "price" (price and stock both sent) or "chat".
    """
    if req.image_urls and not req.see_photos:
        return "photos"
    if req.price is not None and req.stock is not None:
        return "price"
    return "chat"


def graph_input(req: ChatRequest) -> dict:
    """
    @notice State delta for one invoke.
    @dev Mode is always set, so a prior turn's mode cannot stick on the thread.
    @dev `messages` is appended to the stored history (add_messages reducer).
    @dev The pictures ride on the human message on a photo turn and on a
    @dev `see_photos` chat turn; state `image_urls` is filled on a photo turn
    @dev only. A price/stock turn with no text sends "Harga dan stok.".
    @param req The validated turn.
    @return Partial `AgentState` for `graph.ainvoke` / `graph.astream`.
    """
    mode = listing_mode_of(req)
    text = (req.message or "").strip()
    # Chat vision stays on the agent node. The listing node is the only reader
    # of state image_urls, so those stay empty here and the pictures ride on
    # the human message instead.
    see = bool(req.image_urls) and (mode == "photos" or req.see_photos)
    if see:
        human = HumanMessage(content=listing_message_content(text, req.image_urls))
    else:
        human = HumanMessage(content=text or "Harga dan stok.")
    return {
        "messages": [human],
        "user_id": req.user_id,
        "user_role": req.role,
        "ui_state": req.ui_state or {},
        "image_urls": list(req.image_urls) if mode == "photos" else [],
        "listing_price": req.price,
        "listing_stock": req.stock,
        "listing_mode": mode,
    }


def listing_from_result(mode: str, result: dict) -> dict | None:
    """
    @notice Return the card only for the turn that produced it.
    @dev A later chatbot turn on the same thread must not echo the stored card.
    @param mode This turn's `listing_mode_of`.
    @param result Final state of the graph run.
    @return The card (it must have a `title`), or None.
    """
    if mode not in ("photos", "price"):
        return None
    card = result.get("listing_card") if isinstance(result, dict) else None
    if not isinstance(card, dict) or not card.get("title"):
        return None
    return card
