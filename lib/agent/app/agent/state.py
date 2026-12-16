"""
@title Agent state
@notice LangGraph `MessagesState` plus the Kosply fields one turn carries.
@dev Uses `MessagesState` (reference: langgraph.graph.message) so message
@dev history gets the `add_messages` reducer for free — this is what makes
@dev resume work together with the checkpointer.
"""

from langgraph.graph import MessagesState


class AgentState(MessagesState, total=False):
    """
    @notice State carried through the graph for one conversation thread.
    @dev `total=False`: every key besides `messages` is optional for callers.
    @dev The checkpointer stores it per `thread_id` (= conversation id), which
    @dev is how the agent remembers earlier turns of the same thread.
    """

    # @dev Authenticated user; tools send as / read for this id, never one the
    # @dev model wrote.
    user_id: str
    # @dev "BUYER" / "SELLER" / other; selects the persona.
    user_role: str
    # @dev Flutter screen snapshot of this turn, read by `read_ui_state`.
    ui_state: dict
    # @dev "chat" keeps the existing agent. "photos" fills one listing card.
    # @dev "price" writes the user's price and stock onto that card.
    listing_mode: str
    # @dev Side photo URLs of a "photos" turn; cleared once the card is built.
    image_urls: list
    # @dev User-typed rupiah price and stock of a "price" turn.
    listing_price: int
    listing_stock: int
    # @dev The card the last photo / price turn produced.
    listing_card: dict
