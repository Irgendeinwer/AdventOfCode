import sys
from pathlib import Path

SAMPLE = r"""
rgbrgbrgbr
?rv
o??v???y
??bg?v??
??b?????
???
""".strip("\n")

SAMPLE2 = r"""
rro??
?g
?g???
??r?????
??g?
??
yy?v?o
???v
b?g??
?y??v?or
????r?o
??
?????
?r??v?r
""".strip("\n")

# Set expected sample answers to validate with [t] Test or pytest
SAMPLE_PART1 = 16
SAMPLE_PART2 = 16

def fits_period(known: list[tuple[int, str]], p: int) -> bool:
    pattern: list[str | None] = [None] * p
    for i, ch in known:
        slot = i % p
        if pattern[slot] is None:
            pattern[slot] = ch
        elif pattern[slot] != ch:
            return False
    return True


def min_instructions(line: str) -> int:
    trimmed = line.strip("?")
    if not trimmed:
        return 1

    known = [(i, ch) for i, ch in enumerate(trimmed) if ch != "?"]

    for p in range(1, len(trimmed) + 1):
        if fits_period(known, p):
            return p

    return len(trimmed)


def part1(data: str) -> int | str:
    return sum(min_instructions(line) for line in data.splitlines())


def part2(data: str) -> int | str:
    giant_barcode = "".join(data.splitlines())
    return min_instructions(giant_barcode)


def test_part1() -> None:
    if SAMPLE and SAMPLE_PART1 is not None:
        assert part1(SAMPLE.strip("\n")) == SAMPLE_PART1


def test_part2() -> None:
    if SAMPLE2 and SAMPLE_PART2 is not None:
        assert part2(SAMPLE2.strip("\n")) == SAMPLE_PART2


if __name__ == "__main__":
    default_input = Path(__file__).parents[2] / "inputs" / "2026" / "day04.txt"
    input_path = Path(sys.argv[1]) if len(sys.argv) > 1 else default_input
    data = input_path.read_text(encoding="utf-8").rstrip("\n")
    print("Part 1:", part1(data))
    print("Part 2:", part2(data))
