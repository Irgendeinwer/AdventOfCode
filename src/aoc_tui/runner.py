from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from aoc_tui.storage import Workspace, atomic_write_text

SOLUTION_TEMPLATE = '''from __future__ import annotations

SAMPLE = {sample_literal}

# Set expected sample answers to validate with [t] Test or pytest
SAMPLE_PART1 = None
SAMPLE_PART2 = None


def part1(data: str) -> int | str:
    lines = data.splitlines()
    return "TODO"


def part2(data: str) -> int | str:
    lines = data.splitlines()
    return "TODO"


def test_part1() -> None:
    if SAMPLE and SAMPLE_PART1 is not None:
        assert part1(SAMPLE.strip("\\n")) == SAMPLE_PART1


def test_part2() -> None:
    if SAMPLE and SAMPLE_PART2 is not None:
        assert part2(SAMPLE.strip("\\n")) == SAMPLE_PART2


if __name__ == "__main__":
    from pathlib import Path
    import sys

    default_input = Path(__file__).parents[2] / "inputs" / "{year}" / "day{day:02d}.txt"
    input_path = Path(sys.argv[1]) if len(sys.argv) > 1 else default_input
    data = input_path.read_text(encoding="utf-8").rstrip("\\n")
    print("Part 1:", part1(data))
    print("Part 2:", part2(data))
'''

_RUNNER_SNIPPET = r"""
import importlib.util
import json
import sys
import time
import traceback
from pathlib import Path

sol_path = Path(sys.argv[1]).resolve()
inp_path = Path(sys.argv[2]).resolve()
mode = sys.argv[3]
ws_root = Path(sys.argv[4]).resolve()
res_path = Path(sys.argv[5]).resolve()

sys.path.insert(0, str(sol_path.parent))
sys.path.insert(0, str(ws_root))

def _write_res(payload):
    res_path.write_text(json.dumps(payload), encoding="utf-8")

try:
    spec = importlib.util.spec_from_file_location("aoc_solution", sol_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load module from {sol_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
except Exception:
    _write_res({
        "fallback_script": False,
        "part1": None,
        "part1_ms": None,
        "part2": None,
        "part2_ms": None,
        "expected_p1": None,
        "expected_p2": None,
        "error": traceback.format_exc(),
    })
    sys.exit(0)

def _find_fn(names):
    for name in names:
        fn = getattr(mod, name, None)
        if callable(fn):
            return fn
    return None

p1_fn = _find_fn(["part1", "part_1", "solve_part1", "solve1"])
p2_fn = _find_fn(["part2", "part_2", "solve_part2", "solve2"])
solve_fn = _find_fn(["solve"])

if p1_fn is None and p2_fn is None and solve_fn is None:
    _write_res({"fallback_script": True})
    sys.exit(0)

if mode == "test":
    sample_attr = getattr(mod, "SAMPLE", "")
    if isinstance(sample_attr, str) and sample_attr.strip("\n"):
        data = sample_attr.strip("\n")
    elif inp_path.exists():
        data = inp_path.read_text(encoding="utf-8").rstrip("\n")
    else:
        data = ""
else:
    data = inp_path.read_text(encoding="utf-8").rstrip("\n")

res = {
    "fallback_script": False,
    "part1": None,
    "part1_ms": None,
    "part2": None,
    "part2_ms": None,
    "expected_p1": getattr(mod, "SAMPLE_PART1", None),
    "expected_p2": getattr(mod, "SAMPLE_PART2", None),
    "error": None,
}
errors = []

if solve_fn is not None and p1_fn is None and p2_fn is None:
    try:
        t0 = time.perf_counter()
        out = solve_fn(data)
        dt = (time.perf_counter() - t0) * 1000.0
        if isinstance(out, tuple) and len(out) == 2:
            res["part1"], res["part2"] = out[0], out[1]
        else:
            res["part1"] = out
        res["part1_ms"] = dt
    except Exception:
        errors.append("solve:\n" + traceback.format_exc())
else:
    if p1_fn is not None:
        try:
            t0 = time.perf_counter()
            res["part1"] = p1_fn(data)
            res["part1_ms"] = (time.perf_counter() - t0) * 1000.0
        except Exception:
            errors.append("part1:\n" + traceback.format_exc())
    if p2_fn is not None:
        try:
            t0 = time.perf_counter()
            res["part2"] = p2_fn(data)
            res["part2_ms"] = (time.perf_counter() - t0) * 1000.0
        except Exception:
            errors.append("part2:\n" + traceback.format_exc())

if errors:
    res["error"] = "\n".join(errors)

for key in ("part1", "part2", "expected_p1", "expected_p2"):
    if res[key] is not None:
        res[key] = str(res[key])

_write_res(res)
"""


