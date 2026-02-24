#!/usr/bin/env python3
"""Hydrological time-series assessment for WRIS-like datasets.

Expected input columns in CSV files:
- date (YYYY-MM-DD or parseable datetime)
- district
- station
- variable (rainfall|river_water_level|river_water_discharge)
- value

The script computes station-wise and district-wise assessment statistics and
exports an Excel workbook and JPEG charts.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import matplotlib.pyplot as plt
import pandas as pd

VARIABLE_ALIASES = {
    "rainfall": "rainfall",
    "rain": "rainfall",
    "river water level": "river_water_level",
    "water level": "river_water_level",
    "level": "river_water_level",
    "river water discharge": "river_water_discharge",
    "discharge": "river_water_discharge",
    "flow": "river_water_discharge",
}

TARGET_DISTRICTS = {
    "chennai",
    "tiruvallur",
    "kancheepuram",
    "chengalpattu",
    "ranipet",
    "tiruvannamalai",
    "vellore",
}


@dataclass
class Thresholds:
    flood_q: float = 0.95
    low_q: float = 0.10


def normalize_variable(name: str) -> str:
    key = str(name).strip().lower().replace("_", " ")
    return VARIABLE_ALIASES.get(key, key.replace(" ", "_"))


def load_input_csvs(input_dir: Path) -> pd.DataFrame:
    csvs = sorted(input_dir.glob("*.csv"))
    if not csvs:
        raise FileNotFoundError(f"No CSV files found in {input_dir}")

    frames = []
    for csv_path in csvs:
        df = pd.read_csv(csv_path)
        missing = {"date", "district", "station", "variable", "value"} - set(df.columns)
        if missing:
            raise ValueError(f"Missing columns {missing} in {csv_path}")
        frames.append(df)

    data = pd.concat(frames, ignore_index=True)
    data["date"] = pd.to_datetime(data["date"], errors="coerce")
    data = data.dropna(subset=["date", "value"]).copy()
    data["district"] = data["district"].astype(str).str.strip()
    data["station"] = data["station"].astype(str).str.strip()
    data["variable"] = data["variable"].map(normalize_variable)
    data["district_lc"] = data["district"].str.lower()
    data = data[data["district_lc"].isin(TARGET_DISTRICTS)].copy()
    data = data[(data["date"].dt.year >= 2011) & (data["date"].dt.year <= 2026)]
    data["year"] = data["date"].dt.year
    data["month"] = data["date"].dt.month
    return data


def safe_mode(series: pd.Series):
    m = series.mode(dropna=True)
    return m.iloc[0] if len(m) else None


def compute_group_stats(group: pd.DataFrame, thresholds: Thresholds) -> pd.Series:
    values = pd.to_numeric(group["value"], errors="coerce").dropna()
    if values.empty:
        return pd.Series(dtype="float64")

    flood_thr = values.quantile(thresholds.flood_q)
    low_thr = values.quantile(thresholds.low_q)
    peaks = values[values >= flood_thr]
    lows = values[values <= low_thr]

    return pd.Series(
        {
            "records": int(values.count()),
            "min": float(values.min()),
            "max": float(values.max()),
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std(ddof=1)) if values.count() > 1 else 0.0,
            "p90": float(values.quantile(0.90)),
            "p95": float(flood_thr),
            "p10": float(low_thr),
            "peak_count": int(peaks.count()),
            "peak_mean": float(peaks.mean()) if len(peaks) else None,
            "low_count": int(lows.count()),
            "low_mean": float(lows.mean()) if len(lows) else None,
            "peak_to_mean_ratio": float(values.max() / values.mean()) if values.mean() else None,
            "cv": float(values.std(ddof=1) / values.mean()) if values.count() > 1 and values.mean() else None,
            "year_of_max": int(group.loc[group["value"].idxmax(), "year"]),
            "year_of_min": int(group.loc[group["value"].idxmin(), "year"]),
            "month_of_max_mode": safe_mode(group.loc[group["value"] == values.max(), "month"]),
            "month_of_min_mode": safe_mode(group.loc[group["value"] == values.min(), "month"]),
        }
    )


def make_plots(data: pd.DataFrame, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []

    for (district, station, variable), g in data.groupby(["district", "station", "variable"]):
        ts = g.sort_values("date")
        fig, ax = plt.subplots(figsize=(12, 4))
        ax.plot(ts["date"], ts["value"], linewidth=0.8)
        ax.set_title(f"{district} | {station} | {variable}")
        ax.set_xlabel("Date")
        ax.set_ylabel("Value")
        ax.grid(True, alpha=0.3)
        fname = f"{district}_{station}_{variable}.jpg".replace(" ", "_").replace("/", "-")
        fpath = out_dir / fname
        fig.tight_layout()
        fig.savefig(fpath, format="jpeg", dpi=180)
        plt.close(fig)
        created.append(fpath)

    return created


def annual_extremes(data: pd.DataFrame) -> pd.DataFrame:
    grouped = data.groupby(["district", "station", "variable", "year"], as_index=False)
    out = grouped["value"].agg(["min", "max", "mean"]).reset_index()
    out = out.rename(columns={"min": "annual_min", "max": "annual_max", "mean": "annual_mean"})
    return out


def write_excel(data: pd.DataFrame, out_excel: Path, thresholds: Thresholds) -> None:
    station_summary = (
        data.groupby(["district", "station", "variable"]) 
        .apply(lambda g: compute_group_stats(g, thresholds))
        .reset_index()
    )

    district_summary = (
        data.groupby(["district", "variable"])
        .apply(lambda g: compute_group_stats(g, thresholds))
        .reset_index()
    )

    ann = annual_extremes(data)

    with pd.ExcelWriter(out_excel, engine="openpyxl") as xw:
        data.sort_values(["district", "station", "variable", "date"]).to_excel(xw, sheet_name="raw_data", index=False)
        station_summary.to_excel(xw, sheet_name="station_summary", index=False)
        district_summary.to_excel(xw, sheet_name="district_summary", index=False)
        ann.to_excel(xw, sheet_name="annual_extremes", index=False)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Assess WRIS hydrological time-series CSV files.")
    p.add_argument("--input-dir", type=Path, required=True, help="Directory with input CSV files")
    p.add_argument("--output-dir", type=Path, default=Path("outputs"), help="Output directory")
    p.add_argument("--flood-quantile", type=float, default=0.95, help="Quantile for flood/peak threshold")
    p.add_argument("--low-quantile", type=float, default=0.10, help="Quantile for low-flow threshold")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    data = load_input_csvs(args.input_dir)
    if data.empty:
        raise RuntimeError("No usable records after filters (district + year + non-null values).")

    thresholds = Thresholds(flood_q=args.flood_quantile, low_q=args.low_quantile)
    excel_path = args.output_dir / "wris_hydrological_assessment.xlsx"
    write_excel(data, excel_path, thresholds)
    plot_paths = make_plots(data, args.output_dir / "plots")

    print(f"Saved workbook: {excel_path}")
    print(f"Saved {len(plot_paths)} plot(s) in {args.output_dir / 'plots'}")


if __name__ == "__main__":
    main()
