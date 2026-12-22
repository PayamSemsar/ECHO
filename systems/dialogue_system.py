"""Queued subtitles with typewriter timing. Pure Python."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field


@dataclass
class DialogueLine:
    text: str
    speaker: str = ""
    duration: float | None = None
    style: str = "normal"  # normal, whisper, system, echo
    priority: int = 0  # higher priority jumps the queue

    def total_duration(self) -> float:
        if self.duration is not None:
            return max(0.8, float(self.duration))
        return max(2.6, 0.8 + len(self.text) * 0.055)


@dataclass
class _ActiveLine:
    line: DialogueLine
    elapsed: float = 0.0


class DialogueSystem:
    CHARS_PER_SECOND = 46.0

    def __init__(self, max_queue: int = 8) -> None:
        self.max_queue = max_queue
        self.queue: deque[DialogueLine] = deque()
        self.current: _ActiveLine | None = None
        self.history: list[DialogueLine] = []
        self._was_visible = False

    def clear(self) -> None:
        self.queue.clear()
        self.current = None
        self._was_visible = False

    def say(self, text: str, speaker: str = "", duration: float | None = None, style: str = "normal", priority: int = 0) -> DialogueLine:
        line = DialogueLine(text=text, speaker=speaker, duration=duration, style=style, priority=priority)
        if priority >= 2:
            # Urgent lines replace the current line and clear lower priority items.
            self.queue = deque(item for item in self.queue if item.priority >= priority)
            if self.current is not None and self.current.line.priority < priority:
                self.current = None
        if len(self.queue) >= self.max_queue:
            self.queue.popleft()
        self.queue.append(line)
        return line

    def say_many(self, lines, style: str = "normal", priority: int = 0) -> None:
        for entry in lines:
            if isinstance(entry, DialogueLine):
                self.queue.append(entry)
            elif isinstance(entry, (tuple, list)):
                speaker, text = (list(entry) + [""])[:2]
                self.say(str(text), speaker=str(speaker), style=style, priority=priority)
            else:
                self.say(str(entry), style=style, priority=priority)

    def update(self, dt: float) -> bool:
        """Advance timers. Return True when the displayed line changed."""
        changed = False
        if self.current is None and self.queue:
            self.current = _ActiveLine(self.queue.popleft())
            self.history.append(self.current.line)
            self.history = self.history[-40:]
            changed = True
        if self.current is not None:
            self.current.elapsed += max(0.0, dt)
            if self.current.elapsed >= self.current.line.total_duration():
                self.current = None
                changed = True
        if self.current is None and self.queue:
            self.current = _ActiveLine(self.queue.popleft())
            self.history.append(self.current.line)
            changed = True
        return changed

    def skip_or_finish(self) -> None:
        """Finish the current subtitle early (used by the interact key)."""
        if self.current is not None:
            self.current.elapsed = self.current.line.total_duration()

    @property
    def active(self) -> DialogueLine | None:
        return self.current.line if self.current else None

    def visible_text(self) -> tuple[str, str]:
        """Return (speaker, revealed text) with typewriter reveal."""
        if not self.current:
            return "", ""
        line = self.current.line
        chars = int(self.current.elapsed * self.CHARS_PER_SECOND)
        text = line.text[: max(1, chars)] if len(line.text) > 0 else ""
        if chars >= len(line.text):
            text = line.text
        return line.speaker, text
