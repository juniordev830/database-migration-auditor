"""Measure offline static analysis of synthetic migrations (no databases)."""
from pathlib import Path
import json
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from advanced_audit import render
from migration_plan import load_migrations, audit_plan


def main():
    with TemporaryDirectory() as folder:
        file = Path(folder) / "V1__synthetic.sql"
        for size in (100, 1000, 5000):
            file.write_text("SELECT 1;\n" * size, encoding="utf-8")
            samples = []
            for repetition in range(6):
                start = perf_counter()
                report = render(audit_plan(load_migrations([str(file)])), "counts")
                if json.loads(report)["total"] != size:
                    raise AssertionError("unexpected number of findings")
                if repetition:
                    samples.append((perf_counter() - start) * 1000)
            print(f"{size} statements: {median(samples):.2f} ms median (5 samples)")


if __name__ == "__main__":
    main()
