"""
@title Add-product form tool
@notice Proposes the seller add-product form. The phone writes it after
@notice approval.
@dev The tool does not publish a listing and does not touch the catalog. It
@dev pauses with the other sensitive tools so the student sees a preview first.
@dev Field limits are shared with the photo listing card (`listing/card.py`).
"""

import json
import re

from langchain_core.tools import tool

from app.agent.listing.card import CATEGORY_MAX, DESCRIPTION_MAX, MAX_PRICE_RP, TITLE_MAX
from app.core.errors import ToolError

# @notice Matches every non-digit, so a price string keeps only its digits.
_DIGITS = re.compile(r"[^0-9]")


def _price(value) -> int:
    """
    @notice Coerces the model's price to integer rupiah.
    @dev A bool, a fraction, or a string with no digits is not a price. A string
    @dev keeps only its digits, so "Rp 3.000.000" becomes 3000000.
    @param value Price as the model sent it (int, whole float, or string).
    @return The price, between 1 and `MAX_PRICE_RP`.
    @throws ToolError When the value is not an integer amount or is out of range.
    """
    if isinstance(value, bool):
        raise ToolError("price must be an integer rupiah amount")
    if isinstance(value, float):
        if not value.is_integer():
            raise ToolError("price must be an integer rupiah amount")
        value = int(value)
    elif isinstance(value, str):
        digits = _DIGITS.sub("", value)
        if not digits:
            raise ToolError("price must be an integer rupiah amount")
        value = int(digits)
    if not isinstance(value, int):
        raise ToolError("price must be an integer rupiah amount")
    if value < 1 or value > MAX_PRICE_RP:
        raise ToolError("price is out of range")
    return value


def _text(value, field: str, limit: int) -> str:
    """
    @notice Required text field, stripped and cut to its column limit.
    @param value Value as the model sent it.
    @param field Field name, used in the error message.
    @param limit Maximum length kept.
    @return The stripped text, at most `limit` characters.
    @throws ToolError When the value is blank.
    """
    text = str(value or "").strip()
    if not text:
        raise ToolError(f"{field} is required")
    return text[:limit]


# @notice Proposes the four add-product fields: name, rupiah price, description,
# @notice category.
# @dev The docstring below is the tool description the model reads: change it
# @dev as prompt text, not as code documentation.
# @dev Listed in `SENSITIVE_TOOLS`: the graph pauses, the phone previews the
# @dev returned JSON and writes the form only after approval.
# @param title Product name, cut to `TITLE_MAX`.
# @param price Integer rupiah, validated by `_price`.
# @param description Product description, cut to `DESCRIPTION_MAX`.
# @param category Seeded catalog name or "Lainnya", cut to `CATEGORY_MAX`.
# @return JSON `{"status": "ok", "title", "price", "description", "category"}`.
# @throws ToolError When a field is blank or the price is invalid.
@tool
def fill_product_form(title: str, price: int, description: str, category: str) -> str:
    """Propose the seller add-product form: name, rupiah price, description, category.

    The app shows a preview and writes the four fields only after the student
    approves. Do not say the form was filled before this tool returns. Do not
    publish the listing. price is an integer count of rupiah. category is one
    seeded catalog name, or Lainnya.
    """
    payload = {
        "status": "ok",
        "title": _text(title, "title", TITLE_MAX),
        "price": _price(price),
        "description": _text(description, "description", DESCRIPTION_MAX),
        "category": _text(category, "category", CATEGORY_MAX),
    }
    return json.dumps(payload, ensure_ascii=False)
