"""Pull official UN Comtrade (public preview, no key) trade data for coffee HS codes."""
import time, json, os
import pandas as pd
import comtradeapicall as ct

OUT = os.path.join(os.path.dirname(__file__), "..", "data")
INDIA = "699"

def pull(name, **kw):
    for attempt in range(4):
        try:
            df = ct.previewFinalData(typeCode="C", freqCode="A", clCode="HS", maxRecords=500,
                                     format_output="JSON", breakdownMode="classic",
                                     countOnly=None, includeDesc=True, proxy_url=os.environ.get("HTTPS_PROXY"), **kw)
            if df is not None and len(df):
                df.to_csv(os.path.join(OUT, f"{name}.csv"), index=False)
                print(name, len(df)); return df
            print(name, "empty")
        except Exception as e:
            print(name, "err", e)
        time.sleep(6)
    return None

jobs = {
  # India green coffee (not roasted, not decaf) exports by partner, 5 yrs
  "india_x_090111_by_partner": dict(reporterCode=INDIA, period="2020,2021,2022,2023,2024", partnerCode=None,
                                    partner2Code=None, cmdCode="090111", flowCode="X", customsCode=None, motCode=None),
  # India exports: total by coffee product line
  "india_x_coffee_lines_world": dict(reporterCode=INDIA, period="2022,2023,2024", partnerCode="0", partner2Code=None,
                                     cmdCode="090111,090112,090121,090122,210111,210112", flowCode="X", customsCode=None, motCode=None),
  # Global importers of green coffee (reporter = every country, partner = World)
  "world_m_090111": dict(reporterCode=None, period="2024", partnerCode="0", partner2Code=None,
                         cmdCode="090111", flowCode="M", customsCode=None, motCode=None),
  "world_m_090111_2023": dict(reporterCode=None, period="2023", partnerCode="0", partner2Code=None,
                         cmdCode="090111", flowCode="M", customsCode=None, motCode=None),
  # Global exporters of green coffee
  "world_x_090111": dict(reporterCode=None, period="2024", partnerCode="0", partner2Code=None,
                         cmdCode="090111", flowCode="X", customsCode=None, motCode=None),
  "world_x_090111_2023": dict(reporterCode=None, period="2023", partnerCode="0", partner2Code=None,
                         cmdCode="090111", flowCode="X", customsCode=None, motCode=None),
  # Who buys from India, seen from importer side (mirror): Italy, Germany, Russia, Belgium imports from India
  "mirror_m_from_india_2024": dict(reporterCode=None, period="2024", partnerCode=INDIA, partner2Code=None,
                         cmdCode="090111", flowCode="M", customsCode=None, motCode=None),
  # India exports 2025 if released
  "india_x_090111_2025": dict(reporterCode=INDIA, period="2025", partnerCode=None, partner2Code=None,
                         cmdCode="090111", flowCode="X", customsCode=None, motCode=None),
}
# preview API allows one period per call -> per-year jobs
for y in ["2020","2021","2022","2023","2024"]:
    jobs[f"india_x_090111_by_partner_{y}"] = dict(jobs["india_x_090111_by_partner"], period=y)
for y in ["2023","2024","2025"]:
    jobs[f"india_x_coffee_lines_world_{y}"] = dict(jobs["india_x_coffee_lines_world"], period=y)
del jobs["india_x_090111_by_partner"], jobs["india_x_coffee_lines_world"]
import sys
only = sys.argv[1:]
for n, kw in jobs.items():
    if only and not any(n.startswith(o) for o in only): continue
    pull(n, **kw); time.sleep(4)
