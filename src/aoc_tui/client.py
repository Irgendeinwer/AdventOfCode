from __future__ import annotations

import asyncio
import json
import os
import re
import time
from dataclasses import asdict, dataclass
from typing import Optional
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup
from markdownify import markdownify as md

from aoc_tui.storage import Workspace, atomic_write_text

AOC_BASE = "https://adventofcode.com"
DEFAULT_UA = (
    "aoc-tui-nix/0.2.0 (personal Advent of Code helper; "
    "set AOC_USER_AGENT with your contact info per AoC automation guidelines)"
)


@dataclass
class PuzzleData:
    year: int
    day: int
    title: str
    markdown: str
    sample: str
    part1_solved: bool
    part2_solved: bool
    part1_answer: Optional[str]
    part2_answer: Optional[str]
    parts_unlocked: int
    fetched_at: float
    session_fingerprint: str = "anon"

    def star_badge(self) -> str:
        if self.part2_solved:
            return "★★"
        if self.part1_solved:
            return "★☆"
        return "··"


def parse_puzzle_html(
    html: str,
    year: int,
    day: int,
    *,
    fetched_at: float | None = None,
    session_fingerprint: str = "anon",
) -> PuzzleData:
    soup = BeautifulSoup(html, "html.parser")
    articles = soup.find_all("article", class_="day-desc")

    title = f"Day {day}"
    if articles:
        h2 = articles[0].find("h2")
        if h2:
            raw_title = h2.get_text(" ", strip=True)
            title = raw_title.strip("- ").strip()

    # Extract sample from first <pre> block inside Part 1
    sample = ""
    if articles:
        first_pre = articles[0].find("pre")
        if first_pre:
            sample = first_pre.get_text().strip("\n")
    if not sample:
        any_pre = soup.find("pre")
        if any_pre:
            sample = any_pre.get_text().strip("\n")

    # Solved status & known answers from <p class="day-success">
    answers: list[str] = []
    for p in soup.find_all("p", class_="day-success"):
        code = p.find("code")
        if code:
            answers.append(code.get_text().strip())

    main_el = soup.find("main")
    main_text = main_el.get_text(" ") if main_el else soup.get_text(" ")
    both_complete = "Both parts of this puzzle are complete!" in main_text
    part1_solved = len(answers) >= 1 or len(articles) >= 2 or both_complete
    part2_solved = len(answers) >= 2 or both_complete

    part1_answer = answers[0] if len(answers) >= 1 else None
    part2_answer = answers[1] if len(answers) >= 2 else None

    day_url = f"{AOC_BASE}/{year}/day/{day}"
    md_sections: list[str] = []
    for idx, art in enumerate(articles, start=1):
        art_copy = BeautifulSoup(str(art), "html.parser")

        # Rewrite relative links to full adventofcode.com URLs
        for link in art_copy.find_all("a", href=True):
            href = str(link["href"])
            if not href.startswith("#"):
                link["href"] = urljoin(day_url, href)

        # Strip inner emphasis inside <code>/<pre> so markdownify keeps clean code spans/fences
        for code in art_copy.find_all("code"):
            raw_code = code.get_text()
            code.clear()
            code.append(raw_code)

        converted = md(str(art_copy), heading_style="ATX").strip()
        converted = re.sub(r"\n{3,}", "\n\n", converted)
        md_sections.append(converted)

        if idx == 1 and part1_answer:
            md_sections.append(f"> **Part 1 Accepted Answer:** `{part1_answer}`")
        if idx == 2 and part2_answer:
            md_sections.append(f"> **Part 2 Accepted Answer:** `{part2_answer}`")

    if not md_sections:
        markdown_text = f"# Day {day}\n\n_Puzzle content unavailable or not yet unlocked._"
    else:
        markdown_text = "\n\n---\n\n".join(md_sections)

    return PuzzleData(
        year=year,
        day=day,
        title=title,
        markdown=markdown_text,
        sample=sample,
        part1_solved=part1_solved,
        part2_solved=part2_solved,
        part1_answer=part1_answer,
        part2_answer=part2_answer,
        parts_unlocked=max(1, len(articles)),
        fetched_at=fetched_at if fetched_at is not None else time.time(),
        session_fingerprint=session_fingerprint,
    )


