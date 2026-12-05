from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Advent of Code unlocks at 00:00 EST (UTC-5) every December day
AOC_EST = timezone(timedelta(hours=-5))


def atomic_write_text(path: Path, content: str, *, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        if mode is not None:
            os.chmod(tmp_name, mode)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


@dataclass
class Workspace:
    root: Path
    year: int

    @property
    def total_days(self) -> int:
        # AoC switched from 25 days to 12 days starting in 2025
        return 12 if self.year >= 2025 else 25

    def ensure_dirs(self) -> None:
        (self.root / "solutions" / str(self.year)).mkdir(parents=True, exist_ok=True)
        (self.root / "inputs" / str(self.year)).mkdir(parents=True, exist_ok=True)
        (self.root / ".aoc_cache" / str(self.year)).mkdir(parents=True, exist_ok=True)

    def solution_path(self, day: int) -> Path:
        return self.root / "solutions" / str(self.year) / f"day{day:02d}.py"

    def extra_test_path(self, day: int) -> Path:
        return self.root / "tests" / str(self.year) / f"test_day{day:02d}.py"

    def input_path(self, day: int) -> Path:
        return self.root / "inputs" / str(self.year) / f"day{day:02d}.txt"

    def sample_path(self, day: int) -> Path:
        return self.root / "inputs" / str(self.year) / f"day{day:02d}.sample.txt"

    def cache_html_path(self, day: int) -> Path:
        return self.root / ".aoc_cache" / str(self.year) / f"day{day:02d}.html"

    def cache_meta_path(self, day: int) -> Path:
        return self.root / ".aoc_cache" / str(self.year) / f"day{day:02d}.json"

    def submissions_path(self, day: int) -> Path:
        return self.root / ".aoc_cache" / str(self.year) / f"day{day:02d}.submissions.json"

    def unlocked_days(self, now: datetime | None = None) -> list[int]:
        current = now.astimezone(AOC_EST) if now is not None else datetime.now(AOC_EST)
        if self.year < current.year:
            return list(range(1, self.total_days + 1))
        if self.year > current.year or current.month < 12:
            return []
        max_day = min(self.total_days, current.day)
        return list(range(1, max_day + 1))

    def is_unlocked(self, day: int, now: datetime | None = None) -> bool:
        return day in self.unlocked_days(now=now)

    def time_until_unlock(self, day: int, now: datetime | None = None) -> timedelta | None:
        if day < 1 or day > self.total_days:
            return None
        current = now.astimezone(AOC_EST) if now is not None else datetime.now(AOC_EST)
        unlock_dt = datetime(self.year, 12, day, 0, 0, 0, tzinfo=AOC_EST)
        if current >= unlock_dt:
            return None
        return unlock_dt - current

    def get_session(self) -> str | None:
        env_val = _clean_session(os.environ.get("AOC_SESSION", ""))
        if env_val:
            return env_val

        dotenv = self.root / ".env"
        if dotenv.exists():
            for line in dotenv.read_text(encoding="utf-8", errors="ignore").splitlines():
                parsed = _parse_env_line(line)
                if parsed is not None:
                    key, val = parsed
                    if key in {"AOC_SESSION", "SESSION", "session"}:
                        cleaned = _clean_session(val)
                        if cleaned:
                            return cleaned

        for candidate in (
            self.root / ".aoc_session",
            Path.home() / ".config" / "aoc" / "session",
        ):
            if candidate.exists():
                cleaned = _clean_session(candidate.read_text(encoding="utf-8", errors="ignore"))
                if cleaned:
                    return cleaned

        return None

    def session_fingerprint(self) -> str:
        session = self.get_session()
        if not session:
            return "anon"
        return hashlib.sha256(session.encode("utf-8")).hexdigest()[:12]

    def save_session(self, token: str) -> Path:
        cleaned = _clean_session(token)
        if not cleaned:
            raise ValueError("Session token is empty or contains invalid whitespace/characters.")
        target = self.root / ".aoc_session"
        atomic_write_text(target, cleaned + "\n", mode=0o600)
        return target

    def load_submissions(self, day: int) -> dict[str, dict[str, str]]:
        p = self.submissions_path(day)
        if not p.exists():
            return {"1": {}, "2": {}}
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {
                    "1": dict(data.get("1", {})) if isinstance(data.get("1"), dict) else {},
                    "2": dict(data.get("2", {})) if isinstance(data.get("2"), dict) else {},
                }
        except Exception:
            pass
        return {"1": {}, "2": {}}

    def save_submissions(self, day: int, data: dict[str, Any]) -> None:
        self.ensure_dirs()
        atomic_write_text(self.submissions_path(day), json.dumps(data, indent=2))


def _parse_env_line(raw: str) -> tuple[str, str] | None:
    line = raw.strip()
    if not line or line.startswith("#") or "=" not in line:
        return None
    if line.startswith(("export ", "export\t")):
        line = line[len("export"):].strip()
    key, val = line.split("=", 1)
    key = key.strip()
    val = val.strip()
    if val and val[0] in {'"', "'"}:
        quote = val[0]
        end_idx = val.find(quote, 1)
        val = val[1:end_idx] if end_idx != -1 else val[1:]
    else:
        val = re.split(r"\s+#", val, maxsplit=1)[0].strip()
        if val.startswith("#"):
            val = ""
    return key, val


def _clean_session(raw: str) -> str:
    val = raw.strip().strip('"').strip("'")
    if val.lower().startswith("cookie:"):
        val = val[len("cookie:"):].strip()
    if val.startswith("session="):
        val = val[len("session="):]
    val = val.strip()
    if not val or any(ch.isspace() or ord(ch) < 32 for ch in val):
        return ""
    return val
