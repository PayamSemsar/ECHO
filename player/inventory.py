"""Inventory and archive (documents) storage. Pure Python."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Inventory:
    items: dict[str, int] = field(default_factory=dict)
    documents: dict[str, bool] = field(default_factory=dict)  # id -> read
    flags: set[str] = field(default_factory=set)

    # ---- items ---------------------------------------------------------
    def add_item(self, item_id: str, count: int = 1) -> None:
        self.items[item_id] = int(self.items.get(item_id, 0)) + int(count)

    def remove_item(self, item_id: str, count: int = 1) -> bool:
        owned = int(self.items.get(item_id, 0))
        if owned < count:
            return False
        if owned == count:
            self.items.pop(item_id, None)
        else:
            self.items[item_id] = owned - count
        return True

    def has_item(self, item_id: str, count: int = 1) -> bool:
        return int(self.items.get(item_id, 0)) >= count

    def item_count(self, item_id: str) -> int:
        return int(self.items.get(item_id, 0))

    # ---- documents -----------------------------------------------------
    def add_document(self, doc_id: str, read: bool = False) -> bool:
        """Return True if this document is new."""
        if doc_id in self.documents:
            if read:
                self.documents[doc_id] = True
            return False
        self.documents[doc_id] = bool(read)
        return True

    def mark_document_read(self, doc_id: str) -> None:
        if doc_id in self.documents:
            self.documents[doc_id] = True

    def has_document(self, doc_id: str) -> bool:
        return doc_id in self.documents

    def read_count(self) -> int:
        return sum(1 for value in self.documents.values() if value)

    # ---- flags ---------------------------------------------------------
    def set_flag(self, flag: str) -> None:
        self.flags.add(flag)

    def has_flag(self, flag: str) -> bool:
        return flag in self.flags

    def clear_flag(self, flag: str) -> None:
        self.flags.discard(flag)

    # ---- persistence ---------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "items": {str(k): int(v) for k, v in self.items.items()},
            "documents": {str(k): bool(v) for k, v in self.documents.items()},
            "flags": sorted(self.flags),
        }

    @classmethod
    def from_dict(cls, data: dict | None) -> "Inventory":
        inv = cls()
        if not isinstance(data, dict):
            return inv
        items = data.get("items", {})
        if isinstance(items, dict):
            for key, value in items.items():
                try:
                    if int(value) > 0:
                        inv.items[str(key)] = int(value)
                except Exception:
                    continue
        docs = data.get("documents", {})
        if isinstance(docs, dict):
            for key, value in docs.items():
                inv.documents[str(key)] = bool(value)
        elif isinstance(docs, list):
            for key in docs:
                inv.documents[str(key)] = False
        flags = data.get("flags", [])
        if isinstance(flags, (list, tuple, set)):
            inv.flags = {str(f) for f in flags}
        return inv