class AocClient:
    def __init__(self, workspace: Workspace) -> None:
        self.workspace = workspace
        self._lock = asyncio.Lock()
        self._http: httpx.AsyncClient | None = None
        self._last_request_ts = 0.0
        self._min_interval = 1.5
        self._puzzle_cooldown = 15.0

    def _headers(self) -> dict[str, str]:
        ua = os.environ.get("AOC_USER_AGENT", "").strip() or DEFAULT_UA
        return {"User-Agent": ua}

    def _cookies(self) -> dict[str, str]:
        session = self.workspace.get_session()
        return {"session": session} if session else {}

    async def aclose(self) -> None:
        if self._http is not None:
            await self._http.aclose()
            self._http = None

    async def _get_http(self) -> httpx.AsyncClient:
        if self._http is None or self._http.is_closed:
            self._http = httpx.AsyncClient(timeout=20.0, follow_redirects=True)
        return self._http

    async def _throttled_request(
        self,
        method: str,
        url: str,
        *,
        data: dict[str, str] | None = None,
    ) -> httpx.Response:
        async with self._lock:
            elapsed = time.monotonic() - self._last_request_ts
            if elapsed < self._min_interval:
                await asyncio.sleep(self._min_interval - elapsed)
            client = await self._get_http()
            resp = await client.request(
                method,
                url,
                headers=self._headers(),
                cookies=self._cookies(),
                data=data,
            )
            self._last_request_ts = time.monotonic()
            return resp

    def load_cached_puzzle(self, day: int) -> PuzzleData | None:
        html_path = self.workspace.cache_html_path(day)
        meta_path = self.workspace.cache_meta_path(day)
        if not html_path.exists():
            return None
        html = html_path.read_text(encoding="utf-8", errors="replace")
        fetched_at = html_path.stat().st_mtime
        fp = "anon"
        if meta_path.exists():
            try:
                raw = json.loads(meta_path.read_text(encoding="utf-8"))
                fetched_at = float(raw.get("fetched_at", fetched_at))
                fp = str(raw.get("session_fingerprint", "anon"))
            except Exception:
                pass
        return parse_puzzle_html(
            html,
            self.workspace.year,
            day,
            fetched_at=fetched_at,
            session_fingerprint=fp,
        )

    def needs_puzzle_refresh(self, day: int) -> bool:
        cached = self.load_cached_puzzle(day)
        if cached is None:
            return True
        current_fp = self.workspace.session_fingerprint()
        return cached.session_fingerprint != current_fp

    async def fetch_puzzle(
        self,
        day: int,
        *,
        force: bool = False,
        bypass_cooldown: bool = False,
    ) -> tuple[PuzzleData | None, str]:
        self.workspace.ensure_dirs()
        cached = self.load_cached_puzzle(day)
        current_fp = self.workspace.session_fingerprint()
        session_changed = cached is not None and cached.session_fingerprint != current_fp

        if cached is not None and not force and not session_changed:
            return cached, "cached"

        if cached is not None and force and not bypass_cooldown and not session_changed:
            since = time.time() - cached.fetched_at
            if since < self._puzzle_cooldown:
                wait_left = int(self._puzzle_cooldown - since) + 1
                return cached, f"Cooldown active ({wait_left}s) — using cached puzzle"

        url = f"{AOC_BASE}/{self.workspace.year}/day/{day}"
        try:
            resp = await self._throttled_request("GET", url)
        except Exception as exc:
            return cached, f"Network error fetching puzzle: {exc}"

        if resp.status_code == 404:
            return cached, f"Day {day} is not unlocked yet (HTTP 404)"
        if resp.status_code >= 400:
            return cached, f"HTTP {resp.status_code} fetching puzzle"

        html = resp.text
        now = time.time()
        atomic_write_text(self.workspace.cache_html_path(day), html)
        puzzle = parse_puzzle_html(
            html,
            self.workspace.year,
            day,
            fetched_at=now,
            session_fingerprint=current_fp,
        )
        atomic_write_text(
            self.workspace.cache_meta_path(day),
            json.dumps(asdict(puzzle), indent=2),
        )

        sample_path = self.workspace.sample_path(day)
        if puzzle.sample and not sample_path.exists():
            atomic_write_text(sample_path, puzzle.sample + "\n")

        return puzzle, "fetched"

    async def fetch_input(self, day: int, *, force: bool = False) -> tuple[bool, str]:
        self.workspace.ensure_dirs()
        inp_path = self.workspace.input_path(day)

        if inp_path.exists() and inp_path.stat().st_size > 0 and not force:
            return True, "cached"

        if not self.workspace.get_session():
            return False, "No AOC_SESSION configured (press [s] to set)"

        url = f"{AOC_BASE}/{self.workspace.year}/day/{day}/input"
        try:
            resp = await self._throttled_request("GET", url)
        except Exception as exc:
            return False, f"Network error fetching input: {exc}"

        if resp.status_code == 404:
            return False, f"Day {day} input not unlocked yet (HTTP 404)"
        if resp.status_code in (400, 401, 500) or "Please log in" in resp.text:
            return False, "Invalid or expired AOC_SESSION cookie (press [s] to update)"
        if resp.status_code >= 400:
            return False, f"HTTP {resp.status_code} fetching input"

        atomic_write_text(inp_path, resp.text)
        return True, "fetched"

    async def submit_answer(self, day: int, part: int, answer: str) -> tuple[bool, str]:
        ans = answer.strip()
        if not ans or ans in {"None", "TODO"}:
            return False, "Cannot submit empty or placeholder answer."

        if not self.workspace.get_session():
            return False, "No AOC_SESSION configured (press [s] to set)."

        subs = self.workspace.load_submissions(day)
        part_key = str(part)
        if ans in subs.get(part_key, {}):
            prev = subs[part_key][ans]
            return False, f"Already submitted '{ans}' for Part {part}: {prev}"

        url = f"{AOC_BASE}/{self.workspace.year}/day/{day}/answer"
        try:
            resp = await self._throttled_request(
                "POST",
                url,
                data={"level": part_key, "answer": ans},
            )
        except Exception as exc:
            return False, f"Network error submitting answer: {exc}"

        soup = BeautifulSoup(resp.text, "html.parser")
        article = soup.find("article")
        msg = article.get_text(" ", strip=True) if article else f"HTTP {resp.status_code}"
        msg_lower = msg.lower()

        if "too recently" in msg_lower:
            return False, msg

        if "already complete" in msg_lower or "solving the right level" in msg_lower:
            await self.fetch_puzzle(day, force=True, bypass_cooldown=True)
            return False, msg

        subs.setdefault(part_key, {})[ans] = msg
        self.workspace.save_submissions(day, subs)

        correct = "that's the right answer" in msg_lower
        if correct:
            await self.fetch_puzzle(day, force=True, bypass_cooldown=True)
        return correct, msg
