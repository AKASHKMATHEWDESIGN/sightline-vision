"""Firewall + parser tests. Fixture values below are copied verbatim from real source documents
(Coffee Board Daily Coffee Market Report of 23-Nov-2026, Spices Board auction table of
28-Nov-2026, NOAA files) so the parsers are tested against the true layouts."""
import pandas as pd
import pytest

from backend.collectors.earth_physics_collector import parse_dmi, parse_oni
from backend.collectors.event_intel_collector import dedupe, score_event, two_bullets
from backend.collectors.mandi_collector import auctions_to_daily, parse_coffeeboard_report, parse_spices_table
from backend.quality import firewall, robust_outliers

NOW = pd.Timestamp.now().normalize()


def prices(rows):
    df = pd.DataFrame(rows)
    df["unit"], df["currency"] = "US$", "USD"
    df["source"], df["source_url"], df["fetched_at"] = "test", "https://example.org/x", pd.Timestamp.now()
    return df


def test_firewall_rejects_zero_negative_and_inverted_bars():
    d = prices([
        {"series_id": "A", "date": NOW - pd.Timedelta(days=3), "open": 10, "high": 11, "low": 9, "close": 10.5, "volume": 1},
        {"series_id": "A", "date": NOW - pd.Timedelta(days=2), "open": 10, "high": 11, "low": 9, "close": 0.0, "volume": 1},
        {"series_id": "A", "date": NOW - pd.Timedelta(days=1), "open": 10, "high": 9, "low": 11, "close": 10, "volume": 1},
        {"series_id": "A", "date": NOW, "open": 10, "high": 11, "low": 9, "close": -4, "volume": 1},
    ])
    clean, rep = firewall(d, "prices")
    assert len(clean) == 1 and clean.close.iloc[0] == 10.5
    assert rep["rejected"] == 3


def test_settlement_outside_range_is_kept_with_widened_envelope():
    d = prices([{"series_id": "KC", "date": NOW, "open": 120.2, "high": 120.2, "low": 116.1, "close": 115.65, "volume": 5}])
    clean, rep = firewall(d, "prices")
    assert len(clean) == 1 and clean.close.iloc[0] == 115.65 and clean.low.iloc[0] == 115.65
    assert rep["reasons"]["ohlc_envelope_widened_to_settlement(kept)"] == 1


def test_firewall_rejects_future_rows():
    d = prices([{"series_id": "A", "date": NOW + pd.Timedelta(days=30), "open": 1, "high": 1, "low": 1, "close": 1, "volume": 0}])
    clean, rep = firewall(d, "prices")
    assert clean.empty and "future_or_ancient_timestamp" in rep["reasons"]


def test_firewall_requires_provenance():
    d = prices([{"series_id": "A", "date": NOW, "open": 1, "high": 1, "low": 1, "close": 1, "volume": 0}]).drop(columns="source_url")
    with pytest.raises(ValueError):
        firewall(d, "prices")


def test_outlier_spike_and_unit_error_are_flagged():
    closes = [100, 101, 102, 101, 100, 1000, 101, 102, 103, 102, 101, 100]  # fat-finger 10x spike that reverts
    df = pd.DataFrame({"series_id": "A", "date": pd.date_range("2026-01-01", periods=len(closes)), "close": closes})
    f = robust_outliers(df, "close", ["series_id"])
    assert f.sum() == 1 and df.loc[f, "close"].iloc[0] == 1000


COFFEE_BOARD_TEXT = """Daily Coffee Market Report, Monday November 23, 2026
Futures Prices 20.11.2026
ICE (New York)- Arabica Price  ICE (Europe) – Robusta Price
Month US cents / lb ₹/ Kg Month US $ /Tonne Cents / lb  ₹/ Kg
Dec-2026 274.85 563.40 Nov-2026 2901 131.59 269.73
Mar-2027 268.50 550.39 Jan-2027 2881 130.68 267.88
May-2027 262.10 537.27 Mar-2027 2865 129.95 266.39
     ICO Group Indicator price on 19.11.2026 and previous price in brackets
Other Mild Arabica  Robusta   Exchange Rate ₹/ US $
US Cents/lb ₹/Kg US Cents/lb ₹/Kg  92.98
324.63 (324.49)   665.44 (666.45) 145.25 (147.55)  297.74 (303.04 )
Differentials: Arabica Plantation A Arabica Cherry AB Robusta Parchment AB Robusta Cherry AB
NY +15 to +18 NY -25 to -30 LIFFE +1300 to +1500 LIFFE +350 to + 415
Raw Coffee Price (Karnataka) as on 20.11.2026 in ₹/50 Kg
Arabica Parchment Arabica Cherry Robusta Parchment Robusta Cherry
21750 - 22500 10500 - 12000 16500 - 17000     9250 - 10000
"""


