"""Regional, national and international event radar.

Feeds: Google News RSS (targeted queries), WTO news RSS, PIB India RSS, US FDA import-alert
list, GDELT 2.0 DOC API (via gdeltdoc, throttled to its 1-request/5s policy), DGFT trade
notices (best effort) and UN ReliefWeb (only when RELIEFWEB_APPNAME is configured — the API
now requires an approved appname).

Every item is cleaned (trafilatura where the full text is reachable), de-duplicated by
title shingles, and synthesised into exactly two bullets with:
  domain, scope (Kerala / All-India / International), impact_score -5..+5, time_horizon,
  verified_source_url and the affected commodities.

Impact scoring is a transparent lexicon model (no paid LLM): it measures the event's likely
effect on the *price level* of the tagged commodities for an Indian holder of the physical
good (+ = price-supportive, − = price-negative). The matched cue words are returned so every
score is auditable.
"""
from __future__ import annotations

import hashlib
import html
import re
from datetime import datetime, timedelta, timezone

import feedparser
import pandas as pd

from .. import config
from .base import CollectorResult, get, stamp

GNEWS = "https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"
QUERIES = {
    # scope, query
    "kerala": ["cardamom price Idukki auction", "Kerala pepper price", "Wayanad coffee", "Kerala rubber price",
               "Kerala monsoon rain alert IMD", "Kerala landslide", "Kochi port strike", "Onam demand spices"],
    "india": ["coffee board India exports", "Spices Board exports", "DGFT notification export", "India export ban commodity",
              "Agmarknet mandi arrivals", "IMD monsoon forecast", "India EU FTA agriculture", "rupee dollar RBI",
              "India tariff US exports", "Diwali demand spices dry fruits"],
    "international": ["Brazil coffee frost harvest", "Vietnam robusta harvest", "Guatemala cardamom crop",
                      "Red Sea shipping attacks freight", "Strait of Hormuz shipping", "EU deforestation regulation coffee",
                      "RASFF India spices", "FDA import alert spices", "El Nino forecast NOAA", "Ramadan demand cardamom dates",
                      "ICE coffee futures", "Indonesia pepper crop"],
}
WTO_RSS = "https://www.wto.org/library/rss/latest_news_e.xml"
PIB_RSS = "https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3"
FDA_IA = "https://www.accessdata.fda.gov/cms_ia/ialist.html"

# ---------------------------------------------------------------- lexicon
COMMODITY_TERMS = {
    "coffee": ["coffee", "arabica", "robusta", "kaapi"], "cardamom": ["cardamom", "elaichi"],
    "pepper": ["pepper"], "rubber": ["rubber"], "tea": [" tea ", "tea board", "tea auction"],
    "spices": ["spice", "turmeric", "ginger", "chilli", "jeera", "cumin", "nutmeg", "clove"],
    "crude": ["crude", "brent", "opec", "oil price"], "gold": ["gold"], "rupee": ["rupee", "inr"],
    "freight": ["freight", "shipping", "container", "red sea", "hormuz", "suez", "port"],
}
SUPPLY_SHOCK = ["drought", "flood", "frost", "landslide", "cyclone", "heavy rain", "heavy rainfall", "excess rain", "excess rainfall", "deficient rain", "deficient rainfall", "floods", "landslides",
                "crop loss", "crop damage", "pest", "disease", "lower output", "output to fall", "production drop",
                "shortage", "el nino", "el niño", "heatwave", "dry spell", "strike", "hartal", "export ban", "lockdown"]
SUPPLY_EASE = ["bumper", "record crop", "record harvest", "higher output", "production rise", "good monsoon",
               "normal monsoon", "rains revive", "surplus", "glut", "arrivals surge", "harvest begins", "la nina"]
DEMAND_UP = ["festival demand", "onam", "diwali", "ramadan", "eid", "christmas demand", "procurement", "import demand",
             "strong demand", "buying interest", "fta", "duty cut", "tariff cut", "exemption", "export incentive"]
