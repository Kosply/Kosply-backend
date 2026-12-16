"""
@title Catalog tools
@notice Read-only search over the second-hand catalog and one-product detail.
@dev They call the Kosply server's internal HTTP API — never the database
@dev directly (monorepo `lib/` rule). The server only returns ACTIVE listings.
@dev Results go back to the model as `str(dict)`, a Python repr;
@dev `navigation.py` parses that to open a product on the phone.
"""

from langchain_core.tools import tool

from app.core.errors import ToolError
from app.core.http import server_get

# @notice Ceiling on returned rows.
# @dev The model has to read every field of every item, so a wide page is mostly
# @dev context the user cannot use.
MAX_RESULTS = 30


def _matches_category(item: dict, category: str) -> bool:
    """
    @notice Whether a listing's category matches the one the model asked for.
    @dev Substring match, not equality. `Product.category` is free text typed by
    @dev the seller ("laptop", "Laptop", "notebook", or blank), so an exact
    @dev comparison meant any category the model reasoned its way to --
    @dev "elektronik", "alat elektronik" -- matched nothing and the tool
    @dev reported an empty catalog. Substring matching in both directions
    @dev catches the seller's own wording as well as a broader category word.
    @param item One catalog row from the server.
    @param category Category the model passed to `search_catalog`.
    @return True when either lower-cased value contains the other; False when
      either is blank.
    """
    actual = str(item.get("category") or "").strip().lower()
    wanted = category.strip().lower()
    if not actual or not wanted:
        return False
    return wanted in actual or actual in wanted


# @notice Searches the second-hand catalog by keyword, optionally capped by
# @notice price and category.
# @dev The docstring below is the tool description the model reads: change it
# @dev as prompt text, not as code documentation.
# @dev The server returns at most `MAX_RESULTS` rows matching `query`;
# @dev `max_price` and `category` are applied here, after the response.
# @param query Short keyword, e.g. "laptop" (partial match on title/description).
# @param max_price Budget in rupiah; rows priced above it are dropped.
# @param category Seller-typed category, matched by `_matches_category`.
# @return `str({"status": "ok", "query", "count", "items"})`.
# @throws ToolError When the server call fails or answers with an error status.
@tool
def search_catalog(query: str, max_price: int | None = None, category: str | None = None) -> str:
    """Search the second-hand catalog by keyword, optionally capped by price/category.

    Use it for anything about what is actually for sale -- the catalog changes
    constantly and is not something you remember, so always call this rather
    than recalling listings. Prefer a short, common `query`: matching is partial
    against the title and description, so "laptop" finds "ASUS X441" but the full
    spec string will not.
    """
    try:
        resp = server_get(
            "/api/internal/products/search",
            params={"q": query, "limit": MAX_RESULTS},
        )
        resp.raise_for_status()
    except Exception as exc:
        raise ToolError(f"catalog search failed: {exc}") from exc
    data = resp.json() if isinstance(resp.json(), dict) else {}
    items = data.get("items", []) if isinstance(data.get("items"), list) else []
    if max_price is not None:
        items = [i for i in items
                 if isinstance(i.get("price"), (int, float)) and i["price"] <= max_price]
    if category:
        items = [i for i in items if _matches_category(i, category)]
    # Only ACTIVE listings come back from the server, so the model should never
    # have to reason about availability. Say so explicitly anyway, rather than
    # letting an empty list read as "Kosply has nothing".
    return str({"status": "ok", "query": query, "count": len(items), "items": items})


# @notice Gets one product (description, price, stock, status, location,
# @notice seller) by its id.
# @dev The docstring below is the tool description the model reads: change it
# @dev as prompt text, not as code documentation.
# @param product_id The `id` from a `search_catalog` result.
# @return `str()` of the server's JSON response.
# @throws ToolError When `product_id` is blank, or the server call fails.
@tool
def get_product_detail(product_id: str) -> str:
    """Get one product (description, price, stock, status, location, seller) by its id.

    Use the `id` returned by `search_catalog` verbatim. Do not invent one.
    """
    if not str(product_id or "").strip():
        raise ToolError("product_id is required; call search_catalog first")
    try:
        resp = server_get(f"/api/internal/products/{product_id}")
        resp.raise_for_status()
    except Exception as exc:
        raise ToolError(f"product detail failed: {exc}") from exc
    return str(resp.json())