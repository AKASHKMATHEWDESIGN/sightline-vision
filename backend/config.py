"""Central configuration: paths, secrets (env only), geography and the tracked universe.

Nothing in here is market data. Coordinates are district/region centroids used to
query weather & satellite APIs; instruments describe *what* to collect, never values.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SNAP = DATA / "snapshots"      # last verified, firewall-approved datasets (parquet)
DERIVED = DATA / "derived"     # engine outputs (forecasts, signals, briefings) as JSON
QUAR = DATA / "quarantine"     # rows rejected by the firewall, kept for audit
RAW = DATA / "raw"             # raw downloads (PDF/HTML) for provenance; git-ignored
for _p in (SNAP, DERIVED, QUAR, RAW):
    _p.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------- secrets / knobs
# data.gov.in issues free personal API keys (https://data.gov.in/user/register).
# The documented public sample key works but is capped at 10 rows per request.
DATA_GOV_SAMPLE_KEY = "579b464db66ec23bdd000001cdd3946e44ce4aad7209ff7b23ac571b"
DATA_GOV_IN_API_KEY = os.getenv("DATA_GOV_IN_API_KEY", DATA_GOV_SAMPLE_KEY)
RELIEFWEB_APPNAME = os.getenv("RELIEFWEB_APPNAME", "")      # ReliefWeb now requires an approved appname
USER_AGENT = os.getenv("INTEL_USER_AGENT", "SightlineIntel/1.0 (+open research; contact via repository)")
HTTP_TIMEOUT = float(os.getenv("INTEL_HTTP_TIMEOUT", "40"))
HISTORY_YEARS = int(os.getenv("INTEL_HISTORY_YEARS", "6"))

# Agmarknet resources on data.gov.in
AGMARK_CURRENT = "9ef84268-d588-465a-a308-a864a43d0070"     # current daily price, all markets
AGMARK_HISTORY = "35985678-0d79-46b4-9ed6-6f13308a1d24"     # variety-wise daily prices (history)

# ---------------------------------------------------------------- geography
@dataclass(frozen=True)
class Region:
    id: str
    name: str
    lat: float
    lon: float
    country: str
    state: str = ""
    role: str = "producer"   # producer | competitor | market


KERALA_DISTRICTS = [
    ("thiruvananthapuram", "Thiruvananthapuram", 8.52, 76.94), ("kollam", "Kollam", 8.89, 76.61),
    ("pathanamthitta", "Pathanamthitta", 9.26, 76.79), ("alappuzha", "Alappuzha", 9.50, 76.34),
    ("kottayam", "Kottayam", 9.59, 76.52), ("idukki", "Idukki", 9.85, 76.97),
    ("ernakulam", "Ernakulam", 9.98, 76.30), ("thrissur", "Thrissur", 10.52, 76.21),
    ("palakkad", "Palakkad", 10.79, 76.65), ("malappuram", "Malappuram", 11.07, 76.07),
    ("kozhikode", "Kozhikode", 11.26, 75.78), ("wayanad", "Wayanad", 11.69, 76.08),
    ("kannur", "Kannur", 11.87, 75.37), ("kasaragod", "Kasaragod", 12.50, 75.00),
]
REGIONS: list[Region] = [Region(i, n, la, lo, "India", "Kerala") for i, n, la, lo in KERALA_DISTRICTS] + [
    Region("kodagu", "Kodagu (Coorg)", 12.42, 75.74, "India", "Karnataka"),
    Region("chikkamagaluru", "Chikkamagaluru", 13.32, 75.77, "India", "Karnataka"),
    Region("hassan", "Hassan", 13.00, 76.10, "India", "Karnataka"),
    Region("nilgiris", "Nilgiris", 11.41, 76.70, "India", "Tamil Nadu"),
    Region("theni_bodi", "Theni (Bodinayakanur)", 10.01, 77.35, "India", "Tamil Nadu"),
    Region("unjha", "Unjha (Mehsana)", 23.80, 72.39, "India", "Gujarat", "market"),
    Region("rajkot", "Rajkot", 22.30, 70.80, "India", "Gujarat", "market"),
    Region("nashik", "Nashik / Lasalgaon", 20.15, 74.23, "India", "Maharashtra", "market"),
    Region("sul_de_minas", "Sul de Minas, Minas Gerais", -21.55, -45.43, "Brazil", "Minas Gerais", "competitor"),
    Region("espirito_santo", "Espírito Santo (conilon)", -19.00, -40.60, "Brazil", "Espírito Santo", "competitor"),
    Region("central_highlands", "Central Highlands (Đắk Lắk)", 12.67, 108.04, "Viet Nam", "Đắk Lắk", "competitor"),
    Region("alta_verapaz", "Alta Verapaz (Cobán)", 15.47, -90.37, "Guatemala", "Alta Verapaz", "competitor"),
    Region("masaka", "Masaka (Robusta belt)", -0.33, 31.73, "Uganda", "Central", "competitor"),
    Region("lampung", "Lampung", -5.45, 105.26, "Indonesia", "Lampung", "competitor"),
]
REGION_BY_ID = {r.id: r for r in REGIONS}

# Seismic watch boxes (lat_min, lat_max, lon_min, lon_max) incl. volcanic arcs near producers
SEISMIC_WATCH = {
    "india_south": (6.0, 16.0, 72.0, 81.0),
    "guatemala_volcanic_arc": (13.5, 16.0, -92.5, -88.0),
    "indonesia_sumatra_java": (-9.0, 6.0, 95.0, 115.0),
    "vietnam": (8.0, 23.5, 102.0, 110.0),
    "brazil_southeast": (-25.0, -14.0, -50.0, -39.0),
    "uganda_rift": (-2.0, 4.5, 29.0, 35.0),
}


# ---------------------------------------------------------------- tracked universe
@dataclass(frozen=True)
class Instrument:
    id: str
    name: str
    kind: str                     # future | fx | stock | auction | mandi | board
    source: str                   # yfinance | coffeeboard | spicesboard | agmarknet
    symbol: str = ""              # ticker / commodity key at source
    unit: str = ""
    currency: str = ""
    regions: tuple = ()           # weather/physics regions that drive supply
    keywords: tuple = ()          # event-radar matching
    fx: str = ""                  # FX instrument id for currency pillar
    parity_with: str = ""         # instrument id used for terminal-parity cross-check
    tags: tuple = field(default_factory=tuple)


UNIVERSE: list[Instrument] = [
    Instrument("KC", "ICE Arabica Coffee (front month)", "future", "yfinance", "KC=F", "US¢/lb", "USD",
               ("sul_de_minas", "alta_verapaz", "kodagu", "chikkamagaluru"),
               ("coffee", "arabica", "brazil frost", "minas gerais"), "BRL", tags=("coffee",)),
    Instrument("CL", "WTI Crude Oil", "future", "yfinance", "CL=F", "US$/bbl", "USD", (),
               ("crude", "oil", "opec", "hormuz", "red sea"), tags=("energy",)),
    Instrument("GC", "Gold", "future", "yfinance", "GC=F", "US$/oz", "USD", (), ("gold", "fed", "inflation"), tags=("metals",)),
    Instrument("SI", "Silver", "future", "yfinance", "SI=F", "US$/oz", "USD", (), ("silver",), tags=("metals",)),
    Instrument("USDINR", "USD / INR", "fx", "yfinance", "INR=X", "INR", "INR", (), ("rupee", "rbi"), tags=("fx",)),
    Instrument("USDBRL", "USD / BRL", "fx", "yfinance", "BRL=X", "BRL", "BRL", (), ("real", "brazil"), tags=("fx",)),
    Instrument("USDVND", "USD / VND", "fx", "yfinance", "VND=X", "VND", "VND", (), ("dong", "vietnam"), tags=("fx",)),
    Instrument("USDGTQ", "USD / GTQ", "fx", "yfinance", "GTQ=X", "GTQ", "GTQ", (), ("guatemala",), tags=("fx",)),
    Instrument("NIFTY", "NIFTY 50", "stock", "yfinance", "^NSEI", "pts", "INR", (), ("sensex", "nifty"), tags=("index",)),
    Instrument("CCL", "CCL Products (India)", "stock", "yfinance", "CCL.NS", "INR", "INR",
               ("wayanad", "kodagu", "central_highlands"), ("ccl products", "instant coffee"), "USDINR", tags=("coffee",)),
    Instrument("TATACONSUM", "Tata Consumer Products", "stock", "yfinance", "TATACONSUM.NS", "INR", "INR",
               ("kodagu", "idukki"), ("tata consumer", "tea", "coffee"), "USDINR", tags=("coffee", "tea")),
    Instrument("HARRMALAYA", "Harrisons Malayalam (Kerala plantations)", "stock", "yfinance", "HARRMALAYA.NS", "INR", "INR",
               ("idukki", "kottayam", "wayanad"), ("rubber", "tea", "kerala plantation"), "USDINR", tags=("rubber", "tea")),
    Instrument("ROBUSTA_ICE", "ICE Robusta (Coffee Board daily)", "board", "coffeeboard", "robusta_ice_2nd", "US$/t", "USD",
               ("wayanad", "kodagu", "central_highlands", "espirito_santo", "masaka", "lampung"),
               ("robusta", "vietnam coffee", "coffee"), "USDVND", parity_with="", tags=("coffee",)),
    Instrument("ARABICA_CB", "ICE Arabica (Coffee Board daily)", "board", "coffeeboard", "arabica_ice_2nd", "US¢/lb", "USD",
               ("sul_de_minas", "kodagu"), ("arabica", "coffee"), "USDBRL", parity_with="KC", tags=("coffee",)),
    Instrument("ROB_CHERRY_KA", "Robusta Cherry, Karnataka raw (Coffee Board)", "board", "coffeeboard", "raw_robusta_cherry",
               "₹/50kg", "INR", ("kodagu", "wayanad", "hassan"), ("robusta", "coffee", "wayanad"), "USDINR", tags=("coffee",)),
    Instrument("ROB_PARCH_KA", "Robusta Parchment, Karnataka raw (Coffee Board)", "board", "coffeeboard", "raw_robusta_parchment",
               "₹/50kg", "INR", ("kodagu", "wayanad"), ("robusta", "coffee"), "USDINR", tags=("coffee",)),
    Instrument("CARDAMOM_SMALL", "Small Cardamom e-auction avg (Spices Board)", "auction", "spicesboard", "small",
               "₹/kg", "INR", ("idukki", "theni_bodi"), ("cardamom", "idukki", "puttady", "bodinayakanur", "guatemala cardamom"),
               "USDINR", tags=("cardamom", "spices")),
]
INSTRUMENT_BY_ID = {i.id: i for i in UNIVERSE}

# Mandi commodities that get a weather link + forecasting (any commodity is still collected)
MANDI_FOCUS = {
    "Black pepper": ("wayanad", "idukki", "kodagu"),
    "Coffee": ("wayanad", "kodagu"),
    "Cardamoms": ("idukki", "theni_bodi"),
    "Rubber": ("kottayam", "pathanamthitta", "ernakulam"),
    "Arecanut(Betelnut/Supari)": ("kasaragod", "kannur", "malappuram"),
    "Coconut": ("kozhikode", "thrissur", "malappuram"),
    "Ginger(Dry)": ("wayanad", "idukki"),
    "Turmeric": ("idukki", "unjha"),
    "Onion": ("nashik",),
    "Cummin Seed(Jeera)": ("unjha", "rajkot"),
    "Banana": ("thrissur", "palakkad"),
    "Tapioca": ("thiruvananthapuram", "kollam"),
}

# Comtrade HS codes tracked in the trade hub
HS_CODES = {
    "090111": "Coffee, green (not roasted, not decaf)",
    "090121": "Coffee, roasted",
    "210111": "Coffee extracts / instant",
    "090831": "Cardamom, neither crushed nor ground",
    "090411": "Pepper (Piper), dried, not crushed",
    "090240": "Black tea (fermented) >3 kg",
    "400122": "Technically specified natural rubber (TSNR)",
    "080132": "Cashew nuts, shelled",
}
INDIA_M49 = "699"