DEMAND_DOWN = ["tariff hike", "import alert", "rejection", "rejected", "recall", "rasff", "pesticide residue", "ban on",
               "demand slump", "weak demand", "recession", "sanction", "anti-dumping", "eudr"]
PRICE_UP = ["surge", "surges", "soars", "rallies", "jumps", "climbs", "gains", "soar", "rally", "jump", "spike", "record high", "hits high", "climb", "firm", "gain"]
PRICE_DOWN = ["slumps", "plunges", "falls", "declines", "drops", "slides", "tumbles", "slump", "plunge", "crash", "fall", "decline", "drop", "low", "weak", "slide", "tumble"]
LOGISTICS = ["red sea", "hormuz", "houthi", "blockade", "freight rate", "port congestion", "container shortage", "suez"]
DOMAINS = [("Weather & Climate", ["monsoon", "rain", "rains", "rainfall", "drought", "flood", "frost", "cyclone", "el nino", "el niño", "la nina",
                                  "heatwave", "imd", "weather"]),
           ("Geology & Hazards", ["earthquake", "landslide", "volcano", "eruption", "tsunami"]),
           ("Logistics & Freight", LOGISTICS + ["shipping", "freight", "port"]),
           ("Trade Policy", ["tariff", "fta", "dgft", "export ban", "duty", "wto", "eudr", "anti-dumping", "notification",
                             "import alert", "rasff"]),
           ("Geopolitics", ["war", "attack", "attacks", "sanction", "conflict", "missile", "military", "election", "coup"]),
           ("Demand & Festivals", ["festival", "onam", "diwali", "ramadan", "eid", "demand"]),
           ("Supply & Crop", ["harvest", "crop", "output", "production", "arrivals", "auction"]),
           ("Markets & Prices", ["prices", "futures", "inventories", "ice", "liffe", "rally", "slump"]),
           ("Macro & FX", ["rupee", "rbi", "inflation", "fed", "interest rate", "dollar"])]
HORIZON = [("Immediate (<1 week)", ["today", "auction", "strike", "hartal", "alert", "attack", "landslide", "this week"]),
           ("Short-term (1–4 weeks)", ["forecast", "rain", "monsoon", "festival", "onam", "diwali", "ramadan", "harvest begins"]),
           ("Medium-term (1–6 months)", ["season", "crop", "estimate", "policy", "fta", "tariff", "el nino", "la nina", "regulation",
                                         "eudr", "outlook"])]


