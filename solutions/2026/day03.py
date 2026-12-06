import sys
from pathlib import Path

SAMPLE = r"""
#...#
.....
.....
.....
#...#
""".strip("\n")

# Set expected sample answers to validate with [t] Test or pytest
SAMPLE_PART1 = 1
SAMPLE_PART2 = 1


def part1(data: str) -> int | str:
    grid = data.splitlines()
    rows = len(grid)
    cols = len(grid[0])

    count = 0

    for r in range(rows):
        for d in range(1, min(rows - r, cols)):
            for c in range(cols - d):
                if grid[r][c] == '#' and grid[r][c + d] == '#':
                    if grid[r + d][c] == '#' and grid[r + d][c + d] == '#':
                        count += 1

    return count


def part2(data: str) -> int | str:
    grid = data.splitlines()
    rows = len(grid)
    cols = len(grid[0])

    trees = [(r, c) for r in range(rows) for c in range(cols) if grid[r][c] == '#']
    count = 0

    for i in range(len(trees)):
        r1, c1 = trees[i]
        max_r2 = r1 + c1

        for j in range(i + 1, len(trees)):
            r2, c2 = trees[j]
            if r2 > max_r2:
                break

            dc = c2 - c1
            if dc > 0 and r2 + dc < rows:
                dr = r2 - r1
                if grid[r2 + dc][c2 - dr] == '#' and grid[r1 + dc][c1 - dr] == '#':
                    count += 1

    return count


def test_part1() -> None:
    if SAMPLE and SAMPLE_PART1 is not None:
        assert part1(SAMPLE.strip("\n")) == SAMPLE_PART1


def test_part2() -> None:
    if SAMPLE and SAMPLE_PART2 is not None:
        assert part2(SAMPLE.strip("\n")) == SAMPLE_PART2


if __name__ == "__main__":
    default_input = Path(__file__).parents[2] / "inputs" / "2026" / "day03.txt"
    input_path = Path(sys.argv[1]) if len(sys.argv) > 1 else default_input
    data = input_path.read_text(encoding="utf-8").rstrip("\n")
    print("Part 1:", part1(data))
    print("Part 2:", part2(data))
