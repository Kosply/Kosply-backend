"""
@title Chat endpoint schemas
@notice Request turns, approvals, and answers with callbacks.
@dev Every field is bounded. The previous version accepted a 1 MB
@dev `conversation_id`, a 100 KB `role` and an arbitrarily deep `ui_state`;
@dev the body cap was then header-based and trivially bypassed, so a single
@dev caller could pin megabytes per turn in the checkpointer and drive
@dev unbounded rows.
"""

from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator, model_validator

from app.agent.listing.card import INT4_MAX, MAX_IMAGES, MAX_PRICE_RP

# @notice Longest accepted id (`conversation_id`, `user_id`).
# @dev `conversation_id` is used as a SQL primary key (`ai_conversations.id`,
# @dev `thread_id`) and as a URL path segment, so it is a cuid/uuid in practice.
ID_MAX = 64
# @notice Allowed id characters: letters, digits, `_` and `-`.
ID_PATTERN = r"^[A-Za-z0-9_-]+$"
# @notice Longest accepted message (the caption on a photo turn), in characters.
MESSAGE_MAX = 4000
# @notice Largest accepted `ui_state`, measured as the length of its `repr`.
UI_STATE_MAX_CHARS = 8000
# @notice Longest accepted photo URL.
# @dev Same ceiling as `assertSafeUrl` on the server. A photo is a URL the phone
# @dev already uploaded, not the bytes, so it never rides inside `message`.
IMAGE_URL_MAX = 2048


