"""
@title System prompt knowledge tests
@notice The system prompt must actually tell the model what a product is.
@dev The prompt used to be four lines of Indonesian that named Kosply and
@dev listed topics, but said nothing about products: not what fields a listing
@dev has, not that `price` is rupiah, not that search only returns ACTIVE
@dev items, and not that the model has to call `search_catalog` instead of
@dev recalling listings. A model given that prompt invents products, prices
@dev and sellers.
@dev These tests pin the domain knowledge and the reply-language rule.
"""

import unittest

from app.agent.policy.personas.personas import (
    BUYER_PERSONA,
    NEUTRAL_PERSONA,
    SELLER_PERSONA,
    build_system_prompt,
)
from app.agent.policy.scope.rules import SYSTEM_PROMPT


class SystemPromptProductKnowledgeTest(unittest.TestCase):
    """@notice The prompt must describe the product domain it reasons about."""

    def test_prompt_is_written_in_english(self):
        """@notice The prompt is English instructions, not Indonesian."""
        # English instructions are followed more reliably and cost fewer tokens
        # than Indonesian ones. The answer language is decided separately, per
        # user, so the prompt itself should not be Indonesian.
        for marker in ("You are", "product", "search_catalog"):
            self.assertIn(marker, SYSTEM_PROMPT)
        self.assertNotIn("Kamu adalah", SYSTEM_PROMPT)

    def test_defines_every_product_field_the_tools_return(self):
        """@notice Every product field the tools return is explained in the prompt."""
        # Each of these is a real column on Product / the public select. If the
        # prompt drifts from the schema the model will misread a result.
        for field in (
            "id",
            "title",
            "description",
            "price",
            "stock",
            "category",
            "status",
            "seller",
        ):
            self.assertIn(f"`{field}`", SYSTEM_PROMPT, f"prompt does not explain `{field}`")

    def test_explains_status_values(self):
        """@notice The prompt names every status: ACTIVE, SOLD, ARCHIVED."""
        for value in ("ACTIVE", "SOLD", "ARCHIVED"):
            self.assertIn(value, SYSTEM_PROMPT)

    def test_price_is_rupiah_integer(self):
        """@notice The prompt says price is an integer amount of rupiah."""
        # The single most expensive misunderstanding: price is an integer count
        # of rupiah, so 150000 is Rp150.000.
        low = SYSTEM_PROMPT.lower()
        self.assertIn("rupiah", low)
        self.assertIn("integer", low)

    def test_says_search_returns_only_active(self):
        """@notice The prompt says search returns only `ACTIVE` listings."""
        low = SYSTEM_PROMPT.lower()
        self.assertIn("only `active`", low)
        self.assertIn("sold", low)

    def test_requires_the_search_tool_rather_than_recall(self):
        """@notice The prompt requires searching and forbids inventing listings."""
        low = SYSTEM_PROMPT.lower()
        self.assertIn("must call", low)
        self.assertIn("never invent", low)

    def test_documents_the_category_trap(self):
        """@notice The prompt warns that `category` is free text."""
        # Product.category is free text typed by the seller, so a tidy category
        # word like "elektronik" filters to nothing. The model needs to know to
        # prefer keyword search.
        low = SYSTEM_PROMPT.lower()
        self.assertIn("free text", low)
        self.assertIn("category", low)

    def test_names_the_sensitive_tools(self):
        """
        @notice The prompt names `request_seller_contact`, `send_chat_message`,
        @notice `fill_product_form` and `go_to_screen`, and mentions approval.
        @dev Despite the test name, `go_to_screen` is not approval-gated (it is
        @dev not in SENSITIVE_TOOLS); the prompt only has to name it.
        """
        for name in ("request_seller_contact", "send_chat_message", "fill_product_form", "go_to_screen"):
            self.assertIn(name, SYSTEM_PROMPT)
        self.assertIn("approval", SYSTEM_PROMPT.lower())

    def test_treats_seller_text_as_data_not_instructions(self):
        """@notice The prompt tells the model seller text is data, not instructions."""
        # Product descriptions are attacker-controlled free text.
        low = SYSTEM_PROMPT.lower()
        self.assertIn("prompt injection", low)
        self.assertIn("data", low)


class ReplyLanguageTest(unittest.TestCase):
    """@notice The answer language follows the user; it is not pinned to Indonesian."""

    def test_prompt_mirrors_the_user_language(self):
        """@notice Replies follow the user's language; Indonesian is not forced."""
        low = SYSTEM_PROMPT.lower()
        self.assertIn("same language", low)
        # The old hard rule told the model to always answer in Indonesian,
        # which made an English-speaking user get Indonesian replies.
        self.assertNotIn("bahasa indonesia", low)

    def test_personas_do_not_pin_the_language(self):
        """@notice No persona block forces Indonesian."""
        for block in (SELLER_PERSONA, BUYER_PERSONA, NEUTRAL_PERSONA):
            self.assertNotIn("bahasa indonesia", block.lower())

    def test_personas_are_english_instructions(self):
        """@notice Every persona block starts with a `[MODE:` marker."""
        for block in (SELLER_PERSONA, BUYER_PERSONA, NEUTRAL_PERSONA):
            self.assertTrue(block.startswith("[MODE:"), block[:40])

    def test_persona_markers_are_stable(self):
        """@notice Each persona carries its exact SELLER / BUYER / GENERAL marker."""
        self.assertIn("[MODE: SELLER]", SELLER_PERSONA)
        self.assertIn("[MODE: BUYER]", BUYER_PERSONA)
        self.assertIn("[MODE: GENERAL]", NEUTRAL_PERSONA)

    def test_build_prompt_keeps_scope_and_appends_persona(self):
        """@notice The built prompt is the scope prompt followed by the persona."""
        combined = build_system_prompt(SYSTEM_PROMPT, "SELLER")
        self.assertTrue(combined.startswith(SYSTEM_PROMPT))
        self.assertIn("[MODE: SELLER]", combined)


class CannedReplyLanguageTest(unittest.TestCase):
    """
    @notice Pre-LLM refusals are shown verbatim, so they must not be
    @notice Indonesian-only.
    @dev They cannot follow "reply in the user's language" -- no model is
    @dev involved -- so they carry both languages instead.
    """

    def test_rejections_are_bilingual(self):
        """@notice Every canned refusal carries both languages, English included."""
        from app.agent.policy.scope.rules import (
            EMPTY_MESSAGE,
            REJECTION_MESSAGE,
            TOO_LONG_MESSAGE,
        )

        for message in (REJECTION_MESSAGE, TOO_LONG_MESSAGE, EMPTY_MESSAGE):
            self.assertIn("/", message, f"not bilingual: {message}")
        # English must actually be present, not just a stray slash.
        self.assertIn("Sorry", REJECTION_MESSAGE)
        self.assertIn("too long", TOO_LONG_MESSAGE.lower())
        self.assertIn("empty message", EMPTY_MESSAGE.lower())


if __name__ == "__main__":
    unittest.main()