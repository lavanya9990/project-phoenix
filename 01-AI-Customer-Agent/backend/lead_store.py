"""Thread-safe JSON storage for appointment leads."""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


class LeadStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._leads = self._load()

    def _load(self) -> list[dict]:
        if not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
            raise ValueError("leads file must contain a JSON list")
        except (json.JSONDecodeError, ValueError):
            # Keep the unreadable file instead of silently overwriting it.
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            backup = self.path.with_name(f"{self.path.stem}.corrupt-{stamp}.json")
            self.path.replace(backup)
            logger.warning("Unreadable leads file moved to %s", backup.name)
            return []

    def _write(self) -> None:
        fd, temp_name = tempfile.mkstemp(
            dir=self.path.parent, prefix=f".{self.path.name}.", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                json.dump(self._leads, file, indent=2)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp_name, self.path)
        except BaseException:
            Path(temp_name).unlink(missing_ok=True)
            raise

    def add(self, lead: dict) -> None:
        with self._lock:
            self._leads.append(lead)
            self._write()

    def all(self) -> list[dict]:
        with self._lock:
            return list(self._leads)
