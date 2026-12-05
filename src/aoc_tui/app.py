import argparse
import os
import shlex
import subprocess
import webbrowser
from collections.abc import Sequence
from datetime import timedelta
from pathlib import Path
from typing import ClassVar

from rich.syntax import PygmentsSyntaxTheme, Syntax
from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, ScrollableContainer, Vertical, VerticalScroll
from textual.screen import ModalScreen, Screen
from textual.widgets import (
    Button,
    Footer,
    Header,
    Input,
    Label,
    ListItem,
    ListView,
    Markdown,
    Static,
    TabbedContent,
    TabPane,
)

from aoc_tui.client import AocClient, PuzzleData
from aoc_tui.runner import RunResult, ensure_solution_file, find_editor, run_solution
from aoc_tui.storage import Workspace
from aoc_tui.theme import (
    AQUA,
    BG0,
    BG1,
    BG2,
    BG4,
    BG_DIM,
    BLUE,
    FG0,
    GREEN,
    GREY0,
    GREY1,
    GREY2,
    GRUVBOX_MATERIAL_MIX_MEDIUM,
    ORANGE,
    RED,
    YELLOW,
    GruvboxMaterialMixStyle,
)

GUI_EDITORS = {"code", "code-insiders", "codium", "zed", "subl", "fleet"}
SYNTAX_THEME = PygmentsSyntaxTheme(GruvboxMaterialMixStyle)


class DayListItem(ListItem):
    def __init__(self, day: int, text: Text) -> None:
        super().__init__(Label(text), id=f"day-{day:02d}")
        self.day = day

    def set_text(self, text: Text) -> None:
        self.query_one(Label).update(text)


class SessionModal(ModalScreen[str | None]):
    BINDINGS: ClassVar[list[Binding]] = [Binding("escape", "cancel", "Cancel")]

    DEFAULT_CSS = """
    SessionModal {
        align: center middle;
        background: rgba(27, 27, 27, 0.72);
    }
    #session-dialog {
        width: 74;
        height: auto;
        padding: 1 2;
        border: round $primary;
        background: $surface;
        color: $foreground;
    }
    #session-title {
        text-style: bold;
        color: $primary;
        margin-bottom: 1;
    }
    #session-help {
        color: $text-muted;
        margin-bottom: 1;
    }
    #session-input {
        background: $background;
        border: tall $border;
        color: $foreground;
    }
    #session-input:focus {
        border: tall $secondary;
    }
    #session-buttons {
        height: auto;
        margin-top: 1;
        align-horizontal: right;
    }
    #session-buttons Button {
        margin-left: 1;
    }
    """

    def __init__(self, current_masked: str) -> None:
        super().__init__()
        self.current_masked = current_masked

    def compose(self) -> ComposeResult:
        with Vertical(id="session-dialog"):
            yield Label("Advent of Code Session Cookie", id="session-title")
            yield Label(
                "Copy the `session` cookie from adventofcode.com in your browser DevTools.\n"
                f"Current: {self.current_masked}  (stored locally in .aoc_session)",
                id="session-help",
            )
            yield Input(
                placeholder="Paste session hex token...",
                password=True,
                id="session-input",
            )
            with Horizontal(id="session-buttons"):
                yield Button("Cancel", id="cancel", compact=True)
                yield Button("Save", id="save", variant="primary", compact=True)

    def on_mount(self) -> None:
        self.query_one("#session-input", Input).focus()

    def action_cancel(self) -> None:
        self.dismiss(None)

    @on(Input.Submitted, "#session-input")
    def handle_submit(self, event: Input.Submitted) -> None:
        self.dismiss(event.value.strip() or None)

    @on(Button.Pressed)
    def handle_button(self, event: Button.Pressed) -> None:
        if event.button.id == "save":
            val = self.query_one("#session-input", Input).value.strip()
            self.dismiss(val or None)
        else:
            self.dismiss(None)


