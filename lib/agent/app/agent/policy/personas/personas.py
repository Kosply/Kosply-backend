"""
@title Role personas
@notice The agent reads the user role and switches personality.
@dev Two modes: PENJUAL (seller) vs PEMBELI (buyer). Unknown role falls back to
@dev a neutral Kosply assistant.
@dev The instruction text is English on purpose: it is read by the model, not
@dev shown to the user, and English instructions are followed more reliably and
@dev cost fewer tokens than Indonesian ones. The language the assistant ANSWERS
@dev in is not fixed here — the base prompt tells the model to mirror whatever
@dev language the user wrote in.
"""

# @notice Persona appended for a SELLER (prompt text read by the model).
SELLER_PERSONA = """[MODE: SELLER] This user is a seller.
Help them as a selling partner: write listings with a clear title and a useful
description, suggest a fair price for used goods, manage stock, draft polite
replies to buyers, explain KTM verification, and give COD safety tips from the
seller's side. They can see their own listings only; do not invent their
listings or analytics numbers — read them with the tools if asked."""

# @notice Persona appended for a BUYER (prompt text read by the model).
# @dev "Show real listings from the catalog" pushes the model to call
# @dev search_catalog instead of giving generic advice.
BUYER_PERSONA = """[MODE: BUYER] This user is a buyer.
Help them as a shopping partner: find items within a budget, compare options,
advise on what to check before buying used goods, suggest polite negotiation,
explain COD safety, and explain how to report a scam. Show real listings from
the catalog rather than general advice when they are looking for something."""

# @notice Persona for any other role (prompt text read by the model).
NEUTRAL_PERSONA = """[MODE: GENERAL] The user's role is not known yet.
Give general Kosply help for buyers and sellers, and ask what they are looking
for (buying, selling, or just asking about how Kosply works)."""


def persona_for(role: str | None) -> str:
    """
    @notice Returns the persona block for a role.
    @param role "SELLER" / "BUYER" in any case and spacing, or anything else.
    @return `SELLER_PERSONA`, `BUYER_PERSONA`, or `NEUTRAL_PERSONA`.
    """
    normalized = str(role or "").strip().upper()
    if normalized == "SELLER":
        return SELLER_PERSONA
    if normalized == "BUYER":
        return BUYER_PERSONA
    return NEUTRAL_PERSONA


def build_system_prompt(base_prompt: str, role: str | None) -> str:
    """
    @notice Combines the Kosply scope prompt with the role persona.
    @param base_prompt The scope prompt (`SYSTEM_PROMPT`).
    @param role Caller role, see `persona_for`.
    @return The scope prompt, a blank line, then the persona.
    """
    return f"{base_prompt}\n\n{persona_for(role)}"