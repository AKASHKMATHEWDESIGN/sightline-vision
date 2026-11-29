"""All-India mandi & commodity-board prices.

Sources
  * data.gov.in Agmarknet API: current daily prices (resource 9ef84268…) for every state,
    district and market, all commodities, plus variety-wise history (resource 35985678…).
  * Spices Board of India: daily small-cardamom e-auctions (Puttady / Bodinayakanur),
    including lots and arrivals in kg.
  * Coffee Board of India: Daily Coffee Market Report PDF (ICE Arabica/Robusta as reported in
    India, ICO indicators, differentials, Karnataka raw coffee prices, ₹/US$).
  * Rubber Board / Tea Board: best-effort HTML table readers (their portals frequently refuse
    non-Indian traffic; failures are logged, never filled in).
"""
from __future__ import annotations

import io
import re
from datetime import date, datetime, timedelta

import pandas as pd
import pypdf
from bs4 import BeautifulSoup

from .. import config
from .base import CollectorResult, get, session, stamp

AGMARK_URL = "https://api.data.gov.in/resource/{rid}"
ALL_STATES = [
    "Andaman and Nicobar", "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chandigarh", "Chattisgarh",
    "Dadra and Nagar Haveli", "Daman and Diu", "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jammu and Kashmir",
    "Jharkhand", "Karnataka", "Kerala", "Ladakh", "Lakshadweep", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya",
    "Mizoram", "Nagaland", "NCT of Delhi", "Odisha", "Pondicherry", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu",
    "Telangana", "Tripura", "Uttar Pradesh", "Uttrakhand", "West Bengal",
]


def _num(v):
    try:
        x = float(str(v).replace(",", "").strip())
        return x if x == x else None
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ Agmarknet / data.gov.in
def _agmark_page(rid: str, filters: dict, offset: int, limit: int) -> dict:
    params = {"api-key": config.DATA_GOV_IN_API_KEY, "format": "json", "offset": offset, "limit": limit}
    for k, v in filters.items():
        params[f"filters[{k}]"] = v
    return get(AGMARK_URL.format(rid=rid), params=params, timeout=60).json()


def _normalise_agmark(records: list[dict], url: str) -> pd.DataFrame:
    if not records:
        return pd.DataFrame()
    df = pd.DataFrame(records)
    df.columns = [c.lower() for c in df.columns]
    out = pd.DataFrame({
        "state": df.get("state"), "district": df.get("district"), "market": df.get("market"),
        "commodity": df.get("commodity"), "variety": df.get("variety"), "grade": df.get("grade"),
        "date": pd.to_datetime(df.get("arrival_date"), format="%d/%m/%Y", errors="coerce"),
        "min_price": df.get("min_price").map(_num), "max_price": df.get("max_price").map(_num),
        "modal_price": df.get("modal_price").map(_num),
    })
    out["unit"] = "₹/quintal"
    return stamp(out, "Agmarknet via data.gov.in", url)


def collect_agmarknet(res: CollectorResult, states: list[str] | None = None, max_rows_per_state: int = 5000) -> None:
    states = states or ALL_STATES
    sample = config.DATA_GOV_IN_API_KEY == config.DATA_GOV_SAMPLE_KEY
    limit = 10 if sample else 1000
    if sample:
        res.notes.append("data.gov.in sample key in use (10 rows/request): set DATA_GOV_IN_API_KEY for full coverage")
        max_rows_per_state = min(max_rows_per_state, 200)
    url = AGMARK_URL.format(rid=config.AGMARK_CURRENT)
    for st in states:
        rows, offset = [], 0
        try:
            while offset < max_rows_per_state:
                js = _agmark_page(config.AGMARK_CURRENT, {"state.keyword": st}, offset, limit)
                recs = js.get("records", [])
                rows += recs
                total = int(js.get("total", 0) or 0)
                offset += limit
                if not recs or offset >= total:
                    break
            res.add("mandi", _normalise_agmark(rows, url))
        except Exception as e:  # network refusal, quota, schema change
            res.fail(f"agmarknet[{st}]", e)
            if "Connection" in type(e).__name__ or "reset" in str(e).lower():
                res.notes.append("data.gov.in refused the connection (often geo/IP filtering); keeping last snapshot")
                break