@dataclass
class RunResult:
    mode: str
    ok: bool
    part1: str | None = None
    part1_ms: float | None = None
    part2: str | None = None
    part2_ms: float | None = None
    sample_p1_ok: bool | None = None
    sample_p2_ok: bool | None = None
    pytest_summary: str | None = None
    output: str = ""
    error: str | None = None


def format_sample_literal(sample: str) -> str:
    if not sample:
        return '""'
    cleaned = sample.strip("\n")
    if not cleaned:
        return '""'
    if '"""' not in cleaned:
        return f'r"""\n{cleaned}\n""".strip("\\n")'
    if "'''" not in cleaned:
        return f"r'''\n{cleaned}\n'''.strip(\"\\n\")"
    escaped = cleaned.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    return f'"""\\\n{escaped}"""'


def resolve_python(workspace: Workspace) -> str:
    explicit = os.environ.get("AOC_PYTHON", "").strip()
    if explicit:
        return explicit

    venv = os.environ.get("VIRTUAL_ENV", "").strip()
    if venv:
        cand = Path(venv) / "bin" / "python"
        if cand.exists():
            return str(cand)

    local_venv = workspace.root / ".venv" / "bin" / "python"
    if local_venv.exists():
        return str(local_venv)

    nix_py = os.environ.get("AOC_SOLUTION_PYTHON", "").strip()
    if nix_py and Path(nix_py).exists():
        return nix_py

    return sys.executable


def ensure_solution_file(workspace: Workspace, day: int, sample: str = "") -> Path:
    workspace.ensure_dirs()
    sol_path = workspace.solution_path(day)
    if not sol_path.exists():
        content = SOLUTION_TEMPLATE.format(
            sample_literal=format_sample_literal(sample),
            year=workspace.year,
            day=day,
        )
        atomic_write_text(sol_path, content)
    return sol_path


def find_editor() -> str:
    for env_var in ("AOC_EDITOR", "VISUAL", "EDITOR"):
        val = os.environ.get(env_var, "").strip()
        if val:
            return val
    for binary in ("nvim", "vim", "hx", "nano", "vi"):
        found = shutil.which(binary)
        if found:
            return found
    return "vi"


