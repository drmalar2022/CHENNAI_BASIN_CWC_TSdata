# CHENNAI_BASIN_CWC_TSdata

Hydrological time-series assessment workflow for WRIS exports.

## Important note about data fetch
In this execution environment, outbound access to `indiawris.gov.in` is blocked, so direct automated download from the WRIS portal cannot be completed here.

To complete end-to-end processing:
1. Export WRIS time-series data from <https://indiawris.gov.in/wris/#/timeseriesdata>
2. Save CSV files in `input_data/` with columns:
   - `date`
   - `district`
   - `station`
   - `variable` (`rainfall`, `river water level`, `river water discharge`)
   - `value`
3. Run:

```bash
python wris_assessment.py --input-dir input_data --output-dir outputs
```

The script filters to:
- districts: Chennai, Tiruvallur, Kancheepuram, Chengalpattu, Ranipet, Tiruvannamalai, Vellore
- years: 2011 to 2026

## Outputs
- Excel workbook: `outputs/wris_hydrological_assessment.xlsx`
  - `raw_data`
  - `station_summary`
  - `district_summary`
  - `annual_extremes`
- JPEG plots (station + variable wise): `outputs/plots/*.jpg`

## Hydrological assessment metrics
For each district/variable and station/variable combination:
- Min, max, mean, median, standard deviation
- P90, P95 (flood/peak threshold), P10 (low-flow threshold)
- Peak count and peak mean (`>= P95`)
- Low count and low mean (`<= P10`)
- Peak-to-mean ratio and coefficient of variation
- Year/month occurrence for min and max