def test_coffeeboard_parser_extracts_true_values():
    df, meta = parse_coffeeboard_report(COFFEE_BOARD_TEXT)
    v = df.set_index("series_id")["close"]
    assert v["arabica_ice_2nd"] == 268.50 and v["robusta_ice_2nd"] == 2881
    assert v["usdinr_coffeeboard"] == 92.98
    assert v["raw_robusta_cherry"] == (9250 + 10000) / 2
    assert meta["differentials"]["robusta_cherry_ab_usd_t"] == [350, 415]
    assert meta["ico_robusta_c_lb"] == 145.25
    assert (df.date == pd.Timestamp("2026-11-20")).all()
    clean, rep = firewall(df, "prices")
    assert rep["rejected"] == 0


SPICES_HTML = """<table><tr><th>Sno</th><th>Date of Auction</th><th>Auctioneer</th><th>No.of Lots</th>
<th>Total Qty Arrived (Kgs)</th><th>Qty Sold (Kgs)</th><th>MaxPrice (Rs./Kg)</th><th>MinPrice (Rs./Kg)</th>
<th>Avg.Price (Rs./Kg)</th></tr>
<tr><td>1</td><td>28-Nov-2026</td><td>CLIMATE NATURAL SPICES PRIVATE LIMITED</td><td>135</td><td>28051.2</td><td>27656.8</td>
<td>3315.00</td><td>2376.00</td><td>2864.49</td></tr>
<tr><td>2</td><td>28-Nov-2026</td><td>THE CARDAMOM PLANTERS MARKETING CO-OPERATIVE SOCIETY LIMITED</td><td>260</td><td>90069.2</td>
<td>85137.3</td><td>3534.00</td><td>2644.00</td><td>2876.36</td></tr></table>"""


def test_spices_parser_and_volume_weighting():
    df = parse_spices_table(SPICES_HTML, "small", "https://www.indianspices.com/x")
    assert len(df) == 2 and df.arrived_kg.sum() == pytest.approx(118120.4)
    clean, rep = firewall(df, "auction")
    assert rep["rejected"] == 0
    daily = auctions_to_daily(clean)
    exp = (2864.49 * 27656.8 + 2876.36 * 85137.3) / (27656.8 + 85137.3)
    assert daily.close.iloc[0] == pytest.approx(exp)
    assert daily.high.iloc[0] == 3534.0 and daily.low.iloc[0] == 2376.0


def test_noaa_parsers():
    oni = parse_oni(" SEAS  YR   TOTAL   ANOM\n  DJF 1950  25.01  -1.32\n  SON 2026  27.40   0.61\n")
    assert oni.value.tolist() == [-1.32, 0.61] and oni.date.iloc[1] == pd.Timestamp(2026, 10, 15)
    dmi = parse_dmi(" 1870 2026\n2026    0.10    0.20   -0.30  -9999   -9999  -9999  -9999  -9999  -9999  -9999  -9999  -9999\n")
    assert dmi.value.tolist() == [0.10, 0.20, -0.30]


def test_event_scoring_is_directional_and_word_bounded():
    assert score_event("Bumper robusta harvest begins, coffee prices slump")["impact_score"] < 0
    assert score_event("Drought cuts cardamom output; prices surge to record high")["impact_score"] > 0
    assert "fall" not in score_event("Heavy rainfall lashes Idukki")["cues"].split(",")   # 'rainfall' is not 'fall'
    sc = score_event("Houthi attacks disrupt Red Sea shipping for pepper exporters")
    b1, b2 = two_bullets("Houthi attacks disrupt Red Sea shipping for pepper exporters", "", sc)
    assert b1 and ("Logistics" in b2 or "Geopolitics" in b2)


def test_dedupe_near_duplicates():
    df = pd.DataFrame({"id": ["a", "b", "c"], "published": pd.to_datetime(["2026-11-28", "2026-11-28", "2026-11-27"]),
                       "title": ["Cardamom prices rise at Puttady auction on low arrivals",
                                 "Cardamom prices rise at Puttady auction on low arrivals today",
                                 "Brazil frost threatens arabica crop"]})
    assert len(dedupe(df)) == 2
