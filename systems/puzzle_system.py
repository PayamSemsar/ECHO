"""Terminal keypad and final-choice puzzle logic. Pure Python."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from story.endings import available_choices, truth_ready

ARCHIVE_CODE = "2009"
CORE_CODE_DISPLAY = "7-3-9-2"


class TerminalStatus(str, Enum):
    OFFLINE = "offline"
    LOCKED = "locked"
    UNLOCKED = "unlocked"


@dataclass
class ArchiveTerminal:
    """The archive terminal in the basement. It produces the override cipher."""

    powered: bool = False
    solved: bool = False
    entry: str = ""
    attempts: int = 0
    last_feedback: str = ""

    def status(self) -> TerminalStatus:
        if not self.powered:
            return TerminalStatus.OFFLINE
        if self.solved:
            return TerminalStatus.UNLOCKED
        return TerminalStatus.LOCKED

    def press_digit(self, digit: str) -> None:
        if self.status() != TerminalStatus.LOCKED:
            return
        if digit.isdigit() and len(self.entry) < 4:
            self.entry += digit

    def backspace(self) -> None:
        if self.status() == TerminalStatus.LOCKED and self.entry:
            self.entry = self.entry[:-1]

    def clear_entry(self) -> None:
        self.entry = ""

    def submit(self) -> str:
        """Submit the entered year. Returns 'ok', 'wrong', or 'ignored'."""
        if self.status() != TerminalStatus.LOCKED:
            return "ignored"
        self.attempts += 1
        if self.entry == ARCHIVE_CODE:
            self.solved = True
            self.last_feedback = "ok"
            return "ok"
        self.entry = ""
        self.last_feedback = "wrong"
        return "wrong"

    def to_dict(self) -> dict:
        return {
            "powered": self.powered,
            "solved": self.solved,
            "entry": self.entry,
            "attempts": self.attempts,
        }

    @classmethod
    def from_dict(cls, data: dict | None) -> "ArchiveTerminal":
        data = data if isinstance(data, dict) else {}
        try:
            attempts = max(0, int(data.get("attempts", 0)))
        except (TypeError, ValueError):
            attempts = 0
        entry = str(data.get("entry", ""))[:4]
        return cls(
            powered=bool(data.get("powered", False)),
            solved=bool(data.get("solved", False)),
            entry=entry if entry.isdigit() else "",
            attempts=attempts,
        )


@dataclass
class CoreTerminal:
    """Final choice logic. Choices are gated by truth documents."""

    chosen: str | None = None
    resolved_ending: str | None = None

    def choices(self, inventory) -> list[str]:
        if self.chosen is not None:
            return []
        return available_choices(inventory)

    def choose(self, choice: str, inventory) -> str | None:
        """Register a choice. Returns an event name or None when not allowed.

        Events: 'ending:merge' (immediate), 'opened:purge', 'opened:rewrite'.
        """
        if self.chosen is not None or choice not in self.choices(inventory):
            return None
        self.chosen = choice
        if choice == "merge":
            self.resolved_ending = "reflection"
            return "ending:merge"
        if choice == "purge":
            return "opened:purge"
        if choice == "rewrite":
            if not truth_ready(inventory):
                self.chosen = None
                return None
            return "opened:rewrite"
        return None

    def to_dict(self) -> dict:
        return {"chosen": self.chosen, "resolved_ending": self.resolved_ending}

    @classmethod
    def from_dict(cls, data: dict | None) -> "CoreTerminal":
        data = data if isinstance(data, dict) else {}
        chosen = data.get("chosen")
        if chosen not in ("purge", "merge", "rewrite"):
            chosen = None
        resolved = data.get("resolved_ending")
        if not isinstance(resolved, str):
            resolved = None
        return cls(chosen=chosen, resolved_ending=resolved)


def install_fuse(inventory, terminal: ArchiveTerminal) -> str:
    """Consume a fuse and power the archive circuit.

    Returns one of: 'installed', 'already', 'no_fuse'.
    """
    if terminal.powered:
        return "already"
    if not inventory.has_item("fuse"):
        return "no_fuse"
    inventory.remove_item("fuse", 1)
    terminal.powered = True
    terminal.last_feedback = "power"
    return "installed"