class ChatRequest(BaseModel):
    """
    @notice Send one user message (starts or resumes a session by id).
    @dev A turn is a chatbot turn, a photo turn (`image_urls`) or a price/stock
    @dev turn (`price` + `stock`); see `turn.listing_mode_of`. Only a chatbot
    @dev turn requires `message`. `ui_state` is size-checked by
    @dev `check_ui_state`, which the routes call; it is not a validator.
    """

    conversation_id: str = Field(
        ...,
        max_length=ID_MAX,
        pattern=ID_PATTERN,
        description="Resume key; reuse the same id to continue a session (maps to ai_conversations.id).",
    )
    # @dev Thread owner. The server sends it from the JWT, never from the client.
    user_id: str = Field(..., max_length=ID_MAX, pattern=ID_PATTERN)
    role: str = Field(
        default="UNKNOWN",
        max_length=32,
        pattern=r"^[A-Z_]+$",
        description="Caller role for the persona (BUYER / SELLER); the server sends it from the JWT.",
    )
    # @dev The user's text. On a photo or price/stock turn it is an optional caption.
    message: str = Field(default="", max_length=MESSAGE_MAX)
    ui_state: dict | None = Field(
        default=None,
        description="Flutter screen snapshot (screen, visible ids, selection, filters).",
    )
    # @dev Side photos of one item. The phone sends `imageUrls` (the products
    # @dev column) after it uploads. Capped at 8; a 9th is dropped.
    image_urls: list[str] = Field(default_factory=list)
    # @dev When true, photos stay on the chatbot turn so the model can see them
    # @dev and still call tools. Absent means the old listing-card branch.
    see_photos: bool = False
    price: int | None = Field(
        default=None,
        description="User-supplied rupiah price. The model never fills this.",
    )
    stock: int | None = Field(
        default=None,
        description="User-supplied quantity. Stored as products.stock.",
    )

    @field_validator("image_urls", mode="before")
    @classmethod
    def _image_urls_are_a_list(cls, value):
        """
        @notice Reject a lone string. Absent means no photos.
        @param value Raw `image_urls`, before type validation.
        @return The list unchanged, or `[]` for None.
        @throws ValueError When `image_urls` is not a list.
        """
        if value is None:
            return []
        if not isinstance(value, list):
            raise ValueError("image_urls must be an array")
        return value

    @field_validator("image_urls")
    @classmethod
    def _image_urls_are_uploaded(cls, value: list[str]) -> list[str]:
        """
        @notice Accept http(s) URLs only, then apply the 8-photo card cap.
        @dev Entries past `MAX_IMAGES` are dropped without being validated.
        @param value The URL strings.
        @return The stripped URLs, at most `MAX_IMAGES` of them.
        @throws ValueError On a non-string entry, an entry longer than
          `IMAGE_URL_MAX`, or a URL that is not http(s) with a host.
        """
        checked: list[str] = []
        for item in value:
            # The card stores at most 8. A 9th photo is ignored, not validated.
            if len(checked) >= MAX_IMAGES:
                break
            if not isinstance(item, str):
                raise ValueError("image_urls must be http(s) URLs")
            url = item.strip()
            if len(url) > IMAGE_URL_MAX:
                raise ValueError("image_urls entry is too long")
            parsed = urlsplit(url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                raise ValueError("image_urls must be http(s) URLs")
            checked.append(url)
        return checked

    @field_validator("price", mode="before")
    @classmethod
    def _price_is_rupiah(cls, value):
        """
        @notice Integer rupiah. Bool and float are not a price.
        @param value Raw `price`; None or "" means not sent.
        @return The price (0..`MAX_PRICE_RP`), or None.
        @throws ValueError When it is not an integer or is out of range.
        """
        return _optional_int(value, "price", 0, MAX_PRICE_RP)

    @field_validator("stock", mode="before")
    @classmethod
    def _stock_is_quantity(cls, value):
        """
        @notice Integer quantity. This is products.stock, not a new column.
        @param value Raw `stock`; None or "" means not sent.
        @return The quantity (0..`INT4_MAX`), or None.
        @throws ValueError When it is not an integer or is out of range.
        """
        return _optional_int(value, "stock", 0, INT4_MAX)

    @model_validator(mode="before")
    @classmethod
    def _image_urls_from_product_column(cls, data):
        """
        @notice Accept the product column name `imageUrls` as well as `image_urls`.
        @dev `image_urls` wins when both are sent. The input is copied, not
        @dev mutated.
        @param data Raw request body.
        @return The body with `imageUrls` renamed to `image_urls`.
        """
        if isinstance(data, dict) and "imageUrls" in data and "image_urls" not in data:
            data = dict(data)
            data["image_urls"] = data.pop("imageUrls")
        return data

    @model_validator(mode="after")
    def _chat_needs_text(self):
        """
        @notice A chatbot turn still needs text. Photos or price+stock may omit it.
        @return The validated request.
        @throws ValueError "message is required" on an empty chatbot turn.
        """
        completing = self.price is not None and self.stock is not None
        if not self.image_urls and not completing and not self.message.strip():
            raise ValueError("message is required")
        return self

    def check_ui_state(self) -> None:
        """
        @notice Reject an oversized or pathologically deep `ui_state`.
        @dev The snapshot is written into checkpointed state on every turn, so an
        @dev unbounded one is re-serialised into a new checkpoint each time.
        @dev Measured as `len(repr(ui_state))` against `UI_STATE_MAX_CHARS`,
        @dev which also bounds the nesting depth.
        @throws ValueError "ui_state is too large". No handler maps it, so it
          surfaces as a 500; the server caps `ui_state` before proxying.
        """
        if self.ui_state is None:
            return
        if len(repr(self.ui_state)) > UI_STATE_MAX_CHARS:
            raise ValueError("ui_state is too large")


def _optional_int(value, field: str, lo: int, hi: int):
    """
    @notice Parse an optional user integer. Empty means the user did not send it.
    @dev Accepts an int or a digit string. Bool, float and any other string
    @dev are refused.
    @param value Raw value; None or "" means not sent.
    @param field Field name used in the error message.
    @param lo Smallest allowed value (inclusive).
    @param hi Largest allowed value (inclusive).
    @return The integer, or None when not sent.
    @throws ValueError When it is not an integer or is outside `lo..hi`.
    """
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise ValueError(f"{field} must be an integer")
    if isinstance(value, float) or not isinstance(value, int):
        if isinstance(value, str) and value.strip().lstrip("-").isdigit():
            value = int(value.strip())
        else:
            raise ValueError(f"{field} must be an integer")
    if value < lo or value > hi:
        raise ValueError(f"{field} is out of range")
    return value


class ResumeRequest(BaseModel):
    """
    @notice Answer a pending human-in-the-loop approval.
    @dev Ids are bounded exactly like `ChatRequest`'s.
    """

    conversation_id: str = Field(..., max_length=ID_MAX, pattern=ID_PATTERN)
    user_id: str = Field(..., max_length=ID_MAX, pattern=ID_PATTERN)
    approve: bool = Field(..., description="True = run the pending tool, False = reject it.")


class ChatResponse(BaseModel):
    """@notice Final assistant answer for one turn, plus UI callbacks to execute."""

    conversation_id: str
    answer: str
    callbacks: list = Field(
        default_factory=list,
        description="Ordered {callback, args} payloads from perform_callback for Flutter.",
    )
    listing: dict | None = Field(
        default=None,
        description="Product card from a photo listing turn. Absent on a chatbot turn.",
    )


class WaitResponse(BaseModel):
    """
    @notice Approval-wait outcome: resolved as soon as the approval clears, or
    @notice timeout with leftovers.
    @dev `answer` is empty unless `status` is `resolved`.
    """

    conversation_id: str
    status: str = Field(description="resolved | timeout | noop (nothing pending).")
    answer: str = ""
    remainingS: int = Field(default=0, description="Seconds left of the requested budget.")