def _clean(text: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    return re.sub(r"\s+", " ", text).strip()


def _strip_publisher(title: str) -> tuple[str, str]:
    m = re.match(r"^(.*) - ([^-]{2,60})$", title)
    return (m.group(1).strip(), m.group(2).strip()) if m else (title.strip(), "")


def _shingles(t: str) -> set:
    w = re.findall(r"[a-z0-9]+", t.lower())
    return {" ".join(w[i:i + 2]) for i in range(max(1, len(w) - 1))}


def score_event(text: str) -> dict:
    t = f" {text.lower()} "
    hits = lambda words: [w for w in words if re.search(rf"(?<![a-z]){re.escape(w.strip())}(?![a-z])", t)]
    sup, eas, du, dd = hits(SUPPLY_SHOCK), hits(SUPPLY_EASE), hits(DEMAND_UP), hits(DEMAND_DOWN)
    pu, pd_, lg = hits(PRICE_UP), hits(PRICE_DOWN), hits(LOGISTICS)
    raw = 1.5 * len(sup) - 1.5 * len(eas) + 1.2 * len(du) - 1.2 * len(dd) + 1.0 * len(pu) - 1.0 * len(pd_) - 1.0 * len(lg)
    score = int(max(-5, min(5, round(raw))))
    has = lambda kws: bool(hits(kws))
    domain = next((d for d, kws in DOMAINS if has(kws)), "General")
    horizon = next((h for h, kws in HORIZON if has(kws)), "Short-term (1–4 weeks)")
    comms = [c for c, kws in COMMODITY_TERMS.items() if has(kws)]
    return {"impact_score": score, "domain": domain, "time_horizon": horizon, "commodities": ",".join(comms),
            "cues": ",".join(sup + eas + du + dd + pu + pd_ + lg)}


def two_bullets(title: str, body: str, sc: dict) -> tuple[str, str]:
    b1 = title.rstrip(".")
    if len(b1) > 170:
        b1 = b1[:167].rsplit(" ", 1)[0] + "…"
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", body or "") if 40 <= len(s.strip()) <= 260]
    sents = [s for s in sents if s.lower()[:60] not in title.lower()]
    # prefer a sentence carrying a number or a scored cue
    cues = [c for c in sc["cues"].split(",") if c]
    best = next((s for s in sents if re.search(r"\d", s) and any(c in s.lower() for c in cues)), None) \
        or next((s for s in sents if re.search(r"\d", s)), None) or (sents[0] if sents else None)
    direction = "price-supportive" if sc["impact_score"] > 0 else "price-negative" if sc["impact_score"] < 0 else "neutral"
    what = ", ".join(sc["commodities"].split(",")[:3]) or "tracked markets"
    tail = f"{sc['domain']} · {direction} for {what} ({sc['impact_score']:+d}) · {sc['time_horizon']}"
    b2 = (best[:200].rstrip(".") + ". " if best else "") + tail
    return b1, b2


def _event_rows(items: list[dict], scope: str, feed_url: str) -> pd.DataFrame:
    rows = []
    for it in items:
        title, publisher = _strip_publisher(_clean(it.get("title", "")))
        if len(title) < 8 or not it.get("link", "").startswith("http"):
            continue
        body = _clean(it.get("summary", ""))
        if body.lower().startswith(title.lower()[:40]):
            body = ""
        sc = score_event(f"{title}. {body}")
        b1, b2 = two_bullets(title, body, sc)
        pub = it.get("published")
        rows.append({"id": hashlib.sha1(re.sub(r"\W+", "", title.lower()).encode()).hexdigest()[:16],
                     "published": pd.to_datetime(pub, utc=True, errors="coerce").tz_localize(None) if pub else pd.NaT,
                     "title": title, "publisher": publisher or it.get("publisher", ""), "bullet_1": b1, "bullet_2": b2,
                     "scope": scope, "verified_source_url": it["link"], "source_url": feed_url, **sc})
    return pd.DataFrame(rows)


def _rss(url: str) -> list[dict]:
    fp = feedparser.parse(get(url, timeout=40).content)
    return [{"title": e.get("title", ""), "link": e.get("link", ""), "summary": e.get("summary", ""),
             "published": e.get("published") or e.get("updated"), "publisher": (e.get("source") or {}).get("title", "")}
            for e in fp.entries]


def collect_rss(res: CollectorResult) -> None:
    from urllib.parse import quote_plus
    for scope, qs in QUERIES.items():
        for q in qs:
            url = GNEWS.format(q=quote_plus(q + " when:14d"))
            try:
                res.add("events", stamp(_event_rows(_rss(url)[:12], scope, url), "Google News RSS", url))
            except Exception as e:
                res.fail(f"gnews[{q}]", e)
    for url, scope, src in ((WTO_RSS, "international", "WTO news RSS"), (PIB_RSS, "india", "PIB India RSS")):
        try:
            items = _rss(url)[:25]
            if url == WTO_RSS:   # WTO pages are reachable: enrich with full text via trafilatura
                items = enrich_fulltext(items[:8]) + items[8:]
            res.add("events", stamp(_event_rows(items, scope, url), src, url))
        except Exception as e:
            res.fail(src, e)


def enrich_fulltext(items: list[dict]) -> list[dict]:
    import trafilatura
    for it in items:
        try:
            txt = trafilatura.extract(get(it["link"], timeout=30).text, include_comments=False, include_tables=False)
            if txt:
                it["summary"] = txt[:2500]
        except Exception:
            pass
    return items


def collect_fda(res: CollectorResult) -> None:
    from bs4 import BeautifulSoup
    try:
        soup = BeautifulSoup(get(FDA_IA, timeout=60).text, "html.parser")
    except Exception as e:
        res.fail("fda import alerts", e)
        return
    items = []
    for tr in soup.find_all("tr"):
        tds = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
        a = tr.find("a", href=True)
        if len(tds) >= 3 and a and re.search(r"spice|pepper|coffee|cardamom|turmeric|ginger|chil+i|cumin|tea\b|nutmeg|clove", " ".join(tds), re.I):
            link = a["href"] if a["href"].startswith("http") else "https://www.accessdata.fda.gov/cms_ia/" + a["href"].lstrip("/")
            items.append({"title": f"FDA Import Alert {tds[0]}: {tds[1]}", "link": link, "summary": " ".join(tds[2:]),
                          "published": tds[-1] if re.search(r"\d{2}/\d{2}/\d{4}", tds[-1]) else None})
    res.add("events", stamp(_event_rows(items[:40], "international", FDA_IA), "US FDA Import Alerts", FDA_IA))


def collect_gdelt(res: CollectorResult) -> None:
    try:
        from gdeltdoc import Filters, GdeltDoc
    except ImportError as e:
        res.fail("gdeltdoc", e)
        return
    gd = GdeltDoc()
    import time
    for kw in ("coffee export", "cardamom", "black pepper India", "Red Sea shipping"):
        try:
            arts = gd.article_search(Filters(keyword=kw, timespan="7d", num_records=25, language="English"))
            time.sleep(5.5)
        except Exception as e:
            res.fail(f"gdelt[{kw}]", e)
            time.sleep(5.5)
            continue
        if arts is None or arts.empty:
            continue
        items = [{"title": r.title, "link": r.url, "summary": "", "publisher": r.domain,
                  "published": datetime.strptime(r.seendate, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).isoformat()}
                 for r in arts.itertuples()]
        url = f"https://api.gdeltproject.org/api/v2/doc/doc?query={kw}&mode=artlist&timespan=7d"
        res.add("events", stamp(_event_rows(items, "international", url), "GDELT 2.0 DOC API", url))


def collect_reliefweb(res: CollectorResult) -> None:
    if not config.RELIEFWEB_APPNAME:
        res.notes.append("ReliefWeb skipped: set RELIEFWEB_APPNAME (approved appname required by ReliefWeb)")
        return
    url = "https://api.reliefweb.int/v2/reports"
    for country in ("India", "Guatemala", "Viet Nam", "Brazil", "Indonesia"):
        params = {"appname": config.RELIEFWEB_APPNAME, "limit": 10, "sort[]": "date:desc", "query[value]": country,
                  "fields[include][]": ["title", "url", "date.created", "body"]}
        try:
            data = get(url, params=params, timeout=40).json().get("data", [])
        except Exception as e:
            res.fail(f"reliefweb[{country}]", e)
            continue
        items = [{"title": d["fields"]["title"], "link": d["fields"]["url"], "summary": d["fields"].get("body", "")[:1500],
                  "published": d["fields"]["date"]["created"]} for d in data]
        res.add("events", stamp(_event_rows(items, "india" if country == "India" else "international", url),
                                "UN OCHA ReliefWeb", url))


def dedupe(df: pd.DataFrame, threshold: float = 0.6) -> pd.DataFrame:
    if df.empty:
        return df
    df = df.sort_values("published", ascending=False).drop_duplicates("id")
    keep, seen = [], []
    for i, t in zip(df.index, df["title"]):
        s = _shingles(t)
        if any(len(s & o) / max(1, len(s | o)) >= threshold for o in seen):
            continue
        seen.append(s)
        keep.append(i)
    return df.loc[keep]


def run(gdelt: bool = True) -> CollectorResult:
    res = CollectorResult("events")
    collect_rss(res)
    collect_fda(res)
    if gdelt:
        collect_gdelt(res)
    collect_reliefweb(res)
    m = res.merged().get("events")
    if m is not None:
        m = dedupe(m)
        cutoff = pd.Timestamp.now() - timedelta(days=45)
        m = m[m["published"].isna() | (m["published"] >= cutoff)]
        m["published"] = m["published"].fillna(m["fetched_at"])
        res.frames["events"] = [m]
    return res
