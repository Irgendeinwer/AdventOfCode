from __future__ import annotations

def part1(data: str) -> int | str:
    COLORS = "roygbv"
    pos = 0
    
    for char in data:
        pos += 1
        while COLORS[pos % 6] != char:
            pos += 1
    
    return pos


def part2(data: str) -> int | str:
    rearranged = "".join(c * data.count(c) for c in "rvbgyo")
    return part1(rearranged)

if __name__ == "__main__":
    from pathlib import Path
    import sys

    default_input = Path(__file__).parents[2] / "inputs" / "2026" / "day02.txt"
    input_path = Path(sys.argv[1]) if len(sys.argv) > 1 else default_input
    data = input_path.read_text(encoding="utf-8").rstrip("\n")
    print("Part 1:", part1(data))
    print("Part 2:", part2(data))