class SubmitModal(ModalScreen[bool]):
    BINDINGS: ClassVar[list[Binding]] = [Binding("escape", "cancel", "Cancel")]

    DEFAULT_CSS = """
    SubmitModal {
        align: center middle;
        background: rgba(27, 27, 27, 0.72);
    }
    #submit-dialog {
        width: 64;
        height: auto;
        padding: 1 2;
        border: round $accent;
        background: $surface;
        color: $foreground;
    }
    #submit-title {
        text-style: bold;
        color: $accent;
        margin-bottom: 1;
    }
    #submit-buttons {
        height: auto;
        margin-top: 1;
        align-horizontal: right;
    }
    #submit-buttons Button {
        margin-left: 1;
    }
    """

    def __init__(self, day: int, part: int, answer: str) -> None:
        super().__init__()
        self.day = day
        self.part = part
        self.answer = answer

    def compose(self) -> ComposeResult:
        with Vertical(id="submit-dialog"):
            yield Label(f"Submit Day {self.day:02d} • Part {self.part}?", id="submit-title")
            yield Label(Text(f"Answer: {self.answer}", style=f"bold {AQUA}"))
            with Horizontal(id="submit-buttons"):
                yield Button("Cancel", id="cancel", compact=True)
                yield Button("Submit", id="confirm", variant="success", compact=True)

    def action_cancel(self) -> None:
        self.dismiss(False)

    @on(Button.Pressed)
    def handle_button(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "confirm")


