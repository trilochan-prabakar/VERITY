"""Small, dependency-free benchmark for VERITY's all-pairs comparison cost.

Run from the repository root:
    python benchmarks/benchmark_comparisons.py

This is a local measurement aid, not a performance guarantee. Results depend
on Python version, hardware, and available memory.
"""
from time import perf_counter
import tracemalloc

from verity.models import TimestampInterval
from verity.pipeline import build_comparisons


def main() -> None:
    print("events,pairs,elapsed_seconds,peak_mib")
    for count in (100, 250, 500):
        intervals = [
            (f"event-{index}", TimestampInterval(index * 10, index * 10 + 4))
            for index in range(count)
        ]
        tracemalloc.start()
        started = perf_counter()
        pairs = build_comparisons(intervals)
        elapsed = perf_counter() - started
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print(f"{count},{len(pairs)},{elapsed:.6f},{peak_bytes / (1024 * 1024):.2f}")


if __name__ == "__main__":
    main()
