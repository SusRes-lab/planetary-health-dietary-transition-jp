"""Compare recalculated CSV results with the reference data."""

import argparse
from pathlib import Path
import pandas as pd


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    module = Path(__file__).resolve().parents[1]
    parser.add_argument("--out", type=Path, default=module / "output")
    args = parser.parse_args()
    references = sorted((module / "source_data").glob("*.csv"))
    assert references, "Missing reference data"
    for reference in references:
        actual = pd.read_csv(args.out / reference.name, keep_default_na=True)
        expected = pd.read_csv(reference, keep_default_na=True)
        pd.testing.assert_frame_equal(actual, expected, check_dtype=False, rtol=1e-8, atol=1e-8)
    print(f"Matched {len(references)} source-data files.")
    for figure in ["Figure_3", *(f"Figure_S{i}" for i in range(2, 7))]:
        for ext in ("png", "pdf", "svg"):
            image = args.out / f"{figure}.{ext}"
            if not image.is_file() or not image.stat().st_size:
                raise FileNotFoundError(image)
    print("Found all six figures in PNG, PDF, and SVG.")


if __name__ == "__main__":
    main()