def collect_agmarknet_history(res: CollectorResult, commodity: str, state: str, days: int = 365) -> None:
    """Back-fill one commodity/state from the variety-wise history resource, day by day."""
    url = AGMARK_URL.format(rid=config.AGMARK_HISTORY)
    rows = []
    for d in range(days):
        day = (date.today() - timedelta(days=d)).strftime("%d/%m/%Y")
        try:
            js = _agmark_page(config.AGMARK_HISTORY, {"State": state, "Commodity": commodity, "Arrival_Date": day}, 0, 1000)
            rows += js.get("records", [])
        except Exception as e:
            res.fail(f"agmark_history[{commodity}/{state}]", e)
            break
    res.add("mandi", _normalise_agmark(rows, url))


# ------------------------------------------------------------------ Spices Board cardamom
# Small cardamom e-auctions (Puttady, Kerala / Bodinayakanur, TN) publish lots, arrivals and
# prices per auction. (The large-cardamom page is a Sikkim spot list without arrivals, so it is
# deliberately not forced through the auction schema.)
SPICES_URLS = {
    "small": "https://www.indianspices.com/marketing/price/domestic/daily-price-small.html",
}


def parse_spices_table(html: str, series: str, url: str) -> pd.DataFrame:
    k = html.find("Date of Auction")
    if k > 0:   # isolate the auction <table> (pages carry ~1.5 MB of unrelated markup)
        a = html.rfind("<table", 0, k)
        b = html.find("</table>", k)
        if a >= 0 and b > 0:
            html = html[a:b + 8]
    soup = BeautifulSoup(html, "html.parser")
    for t in soup.find_all("table"):
        head = [c.get_text(" ", strip=True).lower() for c in t.find("tr").find_all(["th", "td"])] if t.find("tr") else []
        if not any("auction" in h for h in head) or not any("avg" in h for h in head):
            continue
        idx = {k: next((i for i, h in enumerate(head) if k in h), None) for k in
               ("date", "auctioneer", "lots", "arrived", "sold", "max", "min", "avg")}
        recs = []
        for tr in t.find_all("tr")[1:]:
            c = [x.get_text(" ", strip=True) for x in tr.find_all("td")]
            if len(c) < len(head):
                continue
            g = lambda k: c[idx[k]] if idx[k] is not None else None
            recs.append({"date": pd.to_datetime(g("date"), format="%d-%b-%Y", errors="coerce"), "auctioneer": g("auctioneer"),
                         "lots": _num(g("lots")), "arrived_kg": _num(g("arrived")), "sold_kg": _num(g("sold")),
                         "max_price": _num(g("max")), "min_price": _num(g("min")), "avg_price": _num(g("avg"))})
        df = pd.DataFrame(recs)
        if not df.empty:
            df["series_id"] = f"CARDAMOM_{series.upper()}"
            df["unit"] = "₹/kg"
            return stamp(df, "Spices Board of India e-auction", url)
    return pd.DataFrame()


def collect_spices_history(res: CollectorResult, start: date, series: str = "small", pages_per_run: int = 40,
                           workers: int = 3) -> None:
    """Resumable back-fill of the auction archive (GET ?d1=YYYY-MM-DD&d2=…&page=N, ~10 auctions/page,
    newest first). The window [d1, d2] is frozen in data/derived/backfill_state.json so page numbers
    stay stable across runs; each run fetches the next `pages_per_run` pages (the portal answers a
    page in ~15 s, so the archive is completed over a few scheduled runs instead of one long job)."""
    import json
    from concurrent.futures import ThreadPoolExecutor

    state_f = config.DERIVED / "backfill_state.json"
    state = json.loads(state_f.read_text()) if state_f.exists() else {}
    st = state.get(f"spices_{series}") or {"d1": start.isoformat(), "d2": date.today().isoformat(), "next_page": 1,
                                           "done": False}
    if st.get("done"):
        return
    url = SPICES_URLS[series]
    pages = list(range(st["next_page"], st["next_page"] + pages_per_run))

    def fetch(page: int):
        try:
            html = get(url, params={"d1": st["d1"], "d2": st["d2"], "page": page}, timeout=150).text
            return page, html, None
        except Exception as e:  # noqa: BLE001
            return page, None, e

    frames, last_ok, done = [], st["next_page"] - 1, False
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for page, html, err in ex.map(fetch, pages):
            if err is not None:
                res.fail(f"spices_history[{series} p{page}]", err)
                break
            df = parse_spices_table(html, series, f"{url}?d1={st['d1']}&d2={st['d2']}&page={page}")
            if df.empty:
                done = True
                break
            frames.append(df)
            last_ok = page
            if f"page={page + 1}" not in html:
                done = True
                break
    if frames:
        res.add("auction", pd.concat(frames, ignore_index=True))
    st.update(next_page=last_ok + 1, done=done, last_run=date.today().isoformat())
    state[f"spices_{series}"] = st
    state_f.write_text(json.dumps(state, indent=1))
    res.notes.append(f"spices {series} back-fill: pages {pages[0]}–{last_ok} of window {st['d1']}..{st['d2']}"
                     + (" (complete)" if done else " (continues next run)"))