class MainScreen(Screen):
    BINDINGS: ClassVar[list[Binding]] = [
        Binding("e", "open_solution", "Open"),
        Binding("r", "run_solution", "Run"),
        Binding("t", "test_solution", "Test"),
        Binding("k", "stop_execution", "Stop"),
        Binding("f", "refresh_day", "Fetch"),
        Binding("i", "open_input", "Input"),
        Binding("c", "focus_tab('tab-code')", "Code", show=False),
        Binding("o", "focus_tab('tab-output')", "Output", show=False),
        Binding("s", "set_session", "Session"),
        Binding("1", "submit_part(1)", "Submit P1"),
        Binding("2", "submit_part(2)", "Submit P2"),
        Binding("y", "copy_answer", "Copy"),
        Binding("w", "open_browser", "Web", show=False),
        Binding("b", "toggle_sidebar", "Sidebar", show=False),
        Binding("q", "quit_app", "Quit"),
    ]

    def __init__(
        self,
        workspace: Workspace,
        client: AocClient,
        *,
        auto_fetch: bool = True,
        timeout: float = 30.0,
    ) -> None:
        super().__init__()
        self.workspace = workspace
        self.client = client
        self.auto_fetch = auto_fetch
        self.timeout = timeout

        unlocked = self.workspace.unlocked_days()
        self.current_day = unlocked[-1] if unlocked else 1
        self.puzzles: dict[int, PuzzleData] = {}
        self.last_result: RunResult | None = None
        self._mtimes: tuple[int, int, int] = (0, 0, 0)
        self._status_msg = "Ready"

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal(id="workspace"):
            with Vertical(id="sidebar"):
                items = [
                    DayListItem(d, self._format_day_row(d))
                    for d in range(1, self.workspace.total_days + 1)
                ]
                yield ListView(*items, id="day-list")

            with Vertical(id="puzzle-pane"), VerticalScroll(id="puzzle-scroll"):
                yield Markdown("Loading puzzle...", id="puzzle-md")

            with Vertical(id="solution-pane"):
                with Horizontal(id="action-bar"):
                    yield Button("Open [e]", id="btn-open", classes="tb-btn", compact=True)
                    yield Button("Run [r]", id="btn-run", classes="tb-btn", compact=True)
                    yield Button("Test [t]", id="btn-test", classes="tb-btn", compact=True)
                    yield Button("Stop [k]", id="btn-stop", classes="tb-btn", compact=True)
                    yield Button("Fetch [f]", id="btn-fetch", classes="tb-btn", compact=True)
                    yield Button("Session [s]", id="btn-session", classes="tb-btn", compact=True)

                with TabbedContent(id="right-tabs"):
                    with (
                        TabPane("Code", id="tab-code"),
                        ScrollableContainer(classes="scroll-box"),
                    ):
                        yield Static("", id="code-view")
                    with (
                        TabPane("Input", id="tab-input"),
                        ScrollableContainer(classes="scroll-box"),
                    ):
                        yield Static("", id="input-view")
                    with (
                        TabPane("Sample", id="tab-sample"),
                        ScrollableContainer(classes="scroll-box"),
                    ):
                        yield Static("", id="sample-view")
                    with (
                        TabPane("Output", id="tab-output"),
                        ScrollableContainer(classes="scroll-box"),
                    ):
                        yield Static("Run or test your solution to see output.", id="output-view")

                with Horizontal(id="result-box"):
                    yield Static("P1: -   |   P2: -", id="result-summary")
                    with Horizontal(id="result-actions"):
                        yield Button("Submit P1", id="btn-submit-1", compact=True)
                        yield Button("Submit P2", id="btn-submit-2", compact=True)

        yield Static("", id="status-line")
        yield Footer()

    async def on_mount(self) -> None:
        self.workspace.ensure_dirs()
        self._ensure_gitignore()

        sidebar = self.query_one("#sidebar", Vertical)
        sidebar.border_title = f" AoC {self.workspace.year} "

        day_list = self.query_one("#day-list", ListView)
        day_list.index = self.current_day - 1

        for d in range(1, self.workspace.total_days + 1):
            if (cached := self.client.load_cached_puzzle(d)) is not None:
                self.puzzles[d] = cached
        self._refresh_sidebar()
        await self.select_day(self.current_day, fetch_if_missing=self.auto_fetch)

        if self.auto_fetch:
            self.auto_sync_unlocked()

        self.set_interval(0.8, self._poll_file_changes)

    def _ensure_gitignore(self) -> None:
        gi = self.workspace.root / ".gitignore"
        if not gi.exists():
            gi.write_text(
                ".aoc_cache/\n.aoc_session\n.env\ninputs/\n__pycache__/\n*.pyc\n.pytest_cache/\n.venv/\nresult\n",
                encoding="utf-8",
            )

    def _format_day_row(self, day: int) -> Text:
        unlocked = self.workspace.is_unlocked(day)
        puzzle = self.puzzles.get(day)
        has_sol = self.workspace.solution_path(day).exists()
        has_inp = self.workspace.input_path(day).exists()

        row = Text()
        if not unlocked:
            row.append(f"{day:02d} -- locked", style=GREY0)
            return row

        row.append(f"{day:02d} ", style=FG0)
        if puzzle is not None:
            if puzzle.part2_solved:
                row.append("★★ ", style=f"bold {YELLOW}")
            elif puzzle.part1_solved:
                row.append("★", style=f"bold {YELLOW}")
                row.append("☆ ", style=GREY0)
            else:
                row.append("·· ", style=GREY1)
        else:
            row.append("·· ", style=GREY0)

        row.append("py" if has_sol else "--", style=AQUA if has_sol else BG4)
        row.append(" ")
        row.append("in" if has_inp else "--", style=BLUE if has_inp else BG4)
        return row

    def _refresh_sidebar(self) -> None:
        earned = 0
        for d in range(1, self.workspace.total_days + 1):
            item = self.query_one(f"#day-{d:02d}", DayListItem)
            item.set_text(self._format_day_row(d))
            if (puz := self.puzzles.get(d)) is not None:
                earned += int(puz.part1_solved) + int(puz.part2_solved)

        total_stars = self.workspace.total_days * 2
        sidebar = self.query_one("#sidebar", Vertical)
        sidebar.border_subtitle = f" ★ {earned}/{total_stars} "

    def _update_pane_chrome(self, puzzle: PuzzleData | None) -> None:
        puzzle_pane = self.query_one("#puzzle-pane", Vertical)
        if puzzle is not None:
            puzzle_pane.border_title = f" {puzzle.title} "
            if puzzle.part2_solved:
                puzzle_pane.border_subtitle = " ★★ Complete "
            elif puzzle.part1_solved:
                puzzle_pane.border_subtitle = " ★☆ Part 2 Unlocked "
            else:
                puzzle_pane.border_subtitle = " Part 1 "
        else:
            puzzle_pane.border_title = f" Day {self.current_day:02d} "
            puzzle_pane.border_subtitle = (
                " Fetching " if self.workspace.is_unlocked(self.current_day) else " Locked "
            )

        sol_pane = self.query_one("#solution-pane", Vertical)
        sol_rel = self.workspace.solution_path(self.current_day).relative_to(self.workspace.root)
        sol_pane.border_title = f" {sol_rel} "
        sol_pane.border_subtitle = f" {self._status_msg} "

    def _set_status(self, msg: str) -> None:
        self._status_msg = msg
        has_sess = bool(self.workspace.get_session())
        sol_rel = self.workspace.solution_path(self.current_day).relative_to(self.workspace.root)

        line = Text()
        if has_sess:
            line.append(" SESSION OK ", style=f"bold {BG_DIM} on {GREEN}")
        else:
            line.append(" NO SESSION ", style=f"bold {BG_DIM} on {RED}")
        line.append(f" {sol_rel} ", style=f"{BLUE} on {BG2}")
        line.append(f" {msg}", style=f"{FG0} on {BG1}")

        self.query_one("#status-line", Static).update(line)
        self._update_pane_chrome(self.puzzles.get(self.current_day))

    def _stat_mtime(self, path: Path) -> int:
        try:
            return path.stat().st_mtime_ns if path.exists() else 0
        except OSError:
            return 0

    def _current_mtimes(self) -> tuple[int, int, int]:
        d = self.current_day
        return (
            self._stat_mtime(self.workspace.solution_path(d)),
            self._stat_mtime(self.workspace.input_path(d)),
            self._stat_mtime(self.workspace.sample_path(d)),
        )

    async def _poll_file_changes(self) -> None:
        new_mtimes = self._current_mtimes()
        if new_mtimes != self._mtimes:
            self._mtimes = new_mtimes
            self._refresh_code_and_inputs()
            self._refresh_sidebar()

    def _refresh_code_and_inputs(self) -> None:
        d = self.current_day
        sol_path = self.workspace.solution_path(d)
        code_widget = self.query_one("#code-view", Static)
        if sol_path.exists():
            code = sol_path.read_text(encoding="utf-8", errors="replace")
            code_widget.update(
                Syntax(
                    code,
                    "python",
                    theme=SYNTAX_THEME,
                    background_color=BG0,
                    line_numbers=True,
                    indent_guides=True,
                    word_wrap=False,
                )
            )
        else:
            empty_msg = Text()
            empty_msg.append("No solution file yet at:\n", style=GREY1)
            empty_msg.append(f"  {sol_path}\n\n", style=BLUE)
            empty_msg.append("Press ", style=GREY2)
            empty_msg.append("[e]", style=f"bold {YELLOW}")
            empty_msg.append(" or click ", style=GREY2)
            empty_msg.append("Open [e]", style=f"bold {BLUE}")
            empty_msg.append(" to create & edit it.", style=GREY2)
            code_widget.update(empty_msg)

        inp_path = self.workspace.input_path(d)
        inp_widget = self.query_one("#input-view", Static)
        if inp_path.exists():
            raw = inp_path.read_text(encoding="utf-8", errors="replace")
            lines = raw.splitlines()
            preview = "\n".join(lines[:200])
            t = Text()
            t.append(f"• {inp_path.name}  ", style=f"bold {BLUE}")
            t.append(f"({len(lines):,} lines, {len(raw):,} bytes)\n\n", style=GREY1)
            t.append(preview, style=FG0)
            if len(lines) > 200:
                t.append(f"\n\n… ({len(lines) - 200:,} more lines)", style=GREY1)
            inp_widget.update(t)
        else:
            t = Text("Input not downloaded yet.\n", style=GREY1)
            t.append("Set AOC_SESSION ([s]) and press [f] to fetch.", style=GREY2)
            inp_widget.update(t)

        smp_path = self.workspace.sample_path(d)
        smp_widget = self.query_one("#sample-view", Static)
        if smp_path.exists():
            raw_s = smp_path.read_text(encoding="utf-8", errors="replace")
            st = Text()
            st.append(f"• {smp_path.name}\n\n", style=f"bold {AQUA}")
            st.append(raw_s, style=FG0)
            smp_widget.update(st)
        else:
            smp_widget.update(Text("No extracted sample file yet.", style=GREY1))

    async def select_day(self, day: int, *, fetch_if_missing: bool = True) -> None:
        self.current_day = day
        self.last_result = None
        self.app.sub_title = f"{self.workspace.year} • Day {day:02d}"
        self.query_one("#result-summary", Static).update(
            Text("P1: -   |   P2: -", style=GREY1)
        )
        self.query_one("#output-view", Static).update(
            Text("Run or test your solution to see output.", style=GREY1)
        )
        self.query_one("#puzzle-scroll", VerticalScroll).scroll_home(animate=False)

        puzzle = self.puzzles.get(day) or self.client.load_cached_puzzle(day)
        if puzzle is not None:
            self.puzzles[day] = puzzle
            await self.query_one("#puzzle-md", Markdown).update(puzzle.markdown)
        else:
            if self.workspace.is_unlocked(day):
                msg = f"# Day {day}\n\n_Fetching puzzle..._"
            else:
                delta = self.workspace.time_until_unlock(day)
                eta = _format_timedelta(delta) if delta is not None else "later"
                msg = (
                    f"# Day {day}\n\n"
                    f"_Locked until December {day}, {self.workspace.year} 00:00 EST (in {eta})._"
                )
            await self.query_one("#puzzle-md", Markdown).update(msg)

        self._mtimes = self._current_mtimes()
        self._refresh_code_and_inputs()
        self._set_status(f"Day {day:02d}")

        if (
            fetch_if_missing
            and self.workspace.is_unlocked(day)
            and (
                self.client.needs_puzzle_refresh(day)
                or not self.workspace.input_path(day).exists()
            )
        ):
            self.fetch_single_day(day, force=False)

    @on(ListView.Highlighted, "#day-list")
    async def handle_day_highlighted(self, event: ListView.Highlighted) -> None:
        if isinstance(event.item, DayListItem) and event.item.day != self.current_day:
            await self.select_day(event.item.day, fetch_if_missing=self.auto_fetch)

    @on(ListView.Selected, "#day-list")
    async def handle_day_selected(self, event: ListView.Selected) -> None:
        if isinstance(event.item, DayListItem) and event.item.day != self.current_day:
            await self.select_day(event.item.day, fetch_if_missing=self.auto_fetch)

    @work(exclusive=True, group="fetch_day")
    async def fetch_single_day(
        self,
        day: int,
        *,
        force: bool = False,
        bypass_cooldown: bool = False,
    ) -> None:
        self._set_status(f"Fetching Day {day:02d}...")
        puzzle, p_msg = await self.client.fetch_puzzle(
            day, force=force, bypass_cooldown=bypass_cooldown
        )
        if puzzle is not None:
            self.puzzles[day] = puzzle
            if day == self.current_day:
                await self.query_one("#puzzle-md", Markdown).update(puzzle.markdown)

        _, i_msg = await self.client.fetch_input(day, force=force)
        self._refresh_sidebar()
        if day == self.current_day:
            self._mtimes = self._current_mtimes()
            self._refresh_code_and_inputs()
            self._set_status(f"puzzle={p_msg}, input={i_msg}")

    @work(exclusive=True, group="sync")
    async def auto_sync_unlocked(self) -> None:
        unlocked = self.workspace.unlocked_days()
        order = [self.current_day] + [d for d in reversed(unlocked) if d != self.current_day]
        for day in order:
            if day not in unlocked:
                continue
            need_puzzle = self.client.needs_puzzle_refresh(day)
            need_input = (
                bool(self.workspace.get_session())
                and not self.workspace.input_path(day).exists()
            )
            if not need_puzzle and not need_input:
                continue
            if need_puzzle:
                puzzle, _ = await self.client.fetch_puzzle(day, force=False)
                if puzzle is not None:
                    self.puzzles[day] = puzzle
                    if day == self.current_day:
                        await self.query_one("#puzzle-md", Markdown).update(puzzle.markdown)
            if need_input:
                await self.client.fetch_input(day, force=False)
            self._refresh_sidebar()
            if day == self.current_day:
                self._refresh_code_and_inputs()
        self._set_status("Sync complete")

    @on(Button.Pressed)
    def handle_buttons(self, event: Button.Pressed) -> None:
        match event.button.id:
            case "btn-open":
                self.action_open_solution()
            case "btn-run":
                self.action_run_solution()
            case "btn-test":
                self.action_test_solution()
            case "btn-stop":
                self.action_stop_execution()
            case "btn-fetch":
                self.action_refresh_day()
            case "btn-session":
                self.action_set_session()
            case "btn-submit-1":
                self.action_submit_part(1)
            case "btn-submit-2":
                self.action_submit_part(2)

    def _open_file_in_editor(self, path: Path) -> None:
        editor_cmd = find_editor()
        parts = shlex.split(editor_cmd)
        exe_name = os.path.basename(parts[0])
        if exe_name in GUI_EDITORS and "--wait" not in parts and "-w" not in parts:
            try:
                subprocess.Popen([*parts, str(path)], start_new_session=True)
                self._set_status(f"Opened {path.name} in {exe_name} (auto-reloads)")
            except OSError as exc:
                self.notify(f"Failed to launch '{editor_cmd}': {exc}", severity="error")
            return

        try:
            with self.app.suspend():
                subprocess.run([*parts, str(path)], check=False)
        except OSError as exc:
            self.notify(f"Failed to launch '{editor_cmd}': {exc}", severity="error")

    def action_open_solution(self) -> None:
        d = self.current_day
        puzzle = self.puzzles.get(d)
        sample = puzzle.sample if puzzle else ""
        if not sample and self.workspace.sample_path(d).exists():
            sample = (
                self.workspace.sample_path(d)
                .read_text(encoding="utf-8", errors="replace")
                .strip("\n")
            )

        sol_path = ensure_solution_file(self.workspace, d, sample=sample)
        self._open_file_in_editor(sol_path)
        self._mtimes = self._current_mtimes()
        self._refresh_code_and_inputs()
        self._refresh_sidebar()

    def action_open_input(self) -> None:
        inp_path = self.workspace.input_path(self.current_day)
        if not inp_path.exists():
            smp_path = self.workspace.sample_path(self.current_day)
            if smp_path.exists():
                self._open_file_in_editor(smp_path)
                return
            self.notify("No input file downloaded yet.", severity="warning")
            return
        self._open_file_in_editor(inp_path)

    @work(exclusive=True, group="runner")
    async def _execute(self, mode: str) -> None:
        d = self.current_day
        label = "Running" if mode == "run" else "Testing"
        self._set_status(f"{label} Day {d:02d}...")
        self.query_one("#result-summary", Static).update(
            Text(f"{label} Day {d:02d}...", style=YELLOW)
        )

        result = await run_solution(self.workspace, d, mode=mode, timeout_seconds=self.timeout)
        if d == self.current_day:
            self.last_result = result
            self._render_run_result(result)

    def _render_run_result(self, result: RunResult) -> None:
        puzzle = self.puzzles.get(self.current_day)
        summary = Text()
        mode_tag = "RUN" if result.mode == "run" else "TEST"
        badge_color = GREEN if result.mode == "run" else YELLOW
        summary.append(f" {mode_tag} ", style=f"bold {BG_DIM} on {badge_color}")
        summary.append(" ")

        p1_str = result.part1 if result.part1 is not None else "-"
        p2_str = result.part2 if result.part2 is not None else "-"
        p1_style = _part_style(
            result.mode, result.part1, result.sample_p1_ok, puzzle.part1_answer if puzzle else None
        )
        p2_style = _part_style(
            result.mode, result.part2, result.sample_p2_ok, puzzle.part2_answer if puzzle else None
        )

        summary.append("P1: ", style=GREY2)
        summary.append(p1_str, style=p1_style)
        if result.part1_ms is not None:
            summary.append(f" ({result.part1_ms:.1f}ms)", style=AQUA)
        summary.append("   P2: ", style=GREY2)
        summary.append(p2_str, style=p2_style)
        if result.part2_ms is not None:
            summary.append(f" ({result.part2_ms:.1f}ms)", style=AQUA)

        if result.pytest_summary:
            summary.append(
                f"\npytest: {result.pytest_summary}",
                style=GREEN if result.ok else YELLOW,
            )
        if result.error:
            summary.append("\nError detected — see Output tab", style=f"bold {RED}")

        self.query_one("#result-summary", Static).update(summary)

        out_text = Text()
        if result.output:
            out_text.append(result.output, style=FG0)
        if result.error:
            if out_text:
                out_text.append("\n\n")
            out_text.append("=== Error ===\n", style=f"bold {RED}")
            out_text.append(result.error, style=RED)
        if not out_text:
            out_text.append("(no stdout/stderr output)", style=GREY1)

        self.query_one("#output-view", Static).update(out_text)
        if result.error or not result.ok:
            self.query_one("#right-tabs", TabbedContent).active = "tab-output"

        status = "Passed" if result.ok else "Errors"
        self._set_status(f"{mode_tag} {status}")

    def action_run_solution(self) -> None:
        self._execute("run")

    def action_test_solution(self) -> None:
        self._execute("test")

    def action_stop_execution(self) -> None:
        if self.app.workers.cancel_group(self, "runner"):
            self.query_one("#result-summary", Static).update(
                Text("Execution stopped.", style=ORANGE)
            )
            self._set_status("Execution cancelled")
        else:
            self._set_status("No execution running")

    def action_refresh_day(self) -> None:
        self.fetch_single_day(self.current_day, force=True)

    def action_focus_tab(self, tab_id: str) -> None:
        self.query_one("#right-tabs", TabbedContent).active = tab_id

    def action_set_session(self) -> None:
        sess = self.workspace.get_session()
        masked = (
            f"{sess[:6]}...{sess[-4:]}"
            if sess and len(sess) > 10
            else ("set" if sess else "not set")
        )

        def on_done(val: str | None) -> None:
            if not val:
                return
            try:
                self.workspace.save_session(val)
            except ValueError as exc:
                self.notify(str(exc), severity="error")
                return
            self.notify("Session saved to .aoc_session", severity="information")
            self.fetch_single_day(self.current_day, force=True, bypass_cooldown=True)
            if self.auto_fetch:
                self.auto_sync_unlocked()

        self.app.push_screen(SessionModal(masked), on_done)

    def action_submit_part(self, part: int) -> None:
        if not self.last_result or self.last_result.mode != "run":
            self.notify("Run your solution against real input ([r]) first.", severity="warning")
            return
        ans = self.last_result.part1 if part == 1 else self.last_result.part2
        if not ans or ans in {"None", "TODO"}:
            self.notify(f"No valid Part {part} answer to submit.", severity="warning")
            return

        day = self.current_day

        def on_confirm(confirmed: bool) -> None:
            if confirmed:
                self._do_submit(day, part, ans)

        self.app.push_screen(SubmitModal(day, part, ans), on_confirm)

    @work(exclusive=True, group="submit")
    async def _do_submit(self, day: int, part: int, ans: str) -> None:
        self._set_status(f"Submitting Day {day:02d} Part {part}...")
        ok, msg = await self.client.submit_answer(day, part, ans)
        self.notify(msg, severity="information" if ok else "warning", timeout=8.0)

        if (cached := self.client.load_cached_puzzle(day)) is not None:
            self.puzzles[day] = cached
            if day == self.current_day:
                await self.query_one("#puzzle-md", Markdown).update(cached.markdown)
        self._refresh_sidebar()
        self._set_status(msg[:96])

    def action_copy_answer(self) -> None:
        if not self.last_result:
            self.notify("No run result to copy yet.", severity="warning")
            return
        ans = (
            self.last_result.part2
            if (self.last_result.part2 and self.last_result.part2 != "TODO")
            else self.last_result.part1
        )
        if not ans or ans == "TODO":
            self.notify("No answer available to copy.", severity="warning")
            return
        self.app.copy_to_clipboard(ans)
        self.notify(f"Copied '{ans}' to clipboard")

    def action_open_browser(self) -> None:
        url = f"https://adventofcode.com/{self.workspace.year}/day/{self.current_day}"
        webbrowser.open(url)
        self._set_status(f"Opened {url}")

    def action_toggle_sidebar(self) -> None:
        self.query_one("#sidebar").toggle_class("hidden")

    def action_quit_app(self) -> None:
        self.app.exit()


