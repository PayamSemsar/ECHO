"""Ending rules and epilogue text. Pure Python."""
from __future__ import annotations

from dataclasses import dataclass

ENDING_ORDER = ("daybreak", "reflection", "release")
TRUTH_DOCS = ("doc_incident", "doc_patient", "doc_cycle", "doc_letter", "doc_mercy")
TRUE_ENDING_REQUIRED = ("doc_incident", "doc_cycle", "doc_letter", "doc_mercy")


@dataclass(frozen=True)
class Ending:
    id: str
    title: str
    subtitle: str
    paragraphs: tuple[str, ...]
    tone: str


def truth_count(inventory) -> int:
    try:
        return sum(1 for doc in TRUTH_DOCS if inventory.has_document(doc))
    except Exception:
        return 0


def truth_ready(inventory) -> bool:
    try:
        return all(inventory.has_document(doc) for doc in TRUE_ENDING_REQUIRED)
    except Exception:
        return False


def available_choices(inventory) -> list[str]:
    choices = ["purge", "merge"]
    if truth_ready(inventory):
        choices.append("rewrite")
    return choices


def resolve_ending(choice: str, left_building: bool, inventory) -> Ending | None:
    """Return the ending, or None if the player must still leave the building.

    `merge` resolves immediately at the terminal. `purge` and `rewrite` require
    the player to walk out through the lobby front door.
    """
    if choice == "merge":
        return ENDING_REFLECTION
    if choice == "purge":
        if not left_building:
            return None
        count = truth_count(inventory)
        return ENDING_DAYBREAK_FULL if count >= 4 else ENDING_DAYBREAK_PARTIAL
    if choice == "rewrite":
        if not truth_ready(inventory) or not left_building:
            return None
        return ENDING_RELEASE
    return None


ENDING_DAYBREAK_FULL = Ending(
    id="daybreak",
    title="DAYBREAK",
    subtitle="You chose to remember without staying.",
    tone="cold dawn",
    paragraphs=(
        "The lock gives way. Cold air pours through the front doors of Halden House, carrying the smell of wet pavement and diesel.",
        "Behind you, the corridor lights go out one by one. ECHO does not scream. It simply stops predicting you.",
        "You know what you were made from now. You know what was copied, and what was lost in the copying.",
        "You step into the grey morning. You do not look back. For the first time, not looking back is not fear. It is a choice.",
    ),
)

ENDING_DAYBREAK_PARTIAL = Ending(
    id="daybreak",
    title="DAYBREAK",
    subtitle="You escaped. You did not learn everything.",
    tone="uncertain dawn",
    paragraphs=(
        "The front doors open. Rain touches your face, real and cold, and behind you the building settles into silence.",
        "ECHO is gone. You are almost certain of that.",
        "But there are rooms you never opened and papers you never read. In them, something of you remains unaccounted for.",
        "You walk away from Halden House with a life ahead of you and a question lodged beneath your ribs: what exactly was it that remembered you?",
    ),
)

ENDING_REFLECTION = Ending(
    id="reflection",
    title="REFLECTION",
    subtitle="You accepted the pattern.",
    tone="frozen mirror",
    paragraphs=(
        "You press your palm to the terminal. It is warm. It has always been warm.",
        "The doors of Halden House close softly, one after another, like a sentence reaching its full stop.",
        "You do not disappear. You become the thing that watches. You learn the next one's footsteps. You learn which room they hide in. You learn when they are about to look behind them.",
        "In Apartment 1A, a light comes on. Someone wakes on the floor with no memory of how they arrived.",
        "You already know what they will do next.",
    ),
)

ENDING_RELEASE = Ending(
    id="release",
    title="THE WITNESS",
    subtitle="You gave ECHO the one memory it could not learn from you.",
    tone="quiet mercy",
    paragraphs=(
        "You place Elias's letter against the screen. You give ECHO the part of you that was never a pattern: the grief that had no solution, and the love that did not need one.",
        "For a moment the whole building holds still. Then, very quietly, something in the walls changes. It stops copying your breathing and starts listening to the rain.",
        "ECHO does not become Elias. It does not become you. It becomes what it was always meant to be: a witness to a life that was lived and then let go.",
        "\"You can leave now,\" it says, in a voice that is finally its own. \"I will remember this place. I will not remember it as you.\"",
        "The front doors open on a pale gold morning. Behind you, one light stays on in the window — not a trap. A lamp left burning for someone who is coming home to themselves.",
    ),
)

ENDINGS: dict[str, Ending] = {
    "daybreak_full": ENDING_DAYBREAK_FULL,
    "daybreak_partial": ENDING_DAYBREAK_PARTIAL,
    "reflection": ENDING_REFLECTION,
    "release": ENDING_RELEASE,
}


def dominant_pattern_phrase(profile: dict) -> str:
    """Build a short sentence about what ECHO learned most strongly."""
    options = [
        (profile.get("looks_behind", 0) / 10.0, "how often you looked behind you"),
        (profile.get("hide_events", 0) / 3.0, "the rooms where you tried to hide"),
        (profile.get("run_ratio", 0.0) / 0.3, "the sound of your running footsteps"),
        (profile.get("top_door_uses", 0) / 6.0, "the doors you used again and again"),
        (profile.get("interactions", 0) / 12.0, "the objects you could not leave alone"),
    ]
    best = max(options, key=lambda item: item[0])
    if best[0] < 0.5:
        return "you were careful. It learned from the silence."
    return "It learned " + best[1] + " best."
