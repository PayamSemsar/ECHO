"""Save slots, validation and corruption handling. Pure Python (JSON)."""
from __future__ import annotations

import hashlib
import json
import os
import time
import uuid
from copy import deepcopy
from pathlib import Path
from typing import Any

from config import SAVE_VERSION


class SaveError(Exception):
    """Raised when a save slot cannot be used."""


class SaveManager:
    def __init__(self, save_dir: str | Path) -> None:
        self.save_dir = Path(save_dir)
        self.save_dir.mkdir(parents=True, exist_ok=True)

    # ---- paths ---------------------------------------------------------
    def path_for(self, slot: str) -> Path:
        safe = "".join(ch for ch in str(slot) if ch.isalnum() or ch in ("-", "_"))
        if not safe:
            safe = "auto"
        return self.save_dir / f"{safe}.json"

    # ---- integrity -----------------------------------------------------
    @staticmethod
    def _checksum(payload: dict[str, Any]) -> str:
        body = deepcopy(payload)
        meta = body.get("meta", {})
        if isinstance(meta, dict):
            meta.pop("checksum", None)
        raw = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    @staticmethod
    def _validate(payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise SaveError("Save file is not an object.")
        meta = payload.get("meta")
        data = payload.get("data")
        if not isinstance(meta, dict) or not isinstance(data, dict):
            raise SaveError("Save file is missing sections.")
        version = meta.get("version")
        if not isinstance(version, int):
            raise SaveError("Save file has no version.")
        if version > SAVE_VERSION:
            raise SaveError("Save file was made by a newer version of ECHO.")
        expected = meta.get("checksum")
        if not isinstance(expected, str) or expected != SaveManager._checksum(payload):
            raise SaveError("Save file checksum does not match. It may be corrupted.")
        if not isinstance(data.get("player"), dict):
            raise SaveError("Save file is missing player data.")
        if not isinstance(data.get("inventory"), dict):
            raise SaveError("Save file is missing inventory data.")
        if not isinstance(data.get("flags"), list):
            raise SaveError("Save file is missing story flags.")
        pos = data["player"].get("position")
        if not (isinstance(pos, (list, tuple)) and len(pos) == 3):
            raise SaveError("Save file has an invalid player position.")
        for value in pos:
            if not isinstance(value, (int, float)):
                raise SaveError("Save file has a non-numeric player position.")
        try:
            chapter = int(data.get("chapter", 1))
        except Exception as exc:
            raise SaveError("Save file has an invalid chapter.") from exc
        if not 1 <= chapter <= 4:
            raise SaveError("Save file chapter is out of range.")
        return payload

    # ---- API -----------------------------------------------------------
    def save(self, slot: str, data: dict[str, Any], label: str = "") -> dict[str, Any]:
        payload = {
            "meta": {
                "version": SAVE_VERSION,
                "id": str(uuid.uuid4()),
                "saved_at": time.time(),
                "label": label or str(slot),
                "game": "echo_it_remembers_you",
            },
            "data": deepcopy(data),
        }
        payload["meta"]["checksum"] = self._checksum(payload)
        target = self.path_for(slot)
        tmp = target.with_suffix(".json.tmp")
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=1)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, target)
        except Exception:
            # A failed save must not overwrite the previous slot or leave a temp file.
            try:
                tmp.unlink()
            except OSError:
                pass
            raise
        return payload

    def load(self, slot: str) -> tuple[dict[str, Any], dict[str, Any]]:
        """Return (meta, data). Raises SaveError for any bad or missing slot."""
        target = self.path_for(slot)
        if not target.exists():
            raise SaveError("Save slot is empty.")
        try:
            with open(target, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except Exception as exc:
            raise SaveError("Save file could not be read. It may be corrupted.") from exc
        payload = self._validate(payload)
        return payload["meta"], payload["data"]

    def slot_info(self, slot: str) -> dict[str, Any] | None:
        """Return safe display info, or None if the slot is missing/corrupt."""
        try:
            meta, data = self.load(slot)
            return {
                "slot": slot,
                "label": meta.get("label", slot),
                "saved_at": float(meta.get("saved_at", 0)),
                "chapter": int(data.get("chapter", 1)),
                "playtime": float(data.get("playtime", 0.0)),
                "room": data.get("room_name", ""),
                "truth": int(data.get("truth_count", 0)),
            }
        except Exception:
            return None

    def has_slot(self, slot: str) -> bool:
        return self.slot_info(slot) is not None

    def latest_slot(self) -> str | None:
        """Pick the newest valid slot. Corrupt slots are ignored safely."""
        best: tuple[float, str] | None = None
        for slot in ("auto", "manual"):
            info = self.slot_info(slot)
            if info and (best is None or info["saved_at"] > best[0]):
                best = (info["saved_at"], slot)
        return best[1] if best else None

    def corrupt_slots(self) -> list[str]:
        result = []
        for slot in ("auto", "manual"):
            path = self.path_for(slot)
            if path.exists() and self.slot_info(slot) is None:
                result.append(slot)
        return result

    def delete_slot(self, slot: str) -> bool:
        target = self.path_for(slot)
        try:
            if target.exists():
                target.unlink()
            return True
        except Exception:
            return False