def collect_spices(res: CollectorResult) -> None:
    for series, url in SPICES_URLS.items():
        try:
            df = parse_spices_table(get(url, timeout=90).text, series, url)
            if df.empty:
                res.fail(f"spices[{series}]", "auction table not found (layout change?)")
            res.add("auction", df)
        except Exception as e:
            res.fail(f"spices[{series}]", e)


def auctions_to_daily(auction: pd.DataFrame) -> pd.DataFrame:
    """Volume-weighted daily series from individual auctions (for charts/engine)."""
    if auction.empty:
        return pd.DataFrame()
    a = auction.copy()
    a["w"] = a["sold_kg"].fillna(a["arrived_kg"]).fillna(1.0)
    a["pw"] = a["avg_price"] * a["w"]
    g = a.groupby(["series_id", "date"]).agg(high=("max_price", "max"), low=("min_price", "min"), pw=("pw", "sum"),
                                             w=("w", "sum"), arrivals_kg=("arrived_kg", "sum"),
                                             source_url=("source_url", "last")).reset_index()
    g["close"] = g.pw / g.w
    g["open"] = g["close"]
    g["volume"] = g["arrivals_kg"]
    g["unit"], g["currency"] = "₹/kg", "INR"
    return stamp(g[["series_id", "date", "open", "high", "low", "close", "volume", "unit", "currency", "source_url"]],
                 "Spices Board of India e-auction (volume-weighted)", SPICES_URLS["small"])


# ------------------------------------------------------------------ Coffee Board daily report
CB_MARKET = "https://coffeeboard.gov.in/Market_Info.aspx"


def fetch_coffeeboard_pdf() -> tuple[bytes, str]:
    s = session()
    s.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64)"
    page = get(CB_MARKET, sess=s, timeout=60)
    soup = BeautifulSoup(page.text, "html.parser")
    form = {i.get("name"): i.get("value", "") for i in soup.find_all("input") if i.get("name")}
    form.update({"__EVENTTARGET": "lbnmarketinfo", "__EVENTARGUMENT": ""})
    r = get(CB_MARKET, method="POST", data=form, sess=s, timeout=90)
    if "pdf" not in (r.headers.get("content-type") or ""):
        raise ValueError("Coffee Board did not return a PDF")
    return r.content, (r.headers.get("content-disposition") or "")


