"""
@title Agent tool registry
@notice Everything the graph may call, plus which calls need user approval.
@dev `graph.py` binds `TOOLS` to the model and runs them in its ToolNode;
@dev `human_approval` checks every tool call against `SENSITIVE_TOOLS`.
"""

from .catalog.catalog import get_product_detail, search_catalog
from .chat.chat import read_conversation, send_chat_message
from .contact.contact import request_seller_contact
from .listing.form import fill_product_form
from .roles.roles import get_user_role
from .ui.ui import go_to_screen, perform_callback, read_ui_state

# @notice Every tool the model may call, bound to the LLM with `bind_tools`.
# @dev Order is the order of the schemas sent to the model.
TOOLS = [search_catalog, get_product_detail, request_seller_contact,
         get_user_role, read_ui_state, perform_callback, go_to_screen,
         read_conversation, send_chat_message, fill_product_form]

# @notice Tools that pause for user approval (`interrupt`) before they run.
# @dev Read-only tools are not listed, so a catalog search never pauses.
# @dev fill_product_form does not write the server. It pauses so the phone can
# @dev preview the form and write it only after the student approves.
SENSITIVE_TOOLS = {
    "request_seller_contact",
    "send_chat_message",
    "fill_product_form",
}

__all__ = [
    "SENSITIVE_TOOLS",
    "TOOLS",
    "get_product_detail",
    "get_user_role",
    "perform_callback",
    "read_conversation",
    "read_ui_state",
    "request_seller_contact",
    "search_catalog",
    "send_chat_message",
]
