from __future__ import annotations

SAMPLE = r"""
57
57
55
57
76
78
57
45
43
78
43
76
43
78
57
45
57
76
43
43
76
""".strip("\n")

# Set expected sample answers to validate with [t] Test or pytest
SAMPLE_PART1 = 186276
SAMPLE_PART2 = 193050

def solve(data: str, reverse: bool) -> int:
    lines = data.splitlines()
    numbers = [int(line) for line in lines]

    counts = {}
    for num in numbers:
        counts[num] = counts.get(num, 0) + 1

    pairs = [(count, num) for num, count in counts.items()]
    pairs.sort(reverse=reverse)

    return pairs[0][1] * pairs[1][1] * pairs[2][1]

def part1(data: str) -> int | str:
    return solve(data, True)

def part2(data: str) -> int | str:
    return solve(data, False)


def test_part1() -> None:
    if SAMPLE and SAMPLE_PART1 is not None:
        assert part1(SAMPLE.strip("\n")) == SAMPLE_PART1


def test_part2() -> None:
    if SAMPLE and SAMPLE_PART2 is not None:
        assert part2(SAMPLE.strip("\n")) == SAMPLE_PART2


if __name__ == "__main__":
    from pathlib import Path
    import sys

    default_input = Path(__file__).parents[2] / "inputs" / "2026" / "day01.txt"
    input_path = Path(sys.argv[1]) if len(sys.argv) > 1 else default_input
    data = input_path.read_text(encoding="utf-8").rstrip("\n")
    print("Part 1:", part1(data))
    print("Part 2:", part2(data))