async def _exec_with_timeout(
    args: list[str],
    *,
    cwd: Path,
    stdin_bytes: bytes | None = None,
    timeout: float = 30.0,
) -> tuple[int, str, str, bool]:
    proc = await asyncio.create_subprocess_exec(
        *args,
        cwd=str(cwd),
        stdin=asyncio.subprocess.PIPE if stdin_bytes is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout_b, stderr_b = await asyncio.wait_for(
            proc.communicate(input=stdin_bytes),
            timeout=timeout,
        )
        return (
            proc.returncode or 0,
            stdout_b.decode("utf-8", errors="replace"),
            stderr_b.decode("utf-8", errors="replace"),
            False,
        )
    except asyncio.TimeoutError:
        if proc.returncode is None:
            try:
                proc.kill()
                await proc.wait()
            except ProcessLookupError:
                pass
        return -1, "", f"Execution timed out after {timeout:.0f}s.", True
    except BaseException:
        if proc.returncode is None:
            try:
                proc.kill()
                await proc.wait()
            except ProcessLookupError:
                pass
        raise


async def run_solution(
    workspace: Workspace,
    day: int,
    *,
    mode: str = "run",
    timeout: float = 30.0,
) -> RunResult:
    sol_path = workspace.solution_path(day)
    if not sol_path.exists():
        return RunResult(
            mode=mode,
            ok=False,
            error=f"Solution file not found: {sol_path}\nPress [e] to create and open it.",
        )

    target_input = workspace.sample_path(day) if mode == "test" else workspace.input_path(day)
    if mode == "run" and not target_input.exists():
        return RunResult(
            mode=mode,
            ok=False,
            error=(
                f"Input file missing: {target_input}\n"
                "Set AOC_SESSION ([s]) and fetch input ([f]) first."
            ),
        )

    python_exe = resolve_python(workspace)
    fd, tmp_res_str = tempfile.mkstemp(prefix="aoc_res_", suffix=".json")
    os.close(fd)
    res_path = Path(tmp_res_str)

    try:
        rc, stdout, stderr, timed_out = await _exec_with_timeout(
            [
                python_exe,
                "-c",
                _RUNNER_SNIPPET,
                str(sol_path),
                str(target_input),
                mode,
                str(workspace.root),
                str(res_path),
            ],
            cwd=workspace.root,
            timeout=timeout,
        )

        if timed_out:
            return RunResult(mode=mode, ok=False, output=stdout, error=stderr)

        payload = None
        if res_path.exists() and res_path.stat().st_size > 0:
            payload = json.loads(res_path.read_text(encoding="utf-8"))
    finally:
        res_path.unlink(missing_ok=True)

    # Fallback: standalone script without part1/part2/solve functions
    if payload is not None and payload.get("fallback_script"):
        stdin_bytes = target_input.read_bytes() if target_input.exists() else b""
        args = [python_exe, str(sol_path)]
        if target_input.exists():
            args.append(str(target_input))
        rc2, out2, err2, timed_out2 = await _exec_with_timeout(
            args,
            cwd=workspace.root,
            stdin_bytes=stdin_bytes,
            timeout=timeout,
        )
        combined = out2.strip()
        if err2.strip():
            combined = f"{combined}\n--- stderr ---\n{err2.strip()}".strip()
        return RunResult(
            mode=mode,
            ok=(rc2 == 0 and not timed_out2),
            output=combined,
            error=err2.strip() if (rc2 != 0 and err2.strip()) else (f"Exited with code {rc2}" if rc2 != 0 else None),
        )

    clean_stdout = stdout.strip()
    if stderr.strip():
        clean_stdout = f"{clean_stdout}\n--- stderr ---\n{stderr.strip()}".strip()

    if payload is None:
        return RunResult(
            mode=mode,
            ok=False,
            output=clean_stdout,
            error=f"Runner exited with code {rc} without structured result.",
        )

    error_msg = payload.get("error")
    p1 = payload.get("part1")
    p2 = payload.get("part2")
    exp_p1 = payload.get("expected_p1")
    exp_p2 = payload.get("expected_p2")

    sample_p1_ok = (p1 == exp_p1) if (mode == "test" and exp_p1 is not None) else None
    sample_p2_ok = (p2 == exp_p2) if (mode == "test" and exp_p2 is not None) else None

    pytest_summary: str | None = None
    pytest_ok = True
    if mode == "test":
        test_targets = [str(sol_path)]
        extra_test = workspace.extra_test_path(day)
        if extra_test.exists():
            test_targets.append(str(extra_test))

        pt_rc, pt_out, pt_err, pt_timeout = await _exec_with_timeout(
            [python_exe, "-m", "pytest", "-v", *test_targets],
            cwd=workspace.root,
            timeout=timeout,
        )
        if pt_timeout:
            pytest_ok = False
            pytest_summary = "pytest timed out"
        elif pt_rc == 5:
            pytest_summary = "no pytest tests collected"
        elif "No module named pytest" in pt_err:
            pytest_summary = "pytest not installed in active Python"
        else:
            last_line = next(
                (ln.strip() for ln in reversed(pt_out.splitlines()) if ln.strip()),
                f"exit {pt_rc}",
            )
            pytest_summary = last_line
            pytest_ok = pt_rc == 0
            clean_stdout = f"{clean_stdout}\n\n=== pytest ===\n{pt_out.strip()}".strip()
            if pt_err.strip():
                clean_stdout = f"{clean_stdout}\n{pt_err.strip()}".strip()

    overall_ok = (
        error_msg is None
        and pytest_ok
        and (sample_p1_ok is not False)
        and (sample_p2_ok is not False)
    )

    return RunResult(
        mode=mode,
        ok=overall_ok,
        part1=p1,
        part1_ms=payload.get("part1_ms"),
        part2=p2,
        part2_ms=payload.get("part2_ms"),
        sample_p1_ok=sample_p1_ok,
        sample_p2_ok=sample_p2_ok,
        pytest_summary=pytest_summary,
        output=clean_stdout,
        error=error_msg,
    )
