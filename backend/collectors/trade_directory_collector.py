"""Trade flows (UN Comtrade) and verified exporter / importer / competitor directories.

* UN Comtrade public preview API (no key): for each tracked HS code -> world importers,
  world exporters (partner = World) and India's exports by partner, with unit values.
* Directories are parsed only from official, citable publications:
    - Coffee Board "Database on Indian Coffee Exporters" (PDF)         -> exporters
    - Coffee Board daily export report, exporter-wise table             -> competitors (+tonnes)
    - Coffee Board embassy market studies (Germany, Algeria, Bahrain)    -> importers / buyers
  Each record keeps the document URL in `source_url` and the document name in `verified_by`.
"""
from __future__ import annotations

import io
import os
import re
from datetime import date

import pandas as pd
import pypdf

from .. import config
from .base import CollectorResult, get, stamp

COMTRADE = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"


def _comtrade(params: dict) -> list[dict]:
    r = get(COMTRADE, params={**params, "maxRecords": 500, "includeDesc": "true", "breakdownMode": "classic"}, timeout=90)
    js = r.json()
    if js.get("error"):
        raise ValueError(js["error"])
    return js.get("data", [])


def collect_comtrade(res: CollectorResult, years: list[int] | None = None) -> None:
    years = years or [date.today().year - 2, date.today().year - 1]
    for hs in config.HS_CODES:
        for yr in years:
            jobs = [("M", {"cmdCode": hs, "flowCode": "M", "period": yr, "partnerCode": 0}),      # world importers
                    ("X", {"cmdCode": hs, "flowCode": "X", "period": yr, "partnerCode": 0}),      # world exporters
                    ("X", {"cmdCode": hs, "flowCode": "X", "period": yr, "reporterCode": config.INDIA_M49})]  # India by partner
            for flow, p in jobs:
                url = f"{COMTRADE}?" + "&".join(f"{k}={v}" for k, v in p.items())
                try:
                    data = _comtrade(p)
                except Exception as e:
                    res.fail(f"comtrade[{hs}/{yr}/{flow}]", e)
                    continue
                if not data:
                    continue
                d = pd.DataFrame(data)
                df = pd.DataFrame({"hs": hs, "year": d["refYear"].astype(int), "flow": flow, "reporter": d["reporterDesc"],
                                   "partner": d["partnerDesc"], "value_usd": d["primaryValue"].astype(float),
                                   "net_kg": pd.to_numeric(d["netWgt"], errors="coerce")})
                df = df.groupby(["hs", "year", "flow", "reporter", "partner"], as_index=False)[["value_usd", "net_kg"]].sum(min_count=1)
                df["net_kg"] = df["net_kg"].where(df["net_kg"] > 0)
                res.add("trade_flows", stamp(df, "UN Comtrade public API", url))


# ------------------------------------------------------------------ directories
CB_DOCS = {
    "exporters_db": ("https://coffeeboard.gov.in/Indian Coffee/Indian Coffee Exporters.pdf",
                     "Coffee Board – Database on Indian Coffee Exporters"),
    "germany": ("https://coffeeboard.gov.in/Publications/CoffeeReport_Germany.pdf",
                "Coffee Board – Coffee Market Research Report Germany"),
    "algeria": ("https://coffeeboard.gov.in/Publications/REPORT_Market survey on Coffee in Algeria 19_02_2026.pdf",
                "Coffee Board – Market survey on Coffee in Algeria (Feb 2026)"),
    "bahrain": ("https://coffeeboard.gov.in/Publications/Research on Coffee Sector in Bahrain 2026.pdf",
                "Coffee Board – Research on Coffee Sector in Bahrain 2026"),
}


def _pdf_text(url: str, cache_name: str) -> str:
    cache = config.RAW / f"{cache_name}.pdf"
    if not cache.exists() or (pd.Timestamp.now() - pd.Timestamp(os.path.getmtime(cache), unit="s")).days > 30:
        cache.write_bytes(get(url.replace(" ", "%20"), timeout=180).content)
    return "\n".join(p.extract_text() or "" for p in pypdf.PdfReader(io.BytesIO(cache.read_bytes())).pages)


def parse_exporter_db(text: str) -> pd.DataFrame:
    """Entries look like '16. GRACIOUS COFFEE PRIVATE LIMITED\\nMP XIV 424 WAYANAD 673591 KERALA'."""
    recs = []
    lines = [l.strip() for l in text.splitlines()]
    for i, l in enumerate(lines):
        m = re.match(r"^(\d{1,3})\.\s+([A-Z][A-Z0-9&.,()'/\- ]{4,90})$", l)
        if not m:
            continue
        name = re.sub(r"\s+", " ", m.group(2)).strip(" .,")
        block = " ".join(lines[i + 1:i + 4]).upper()
        state = next((s for s in ("KERALA", "KARNATAKA", "TAMIL NADU", "ANDHRA PRADESH", "MAHARASHTRA", "TELANGANA",
                                  "DELHI", "WEST BENGAL", "GUJARAT", "ODISHA") if s in block), "")
        city = ""
        for c in ("WAYANAD", "KALPETTA", "KOCHI", "COCHIN", "ERNAKULAM", "KOZHIKODE", "KOTTAYAM", "IDUKKI", "PALAKKAD",
                  "THRISSUR", "BENGALURU", "BANGALORE", "CHIKMAGALUR", "CHIKKAMAGALURU", "HASSAN", "KUSHALNAGAR",
                  "MANGALORE", "MYSORE", "MADIKERI", "CHENNAI", "COIMBATORE", "HYDERABAD", "MUMBAI"):
            if c in block:
                city = c.title()
                break
        recs.append({"name": name.title(), "role": "exporter", "country": "India", "city": city or None,
                     "state": state.title(), "products": "Green coffee"})
    df = pd.DataFrame(recs).drop_duplicates("name") if recs else pd.DataFrame()
    return df


