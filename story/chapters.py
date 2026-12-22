"""Four-chapter progression and objective text. Pure Python."""
from __future__ import annotations

from dataclasses import dataclass

BASEMENT_ROOMS = {"underpass", "vault", "archive", "boiler", "core"}


@dataclass(frozen=True)
class ChapterInfo:
    number: int
    title: str
    tagline: str
    intro_lines: tuple[str, ...]
    echo_line: str


CHAPTERS: dict[int, ChapterInfo] = {
    1: ChapterInfo(
        1,
        "AWAKENING",
        "You do not remember arriving.",
        (
            "Cold air. The smell of dust and rain.",
            "You are in Apartment 1A. You do not remember coming here.",
            "Find a way out.",
        ),
        "",
    ),
    2: ChapterInfo(
        2,
        "OBSERVATION",
        "The building is paying attention.",
        (
            "The corridor is longer than it should be.",
            "Somewhere above and behind the walls, something adjusts to your presence.",
            "Halden House is watching.",
        ),
        "I see you.",
    ),
    3: ChapterInfo(
        3,
        "REFLECTION",
        "It moves the way you move.",
        (
            "The air grows heavier below the stairs.",
            "It is no longer only watching. It is learning the shape of your habits.",
            "What you repeat, it remembers.",
        ),
        "You always come back this way.",
    ),
    4: ChapterInfo(
        4,
        "THE TRUTH",
        "It remembers you because it was built from you.",
        (
            "The core is warm. The walls hum like a held breath.",
            "Every door you chose, every room you hid in, every time you looked back.",
            "It knows you because you taught it who you are.",
        ),
        "Now you understand what I am.",
    ),
}


class ChapterManager:
    """Tracks the current chapter and handles one-way story transitions."""

    def __init__(self) -> None:
        self.chapter: int = 1

    def reset(self) -> None:
        self.chapter = 1

    def info(self) -> ChapterInfo:
        return CHAPTERS[self.chapter]

    def set_chapter(self, chapter: int) -> bool:
        chapter = int(chapter)
        if chapter in CHAPTERS:
            self.chapter = chapter
            return True
        return False

    def check_transition(self, event: str, room_id: str, layer: int = 0) -> int | None:
        """Return the new chapter number if a boundary was crossed, else None."""
        if self.chapter == 1 and event == "enter_room" and room_id == "corridor":
            self.chapter = 2
            return 2
        if self.chapter == 2 and event == "enter_room" and (room_id in BASEMENT_ROOMS or layer == 1):
            self.chapter = 3
            return 3
        if self.chapter == 3 and event == "enter_room" and room_id == "core":
            self.chapter = 4
            return 4
        return None


def objective_for(chapter: int, flags: set[str], inventory) -> dict[str, str]:
    """Objective shown in the top-left HUD. `inventory` needs has_item()."""
    flags = flags or set()
    if chapter <= 1:
        return {
            "title": "LEAVE APARTMENT 1A",
            "text": "Find something to light the dark. Open the apartment door.",
            "hint": "The front door is on the north wall.",
        }
    if chapter == 2:
        if "office_unlocked" in flags:
            return {
                "title": "FIND THE STAIRS DOWN",
                "text": "The manager's office is open. Search it, then find the stairs to the basement.",
                "hint": "The stairwell is at the east end of the corridor. A red lamp marks it.",
            }
        if not _has(inventory, "office_key"):
            return {
                "title": "HALDEN HOUSE",
                "text": "Search the ground floor. Find out who brought you here.",
                "hint": "The common room and laundry are unlocked. A brass key opens the manager's office.",
            }
        return {
            "title": "HALDEN HOUSE",
            "text": "Open the manager's office. Then find the stairs down.",
            "hint": "The office is on the north side of the corridor. The stairwell is at the east end.",
        }
    if chapter == 3:
        if not _has(inventory, "fuse") and "power_restored" not in flags:
            return {
                "title": "RESTORE THE ARCHIVE",
                "text": "Find a fuse for the electrical panel in the north-east ground-floor room.",
                "hint": "Check the laundry room.",
            }
        if "power_restored" not in flags:
            return {
                "title": "RESTORE THE ARCHIVE",
                "text": "Install the fuse in the electrical panel.",
                "hint": "The electrical room is at the east end of the corridor, north side.",
            }
        if not _has(inventory, "core_override") and "archive_unlocked" not in flags:
            return {
                "title": "RESTORE THE ARCHIVE",
                "text": "Use the archive terminal in the basement. Recover the override cipher.",
                "hint": "The archive is south of the basement corridor. The terminal needs a four-digit year.",
            }
        if "core_unlocked" not in flags:
            return {
                "title": "ENTER ECHO CORE",
                "text": "Open the steel door at the east end of the basement corridor.",
                "hint": "The override cipher should satisfy the core lock.",
            }
        return {
            "title": "ENTER ECHO CORE",
            "text": "Go through the steel door. Find out what ECHO is.",
            "hint": "",
        }
    # Chapter 4
    choice = _flag_value(flags, "final_choice")
    if choice in ("purge", "release"):
        return {
            "title": "LEAVE HALDEN HOUSE",
            "text": "The front entrance in the lobby is open. Leave before the building changes its mind.",
            "hint": "",
        }
    return {
        "title": "THE TRUTH",
        "text": "Use the ECHO Core terminal. Decide what ECHO becomes.",
        "hint": "Read every document you found. Some choices require the whole truth.",
    }


def _has(inventory, item_id: str) -> bool:
    try:
        return bool(inventory.has_item(item_id))
    except Exception:
        return False


def _flag_value(flags: set[str], prefix: str) -> str | None:
    for flag in flags:
        if flag.startswith(prefix + ":"):
            return flag.split(":", 1)[1]
    return None