def parse_coffeeboard_report(text: str, url: str = CB_MARKET) -> tuple[pd.DataFrame, dict]:
    """Extract dated quotes from the Daily Coffee Market Report text. Returns OHLC-style rows
    (close only) for board series plus a metadata dict (differentials, ICO indicators)."""
    flat = re.sub(r"[ \t]+", " ", text)
    m = re.search(r"Futures Prices (\d{2})\.(\d{2})\.(\d{4})", flat)
    if not m:
        raise ValueError("futures date not found")
    fut_date = pd.Timestamp(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    rows, meta = [], {"futures_date": str(fut_date.date())}
    # lines like "Mar-2027 268.50 550.39 Jan-2027 2881 130.68 267.88"
    fut = re.findall(r"([A-Z][a-z]{2}-\d{4}) ([\d.]+) ([\d.]+) ([A-Z][a-z]{2}-\d{4}) (\d{3,5}) ([\d.]+) ([\d.]+)", flat)
    if len(fut) >= 2:
        # second listed contract = the liquid nearby used in the market commentary
        ar, rb = fut[1], fut[1]
        rows.append(("arabica_ice_2nd", float(ar[1]), "US¢/lb", "USD", f"{ar[0]}"))
        rows.append(("robusta_ice_2nd", float(rb[4]), "US$/t", "USD", f"{rb[3]}"))
        rows.append(("arabica_ice_1st", float(fut[0][1]), "US¢/lb", "USD", fut[0][0]))
        rows.append(("robusta_ice_1st", float(fut[0][4]), "US$/t", "USD", fut[0][3]))
    fx = re.search(r"Exchange Rate ₹/ US \$\s*.*?(\d{2}\.\d{2})", flat, re.S)
    if fx:
        rows.append(("usdinr_coffeeboard", float(fx.group(1)), "INR", "INR", "RBI ref (as reported)"))
    raw = re.search(r"Raw Coffee Price \(Karnataka\) as on (\d{2})\.(\d{2})\.(\d{4}).*?Robusta Cherry\s*"
                    r"([\d]+) - ([\d]+) ([\d]+) - ([\d]+) ([\d]+) - ([\d]+)\s+([\d]+) - ([\d]+)", flat, re.S)
    raw_rows = []
    if raw:
        rd = pd.Timestamp(int(raw.group(3)), int(raw.group(2)), int(raw.group(1)))
        vals = [float(raw.group(i)) for i in range(4, 12)]
        names = ["raw_arabica_parchment", "raw_arabica_cherry", "raw_robusta_parchment", "raw_robusta_cherry"]
        for k, n in enumerate(names):
            lo, hi = vals[2 * k], vals[2 * k + 1]
            raw_rows.append({"series_id": n, "date": rd, "open": None, "high": hi, "low": lo, "close": (lo + hi) / 2,
                             "volume": None, "unit": "₹/50kg", "currency": "INR", "contract": "Karnataka raw (range mid)"})
    dif = re.search(r"NY \+?(-?\d+) to \+?(-?\d+) NY -?(\d+) to -?(\d+) LIFFE \+(\d+) to \+(\d+) LIFFE \+ ?(\d+) to \+ ?(\d+)", flat)
    if dif:
        g = [int(x) for x in dif.groups()]
        meta["differentials"] = {"arabica_plantation_a_c_lb": [g[0], g[1]], "arabica_cherry_ab_c_lb": [-g[2], -g[3]],
                                 "robusta_parchment_ab_usd_t": [g[4], g[5]], "robusta_cherry_ab_usd_t": [g[6], g[7]]}
    ico = re.search(r"(\d{3}\.\d{2}) \(([\d.]+)\)\s+(\d{3}\.\d{2}) \(([\d.]+)\) (\d{3}\.\d{2}) \(([\d.]+)\)", flat)
    if ico:
        meta["ico_other_milds_c_lb"] = float(ico.group(1))
        meta["ico_robusta_c_lb"] = float(ico.group(5))
    rpt = re.search(r"Daily Coffee Market Report, \w+ (\w+ \d+, \d{4})", flat)
    meta["report_date"] = str(pd.to_datetime(rpt.group(1)).date()) if rpt else None
    df = pd.DataFrame([{"series_id": s, "date": fut_date, "open": None, "high": None, "low": None, "close": v,
                        "volume": None, "unit": u, "currency": c, "contract": k} for s, v, u, c, k in rows] + raw_rows)
    return stamp(df, "Coffee Board of India – Daily Coffee Market Report", url), meta


def collect_coffeeboard(res: CollectorResult) -> dict:
    try:
        pdf, disp = fetch_coffeeboard_pdf()
        (config.RAW / "coffeeboard_latest.pdf").write_bytes(pdf)
        text = "\n".join(p.extract_text() or "" for p in pypdf.PdfReader(io.BytesIO(pdf)).pages)
        df, meta = parse_coffeeboard_report(text)
        meta["file"] = disp
        res.add("prices", df.drop(columns=["contract"]))
        return meta
    except Exception as e:
        res.fail("coffeeboard", e)
        return {}


# ------------------------------------------------------------------ Rubber / Tea boards (best effort)
BEST_EFFORT_BOARDS = {
    "rubber_rss4_kottayam": ("https://rubberboard.org.in/public", "Rubber Board of India", "RSS-4", "₹/100kg"),
}


def collect_boards_best_effort(res: CollectorResult) -> None:
    for sid, (url, src, label, unit) in BEST_EFFORT_BOARDS.items():
        try:
            html = get(url, timeout=40).text
            m = re.search(rf"{label}[^0-9]{{0,40}}([\d,]{{4,8}}(?:\.\d+)?)", html)
            if not m:
                res.fail(sid, "price label not found")
                continue
            df = pd.DataFrame([{"series_id": sid, "date": pd.Timestamp(date.today()), "open": None, "high": None, "low": None,
                                "close": _num(m.group(1)), "volume": None, "unit": unit, "currency": "INR"}])
            res.add("prices", stamp(df, src, url))
        except Exception as e:
            res.fail(sid, e)


def run(states: list[str] | None = None, backfill_auctions_from: date | None = None) -> tuple[CollectorResult, dict]:
    res = CollectorResult("mandi")
    collect_agmarknet(res, states)
    collect_spices(res)
    if backfill_auctions_from:
        for series in SPICES_URLS:
            collect_spices_history(res, backfill_auctions_from, series)
    meta = collect_coffeeboard(res)
    collect_boards_best_effort(res)
    return res, meta
