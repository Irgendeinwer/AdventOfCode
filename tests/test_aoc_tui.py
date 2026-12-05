import asyncio
from datetime import UTC, datetime
from pathlib import Path

from rich.syntax import PygmentsSyntaxTheme, Syntax
from textual.color import Color
from textual.widgets import Button

from aoc_tui.app import AocApp
from aoc_tui.client import parse_puzzle_html
from aoc_tui.runner import ensure_solution_file, format_sample_literal, run_solution
from aoc_tui.storage import AOC_EST, Workspace
from aoc_tui.theme import BG0, BG_DIM, GRUVBOX_MATERIAL_MIX_MEDIUM, GruvboxMaterialMixStyle


def test_workspace_days_and_unlock_dates(tmp_path: Path) -> None:
    ws_2026 = Workspace(root=tmp_path, year=2026)
    ws_2024 = Workspace(root=tmp_path, year=2024)
    assert ws_2026.total_days == 12
    assert ws_2024.total_days == 25

    dec5 = datetime(2026, 12, 5, 15, 0, tzinfo=AOC_EST)
    assert ws_2026.unlocked_days(now=dec5) == [1, 2, 3, 4, 5]
    assert ws_2024.unlocked_days(now=dec5) == list(range(1, 26))

    # 2026-12-06 02:00 UTC is still 2026-12-05 21:00 EST -> Day 6 still locked
    utc_early = datetime(2026, 12, 6, 2, 0, tzinfo=UTC)
    assert ws_2026.unlocked_days(now=utc_early) == [1, 2, 3, 4, 5]


def test_dotenv_parsing_and_session_fingerprint(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("AOC_SESSION", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    ws = Workspace(root=tmp_path, year=2026)
    assert ws.get_session() is None
    assert ws.session_fingerprint() == "anon"

    (tmp_path / ".env").write_text(
        'export AOC_SESSION="session=deadbeef1234" # personal\n',
        encoding="utf-8",
    )
    assert ws.get_session() == "deadbeef1234"
    assert ws.session_fingerprint() != "anon"


def test_parse_puzzle_html_links_and_parts() -> None:
    html = """
    <main>
      <article class="day-desc">
        <h2>--- Day 5: Mirror Grid ---</h2>
        <p>Check <a href="/2026/day/1">Day 1</a> and <a href="5/input">input</a>.</p>
        <pre><code>.|...\\....
|.-.\\<em>..</em>..</code></pre>
      </article>
      <p>Your puzzle answer was <code>42</code>.</p>
      <p class="day-success">Your puzzle answer was <code>42</code>.</p>
      <article class="day-desc">
        <h2 id="part2">--- Part Two ---</h2>
        <p>Now solve Part Two.</p>
      </article>
    </main>
    """
    parsed = parse_puzzle_html(html, 2026, 5, session_fingerprint="abc")
    assert parsed.title == "Day 5: Mirror Grid"
    assert parsed.part1_solved is True
    assert parsed.part2_solved is False
    assert parsed.part1_answer == "42"
    assert parsed.sample == ".|...\\....\n|.-.\\...."
    assert "https://adventofcode.com/2026/day/1" in parsed.markdown
    assert "https://adventofcode.com/2026/day/5/input" in parsed.markdown


def test_format_sample_literal_roundtrip() -> None:
    cases = [
        ".|...\\....\n|.-.\\.....",
        "  1  2\n3  4  ",
        'contains """ quotes',
        "ends with slash\\",
    ]
    for orig in cases:
        lit = format_sample_literal(orig)
        ns: dict[str, str] = {}
        exec(f"SAMPLE = {lit}", ns)
        assert ns["SAMPLE"] == orig


def test_runner_sample_backslashes_and_end_empty_print(tmp_path: Path) -> None:
    ws = Workspace(root=tmp_path, year=2026)
    ws.ensure_dirs()
    sample_text = ".|...\\....\n|.-.\\....."
    sol = ensure_solution_file(ws, 1, sample=sample_text)
    code = sol.read_text(encoding="utf-8")
    assert "from __future__" not in code
    code = code.replace("SAMPLE_PART1 = None", "SAMPLE_PART1 = 2")
    code = code.replace(
        '    lines = data.splitlines()\n    return "TODO"',
        '    print("no-newline", end="")\n    return len(data.splitlines())',
        1,
    )
    sol.write_text(code, encoding="utf-8")

    res = asyncio.run(run_solution(ws, 1, mode="test", timeout_seconds=10.0))
    assert res.ok is True
    assert res.part1 == "2"
    assert res.sample_p1_ok is True
    assert "no-newline" in res.output


def test_runner_timeout_kills_process(tmp_path: Path) -> None:
    ws = Workspace(root=tmp_path, year=2026)
    ws.ensure_dirs()
    ws.input_path(2).write_text("123\n", encoding="utf-8")
    ws.solution_path(2).write_text(
        "import time\ndef part1(data):\n    time.sleep(5)\n    return 1\n",
        encoding="utf-8",
    )

    res = asyncio.run(run_solution(ws, 2, mode="run", timeout_seconds=0.2))
    assert res.ok is False
    assert res.error is not None and "timed out" in res.error


def test_tui_theme_and_compose(tmp_path: Path) -> None:
    syn = Syntax(
        "def part1(data):\n    return 42\n",
        "python",
        theme=PygmentsSyntaxTheme(GruvboxMaterialMixStyle),
    )
    assert syn is not None

    async def _smoke() -> None:
        ws = Workspace(root=tmp_path, year=2026)
        app = AocApp(ws, auto_fetch=False)
        async with app.run_test(size=(140, 40)) as pilot:
            await pilot.pause()
            assert app.theme == GRUVBOX_MATERIAL_MIX_MEDIUM.name
            assert app.screen.styles.background == Color.parse(BG_DIM)
            assert app.screen.query_one("#puzzle-pane").styles.background == Color.parse(BG0)

            for btn in app.screen.query(Button):
                assert btn.size.height == 1
                assert btn.content_region.height == 1

            highlighted = app.screen.query("#day-list > ListItem.-highlight")
            assert len(highlighted) == 1

    asyncio.run(_smoke())
