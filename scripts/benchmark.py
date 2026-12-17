"""Time three end-to-end report builds on generated links, excluding imports."""
import statistics
import tempfile
import time
from pathlib import Path

from reel_notebook import build


def main():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        source = root/"links.txt"
        source.write_text("\n".join(f"https://instagram.com/reel/demo{i%900}" for i in range(1000)))
        times = []
        for run in range(3):
            start = time.perf_counter()
            report = build([source], root/str(run))
            times.append(time.perf_counter() - start)
            if len(report["items"]) != 900 or report["duplicates"] != 100:
                raise RuntimeError("unexpected totals")
        print(f"1000 input / 900 unique / 100 repeats / 3 builds / median {statistics.median(times):.3f}s")


if __name__ == "__main__":
    main()
