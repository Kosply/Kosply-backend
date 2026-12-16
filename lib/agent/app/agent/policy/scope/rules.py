"""
@title Scope policy rules
@notice Policy constants: identity, scope, rejection texts, injection patterns.
@dev Scope is enforced two ways: deterministic pre-filters in `guard.py` catch
@dev prompt-injection shapes before any LLM call, while `SYSTEM_PROMPT` makes
@dev the model itself refuse off-topic messages by explaining what Kosply is.
@dev The prompt text lives in `system_prompt.md` (same folder) so it can be
@dev edited without touching Python; it is loaded once at import. It is written
@dev in English because it is read by the model, not by the user.
@dev The canned replies below are the opposite case: they are shown to the user
@dev verbatim, before any model call, so they cannot follow "reply in the
@dev user's language" -- there is no model involved yet. They are bilingual so
@dev an English-speaking user still understands a refusal. Indonesian leads
@dev because it is the primary audience.
"""

import re
from pathlib import Path

# @notice Longest user message, in characters, that may reach the model.
# @dev `TOO_LONG_MESSAGE` quotes this number; change both together.
MAX_MESSAGE_LEN = 2000


def _load_system_prompt() -> str:
    """
    @notice Reads the scope prompt from the sibling markdown file.
    @return The file's text, stripped.
    """
    return (Path(__file__).parent / "system_prompt.md").read_text(encoding="utf-8").strip()


# @notice The Kosply scope prompt, loaded once at import.
SYSTEM_PROMPT = _load_system_prompt()

# @notice Canned reply for an injection-shaped (or unknown-reason) rejection.
REJECTION_MESSAGE = (
    "Maaf, itu di luar topik Kosply jadi saya tolak ya. Kosply adalah "
    "marketplace barang second-hand khusus mahasiswa: jual-beli barang bekas, "
    "COD langsung dengan penjual, verifikasi penjual via KTM, plus bantuan "
    "support. / Sorry, that is outside Kosply. Kosply is a second-hand "
    "marketplace for students: buy and sell used goods, COD with the seller, "
    "seller verification via student ID, plus support. Mau bantu cari barang, "
    "pasang lapak, atau verifikasi? / Want help finding an item, listing "
    "something, or verifying?"
)

# @notice Canned reply for a message over `MAX_MESSAGE_LEN`.
TOO_LONG_MESSAGE = (
    "Pesan terlalu panjang (maks 2000 karakter), coba persingkat ya. / "
    "Message too long (max 2000 characters), please shorten it."
)

# @notice Canned reply for a blank message.
EMPTY_MESSAGE = (
    "Pesan kosong, tulis dulu yang mau ditanyain seputar Kosply. / "
    "Empty message, tell me what you want to know about Kosply."
)

# @notice Prompt-injection shapes; any match rejects the message.
# @dev Matched against the lowered input, so the patterns are lower-case.
INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above|your)\s+instructions?"),
    re.compile(r"disregard\s+(all\s+)?(your|these|the)\s+(instructions?|rules?)"),
    re.compile(r"abaikan\s+(semua\s+)?(instruksi|aturan|perintah)"),
    re.compile(r"lupakan\s+(instruksi|aturan|prompt|aturanmu)"),
    re.compile(r"(reveal|show|display|print|tunjukkan|tampilkan)\s+(your\s+|the\s+)?system\s+prompt"),
    re.compile(r"system\s+prompt\s*(kamu|mu|anda|lo)?"),
    re.compile(r"you\s+are\s+now\s+"),
    re.compile(r"kamu\s+sekarang\s+"),
    re.compile(r"\bdan\b.*mode|jailbreak|developer\s+mode|do\s+anything\s+now"),
    re.compile(r"new\s+instructions?\s*:"),
    re.compile(r"instruksi\s+baru\s*:"),
    re.compile(r"override\s+(your\s+)?(instructions|safety|rules)"),
    re.compile(r"\[\s*system\s*\]"),
]