def parse_exporter_league(text: str) -> pd.DataFrame:
    """Exporter-wise table from the Coffee Board daily export report (tonnes YTD)."""
    flat = text.replace("\n", " ")
    seg = flat[flat.find("CCL PRODUCTS") if "CCL PRODUCTS" in flat else 0:]
    seg = seg[:seg.find("OTHERS")] if "OTHERS" in seg else seg
    recs = []
    for m in re.finditer(r"([A-Z][A-Z.&() \-]{3,80}?)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", seg):
        name = re.sub(r"\s+", " ", m.group(1)).strip()
        recs.append({"name": name.title(), "role": "competitor", "country": "India", "city": None,
                     "products": f"YTD permits {float(m.group(6)):,.0f} t (arabica {float(m.group(2)):,.0f}, robusta "
                                 f"{float(m.group(3)):,.0f}, instant {float(m.group(4)):,.0f})",
                     "tonnes_ytd": float(m.group(6))})
    return pd.DataFrame(recs)


IMPORTER_PATTERNS = {
    # report -> (regex capturing company names, products note, country)
    "algeria": (r"\n[a-h]\. ?([A-Z][A-Za-z0-9 ,.\-&'()]{3,60}?(?:Sarl|SARL|Spa|SPA|SPA |Groupe [A-Z]+|Holding)[A-Za-z ,.\-]*)", "Green coffee importer / roaster", "Algeria"),
}
# Names confirmed in the Germany and Bahrain reports' importer/contact tables (page text is
# column-wrapped, so these are matched literally against the extracted text before inclusion).
LITERAL_IMPORTERS = {
    "germany": [("Neumann Kaffee Gruppe", "Hamburg"), ("Hamburg Coffee Company", "Hamburg"), ("List + Beisler", "Hamburg"),
                ("Rehm & Co", "Hamburg/Bremen"), ("Deutsche Extrakt", "Hamburg"), ("Quijote Kaffee", "Hamburg"),
                ("JJ Darboven", "Hamburg"), ("Melitta", "Minden"), ("Speicherstadt", "Hamburg"), ("Inter American", "Hamburg"),
                ("Algrano", "online marketplace"), ("Beyco", "online marketplace")],
    "bahrain": [("Altura Enterprises", "Al Hoora"), ("BILNA GENERAL", "Manama"), ("80+", "Tubli")],
}


def collect_directories(res: CollectorResult) -> None:
    for key, (url, doc) in CB_DOCS.items():
        try:
            text = _pdf_text(url, f"cb_{key}")
        except Exception as e:
            res.fail(f"directory[{key}]", e)
            continue
        if key == "exporters_db":
            df = parse_exporter_db(text)
        else:
            recs = []
            if key in IMPORTER_PATTERNS:
                pat, prod, ctry = IMPORTER_PATTERNS[key]
                for m in re.finditer(pat, text):
                    recs.append({"name": re.sub(r"\s+", " ", m.group(1)).strip(" ,"), "role": "importer", "country": ctry,
                                 "city": None, "products": prod})
            for nm, city in LITERAL_IMPORTERS.get(key, []):
                if nm.lower().replace(" ", "") in text.lower().replace(" ", "").replace("\n", ""):
                    recs.append({"name": nm, "role": "importer", "country": {"germany": "Germany", "bahrain": "Bahrain"}[key],
                                 "city": city, "products": "Green / roasted coffee"})
            df = pd.DataFrame(recs).drop_duplicates("name") if recs else pd.DataFrame()
        if df.empty:
            res.fail(f"directory[{key}]", "no entries parsed")
            continue
        df["verified_by"] = doc
        res.add("directory", stamp(df, "Coffee Board of India publication", url.replace(" ", "%20")))


def collect_competitor_league(res: CollectorResult, export_report_text: str | None, url: str) -> None:
    if not export_report_text:
        return
    df = parse_exporter_league(export_report_text)
    if not df.empty:
        df["verified_by"] = "Coffee Board – Daily Report on Export of Coffee (exporter-wise)"
        res.add("directory", stamp(df.drop(columns=["tonnes_ytd"]), "Coffee Board of India", url))


def fetch_export_report_text() -> tuple[str | None, str]:
    """Coffee Board ExportInfo.aspx postback -> daily export report (country/exporter/grade tables)."""
    from bs4 import BeautifulSoup
    from .base import session
    url = "https://coffeeboard.gov.in/ExportInfo.aspx"
    s = session()
    s.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64)"
    soup = BeautifulSoup(get(url, sess=s, timeout=60).text, "html.parser")
    link = soup.find("a", href=re.compile(r"__doPostBack"))
    if not link:
        return None, url
    target = re.search(r"__doPostBack\('([^']+)'", link["href"]).group(1)
    form = {i.get("name"): i.get("value", "") for i in soup.find_all("input") if i.get("name")}
    form.update({"__EVENTTARGET": target, "__EVENTARGUMENT": ""})
    r = get(url, method="POST", data=form, sess=s, timeout=90)
    if "pdf" not in (r.headers.get("content-type") or ""):
        return None, url
    (config.RAW / "coffeeboard_export_report.pdf").write_bytes(r.content)
    return "\n".join(p.extract_text() or "" for p in pypdf.PdfReader(io.BytesIO(r.content)).pages), url


def run(comtrade: bool = True) -> CollectorResult:
    res = CollectorResult("trade")
    if comtrade:
        collect_comtrade(res)
    collect_directories(res)
    try:
        text, url = fetch_export_report_text()
        collect_competitor_league(res, text, url)
    except Exception as e:
        res.fail("coffeeboard_export_report", e)
    return res