def _part_style(
    mode: str,
    value: str | None,
    sample_ok: bool | None,
    accepted: str | None,
) -> str:
    if mode == "test":
        if sample_ok is True:
            return f"bold {GREEN}"
        if sample_ok is False:
            return f"bold {RED}"
        return f"bold {FG0}"
    if accepted is not None and value is not None and value not in {"None", "TODO"}:
        return f"bold {GREEN}" if value == accepted else f"bold {RED}"
    return f"bold {FG0}"


def _format_timedelta(delta: timedelta) -> str:
    total = max(0, int(delta.total_seconds()))
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    mins, secs = divmod(rem, 60)
    if days > 0:
        return f"{days}d {hours}h"
    if hours > 0:
        return f"{hours}h {mins}m"
    return f"{mins}m {secs}s"


class AocApp(App):
    TITLE = "Advent of Code"

    CSS = """
    * {
        scrollbar-size: 1 1;
    }
    MainScreen {
        layout: vertical;
        background: $panel;
        color: $foreground;
    }
    Header {
        background: $panel;
        color: $primary;
        text-style: bold;
    }
    Footer {
        background: $panel;
        color: $text-muted;
    }
    #workspace {
        height: 1fr;
        padding: 0 1;
        background: $panel;
    }
    #sidebar {
        width: 24;
        background: $background;
        border: round $border;
        border-title-color: $primary;
        border-title-style: bold;
        border-subtitle-color: $primary;
        margin-right: 1;
    }
    #sidebar:focus-within {
        border: round $primary;
    }
    #sidebar.hidden {
        display: none;
    }
    #day-list {
        height: 1fr;
        background: $background;
        padding: 0 1;
    }
    #day-list > ListItem {
        padding: 0 1;
        background: $background;
    }
    #day-list > ListItem Label {
        width: 1fr;
        background: transparent;
    }
    #day-list > ListItem.-highlight {
        background: $block-cursor-blurred-background;
        text-style: bold;
    }
    #day-list:focus > ListItem.-highlight {
        background: $block-cursor-background;
        text-style: bold;
    }
    #puzzle-pane {
        width: 1fr;
        background: $background;
        border: round $border;
        border-title-color: $primary;
        border-title-style: bold;
        border-subtitle-color: $text-muted;
        margin-right: 1;
    }
    #puzzle-pane:focus-within {
        border: round $primary;
    }
    #puzzle-scroll {
        height: 1fr;
        padding: 0 2;
        background: $background;
    }
    #puzzle-md {
        height: auto;
        background: $background;
        color: $foreground;
    }
    #puzzle-md MarkdownH1 {
        color: $primary;
        text-style: bold;
        border-bottom: solid $border;
        padding-bottom: 0;
        margin: 1 0;
    }
    #puzzle-md MarkdownH2 {
        color: $accent;
        text-style: bold;
        margin: 1 0;
    }
    #puzzle-md MarkdownH3 {
        color: $secondary;
        text-style: bold;
    }
    #puzzle-md MarkdownFence {
        background: $surface;
        border-left: thick $border;
        padding: 1 2;
        margin: 1 0;
    }
    #puzzle-md MarkdownBlockQuote {
        background: $surface;
        border-left: thick $secondary;
        color: $success;
        padding: 0 2;
        margin: 1 0;
    }
    #puzzle-md MarkdownHorizontalRule {
        color: $border;
        margin: 1 0;
    }
    #solution-pane {
        width: 1fr;
        background: $background;
        border: round $border;
        border-title-color: $secondary;
        border-title-style: bold;
        border-subtitle-color: $text-muted;
    }
    #solution-pane:focus-within {
        border: round $secondary;
    }
    #action-bar {
        height: auto;
        padding: 0 1;
        background: $surface;
        border-bottom: solid $border;
    }
    Button.tb-btn {
        margin: 0 1 0 0;
        min-width: 0;
        width: auto;
        height: 1;
        padding: 0 1;
        border: none;
        background: #3a3735;
        color: $foreground;
    }
    Button.tb-btn:hover {
        background: #45403d;
    }
    Button#btn-open {
        color: #80aa9e;
        text-style: bold;
    }
    Button#btn-run {
        color: #b0b846;
        text-style: bold;
    }
    Button#btn-test {
        color: #e9b143;
        text-style: bold;
    }
    Button#btn-stop {
        color: #f2594b;
    }
    Button#btn-fetch {
        color: #8bba7f;
    }
    Button#btn-session {
        color: #d3869b;
    }
    #right-tabs {
        height: 1fr;
        background: $background;
    }
    #right-tabs Tabs {
        background: $surface;
    }
    #right-tabs Tab {
        color: $text-muted;
        background: $surface;
        padding: 0 2;
    }
    #right-tabs Tab.-active {
        color: $primary;
        text-style: bold;
        background: $background;
    }
    #right-tabs Underline > .underline--bar {
        color: $primary;
        background: $border;
    }
    .scroll-box {
        height: 1fr;
        padding: 1 1 0 1;
        background: $background;
    }
    #code-view, #input-view, #sample-view, #output-view {
        width: auto;
        min-width: 100%;
        height: auto;
        background: $background;
    }
    #result-box {
        height: auto;
        max-height: 6;
        padding: 0 1;
        border-top: solid $border;
        background: $surface;
        align-vertical: middle;
    }
    #result-summary {
        width: 1fr;
        padding: 0 1 0 0;
    }
    #result-actions {
        width: auto;
        height: auto;
        align-vertical: middle;
    }
    Button#btn-submit-1, Button#btn-submit-2 {
        margin-left: 1;
        min-width: 0;
        width: auto;
        height: 1;
        padding: 0 1;
        border: none;
        background: #3a3735;
        color: $accent;
        text-style: bold;
    }
    Button#btn-submit-1:hover, Button#btn-submit-2:hover {
        background: #45403d;
        color: $primary;
    }
    #status-line {
        height: 1;
        background: $surface;
        color: $text-muted;
    }
    """

    def __init__(
        self,
        workspace: Workspace,
        *,
        auto_fetch: bool = True,
        timeout: float = 30.0,
    ) -> None:
        super().__init__()
        self.workspace = workspace
        self.client = AocClient(workspace)
        self.auto_fetch = auto_fetch
        self.timeout = timeout
        self.register_theme(GRUVBOX_MATERIAL_MIX_MEDIUM)
        self.theme = GRUVBOX_MATERIAL_MIX_MEDIUM.name

    def on_mount(self) -> None:
        self.push_screen(
            MainScreen(
                self.workspace,
                self.client,
                auto_fetch=self.auto_fetch,
                timeout=self.timeout,
            )
        )

    async def on_unmount(self) -> None:
        await self.client.aclose()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Advent of Code Python TUI")
    parser.add_argument(
        "--year",
        type=int,
        default=int(os.environ.get("AOC_YEAR", "2026")),
        help="Advent of Code event year (default: 2026)",
    )
    parser.add_argument(
        "--dir",
        type=Path,
        default=Path.cwd(),
        help="Workspace directory (default: current directory)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=float(os.environ.get("AOC_TIMEOUT", "30.0")),
        help="Execution timeout in seconds for Run/Test (default: 30)",
    )
    parser.add_argument(
        "--no-auto-fetch",
        action="store_true",
        help="Disable background fetching of all unlocked days at startup",
    )
    args = parser.parse_args(argv)

    workspace = Workspace(root=args.dir.resolve(), year=args.year)
    app = AocApp(workspace, auto_fetch=not args.no_auto_fetch, timeout=args.timeout)
    app.run()
    return 0
