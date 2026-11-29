"""
36-month financial model: Kerala (Wayanad) coffee merchant-exporter.

Business model modelled: asset-light merchant exporter based in Wayanad that
buys dried cherry / parchment from farmers & FPOs, has it hulled & graded on
job-work at a licensed curing works, and ships FOB Kochi. Three lines:
  1. SPECIALTY  - traceable Wayanad GI fine-robusta / washed parchment micro-lots
  2. COMMERCIAL - Robusta Cherry AB/AA FCLs, back-to-back (only when spread +ve)
  3. ROASTED    - private-label roasted coffee (from Year 2)

Every market input is dated & sourced in MARKET; every business assumption in
ASSUMPTIONS. Month 1 = January 2027 (aligned to the Wayanad robusta harvest).
"""
from copy import deepcopy
import json, os
import pandas as pd

# ---------------------------------------------------------------- market data
MARKET = {
    "fx_inr_usd": 92.98,             # Coffee Board market report 23-Nov-2026
    "liffe_robusta_usd_t": 2881,     # ICE Europe Jan-27, settle 20-Nov-2026
    "ice_arabica_c_lb": 268.50,      # ICE NY Mar-27, 20-Nov-2026
    "diff_rob_cherry_ab": 380,       # LIFFE +350 to +415 (midpoint), Coffee Board
    "diff_rob_parch_ab": 1400,       # LIFFE +1300 to +1500 (midpoint)
    "raw_rob_cherry_inr_50kg": 9625, # Karnataka raw price 9250-10000, 20-Nov-2026
    "raw_rob_parch_inr_50kg": 16750, # 16500-17000
    "raw_ar_parch_inr_50kg": 22125,  # 21750-22500
    "raw_ar_cherry_inr_50kg": 11250, # 10500-12000
    "diff_ar_plantation_a": 16.5,    # NY +15 to +18 c/lb
    "diff_ar_cherry_ab": -27.5,      # NY -25 to -30 c/lb
}

ASSUMPTIONS = {
    # out-turn (clean green coffee per kg of raw input)  -- trade norms, assumption
    "outturn_cherry": 0.60,
    "outturn_parchment": 0.80,
    # commercial line costs over raw, Rs/kg clean
    "comm_curing": 6.0, "comm_bags": 3.0, "comm_logistics_docs": 6.0,
    # specialty line
    "spec_quality_premium": 0.15,    # premium paid to farmers over market parchment
    "spec_curing_sorting": 18.0, "spec_packaging": 14.0, "spec_traceability": 6.0,
    "spec_logistics_docs": 8.0, "spec_reject_allowance": 15.0,
    "spec_price_usd_kg": 7.20,
    # roasted private label
    "roast_green_cost": 340.0, "roast_loss": 0.18, "roast_jobwork": 45.0,
    "roast_packaging": 110.0, "roast_testing_label": 15.0, "roast_logistics": 20.0,
    "roast_price_usd_kg": 10.50,
    # commercial back-to-back gross margin actually achieved (only trade when +ve)
    "comm_gross_margin": 0.02,
    # volumes in tonnes per year (Y1, Y2, Y3)
    "vol_spec": [10, 40, 90],
    "vol_comm_fcl": [1, 6, 12],      # 1 FCL = 19.2 t (320 x 60 kg bags)
    "vol_roast": [0, 10, 30],
    "fcl_t": 19.2,
    # variable selling costs (% of revenue)
    "bank_fx_pct": 0.006, "agent_comm_pct_commercial": 0.01,
    # fixed opex Rs / month by year
    "payroll": [130_000, 240_000, 360_000],
    "other_fixed": [138_000, 193_000, 248_000],  # rent, utilities, travel, samples, IT, insurance, CA/CHA
    "trade_shows": [900_000, 1_200_000, 1_500_000],  # per year (World of Coffee / SCA + buyer trip)
    # capex (Rs)
    "capex": {
        "Incorporation, IEC, GST, RCMC (Coffee Board), FSSAI, trademark": 60_000,
        "Cupping lab: sample roaster, grinder, moisture meter, screens, scale": 450_000,
        "Raised/solar drying beds at 2 partner farms (micro-lot QC)": 300_000,
        "Office & godown fit-out, IT": 150_000,
        "Brand, website, sample packaging": 150_000,
        "Rent & utility deposits": 150_000,
        "R-Grader / Q-Robusta training (CQI)": 180_000,
        "Farm GPS mapping kit & EUDR traceability set-up": 100_000,
    },
    "depr_years": 5,
    "tax_rate": 0.2517,              # Sec 115BAA: 22% + 10% surcharge + 4% cess
    "contingency": 0.15,
    # packing credit (PCFC / pre- & post-shipment export finance) from Year 2
    "wc_facility_start_month": 13, "wc_advance_rate": 0.70, "wc_interest": 0.095,
    "rodtep_pct": 0.0,               # 1.3% listed for 0901 but scheme validity post Dec-2026 unconfirmed -> upside only
}

SCENARIOS = {
    "Worst": dict(spec_price_usd_kg=6.30, roast_price_usd_kg=9.50, comm_gross_margin=-0.02, vol_mult=0.70, fx_mult=0.97),
    "Base":  dict(vol_mult=1.0, fx_mult=1.0),
    "Best":  dict(spec_price_usd_kg=8.00, roast_price_usd_kg=11.50, comm_gross_margin=0.05, vol_mult=1.25, fx_mult=1.03),
}


def unit_economics(a=ASSUMPTIONS, m=MARKET, fx=None):
    fx = fx or m["fx_inr_usd"]
    out = {}
    # --- commercial robusta cherry AB at today's spot (snapshot arbitrage)
    raw = m["raw_rob_cherry_inr_50kg"] / 50
    clean = raw / a["outturn_cherry"]
    cost = clean + a["comm_curing"] + a["comm_bags"] + a["comm_logistics_docs"]
    price = (m["liffe_robusta_usd_t"] + m["diff_rob_cherry_ab"]) / 1000 * fx
    out["Robusta Cherry AB (commercial)"] = dict(raw_per_kg=raw, clean_cost=clean, landed_fob_cost=cost,
                                                 fob_price=price, margin=price - cost, margin_pct=(price - cost) / price)
    # --- commercial robusta parchment AB
    raw = m["raw_rob_parch_inr_50kg"] / 50
    clean = raw / a["outturn_parchment"]
    cost = clean + a["comm_curing"] + a["comm_bags"] + a["comm_logistics_docs"]
    price = (m["liffe_robusta_usd_t"] + m["diff_rob_parch_ab"]) / 1000 * fx
    out["Robusta Parchment AB (commercial)"] = dict(raw_per_kg=raw, clean_cost=clean, landed_fob_cost=cost,
                                                    fob_price=price, margin=price - cost, margin_pct=(price - cost) / price)
    # --- arabica plantation A
    raw = m["raw_ar_parch_inr_50kg"] / 50
    clean = raw / a["outturn_parchment"]
    cost = clean + a["comm_curing"] + a["comm_bags"] + a["comm_logistics_docs"]
    price = (m["ice_arabica_c_lb"] + m["diff_ar_plantation_a"]) / 100 * 2.20462 * fx
    out["Arabica Plantation A (commercial)"] = dict(raw_per_kg=raw, clean_cost=clean, landed_fob_cost=cost,
                                                    fob_price=price, margin=price - cost, margin_pct=(price - cost) / price)
    # --- arabica cherry AB (outturn ~0.50 for arabica dried cherry)
    raw = m["raw_ar_cherry_inr_50kg"] / 50
    clean = raw / 0.50
    cost = clean + a["comm_curing"] + a["comm_bags"] + a["comm_logistics_docs"]
    price = (m["ice_arabica_c_lb"] + m["diff_ar_cherry_ab"]) / 100 * 2.20462 * fx
    out["Arabica Cherry AB (commercial)"] = dict(raw_per_kg=raw, clean_cost=clean, landed_fob_cost=cost,
                                                 fob_price=price, margin=price - cost, margin_pct=(price - cost) / price)
    # --- specialty fine robusta (washed parchment from partner farms)
    raw = m["raw_rob_parch_inr_50kg"] / 50 * (1 + a["spec_quality_premium"])
    clean = raw / a["outturn_parchment"]
    cost = clean + a["spec_curing_sorting"] + a["spec_packaging"] + a["spec_traceability"] + \
        a["spec_logistics_docs"] + a["spec_reject_allowance"]
    price = a["spec_price_usd_kg"] * fx
    out["Wayanad GI fine robusta micro-lot (specialty)"] = dict(raw_per_kg=raw, clean_cost=clean, landed_fob_cost=cost,
                                                                fob_price=price, margin=price - cost, margin_pct=(price - cost) / price)
    # --- roasted private label
    green = a["roast_green_cost"] / (1 - a["roast_loss"])
    cost = green + a["roast_jobwork"] + a["roast_packaging"] + a["roast_testing_label"] + a["roast_logistics"]
    price = a["roast_price_usd_kg"] * fx
    out["Roasted private label (1 kg / 250 g packs)"] = dict(raw_per_kg=a["roast_green_cost"], clean_cost=green,
                                                             landed_fob_cost=cost, fob_price=price, margin=price - cost,
                                                             margin_pct=(price - cost) / price)
    return out


def run(scn="Base"):
    a = deepcopy(ASSUMPTIONS)
    s = SCENARIOS[scn]
    for k, v in s.items():
        if k in a:
            a[k] = v
    fx = MARKET["fx_inr_usd"] * s.get("fx_mult", 1.0)
    vm = s.get("vol_mult", 1.0)
    ue = unit_economics(a, MARKET, fx)
    spec_cost = ue["Wayanad GI fine robusta micro-lot (specialty)"]["landed_fob_cost"]
    spec_price = a["spec_price_usd_kg"] * fx
    comm_price = (MARKET["liffe_robusta_usd_t"] + MARKET["diff_rob_cherry_ab"]) / 1000 * fx
    comm_cost = comm_price * (1 - a["comm_gross_margin"])
    roast_cost = ue["Roasted private label (1 kg / 250 g packs)"]["landed_fob_cost"]
    roast_price = a["roast_price_usd_kg"] * fx

    capex = sum(a["capex"].values())
    dep_m = capex / (a["depr_years"] * 12)
    rows = []
    N = 36
    inv = 0.0
    inv_hist = []
    cash_out = [0.0] * (N + 3)
    cash_in = [0.0] * (N + 3)
    for t in range(N):
        y = t // 12
        mo = t % 12  # 0 = Jan
        r = dict(month=t + 1, year=y + 1, cal=f"{['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][mo]}-{2027 + y}")
        # ---- specialty: buy Jan-Apr, sell (ship) Apr-Dec, cash +1 month
        kg_spec = a["vol_spec"][y] * 1000 * vm
        buy_spec = kg_spec * spec_cost / 4 if mo < 4 else 0
        sell_kg_spec = kg_spec / 9 if mo >= 3 else 0
        # ---- commercial: FCLs spread evenly over Feb-Nov, buy & ship same month, cash +1
        n_fcl = a["vol_comm_fcl"][y] * vm
        ship_months = [1, 4, 7, 10, 2, 5, 8, 11, 3, 6, 9, 0]
        fcl_this = 0.0
        full = int(n_fcl)
        frac = n_fcl - full
        order = ship_months[:12]
        k = 0
        for i in range(full):
            if order[i % 12] == mo:
                fcl_this += 1
        if frac > 0 and order[full % 12] == mo:
            fcl_this += frac
        kg_comm = fcl_this * a["fcl_t"] * 1000
        # ---- roasted: even monthly, cash +2
        kg_roast = a["vol_roast"][y] * 1000 * vm / 12

        rev_spec = sell_kg_spec * spec_price
        rev_comm = kg_comm * comm_price
        rev_roast = kg_roast * roast_price
        rev = rev_spec + rev_comm + rev_roast
        cogs = sell_kg_spec * spec_cost + kg_comm * comm_cost + kg_roast * roast_cost
        var = rev * a["bank_fx_pct"] + rev_comm * a["agent_comm_pct_commercial"]
        fixed = a["payroll"][y] + a["other_fixed"][y]
        shows = a["trade_shows"][y] * (0.6 if mo == 5 else 0.4 if mo == 9 else 0)
        rodtep = (rev_spec + rev_comm) * a["rodtep_pct"]
        ebitda = rev - cogs - var - fixed - shows + rodtep
        r.update(kg_spec=sell_kg_spec, kg_comm=kg_comm, kg_roast=kg_roast, rev_spec=rev_spec, rev_comm=rev_comm,
                 rev_roast=rev_roast, revenue=rev, cogs=cogs, gross=rev - cogs, var_selling=var, fixed=fixed + shows,
                 ebitda=ebitda, dep=dep_m)
        inv += buy_spec - sell_kg_spec * spec_cost
        inv_hist.append(inv)
        rows.append(r)
        # cash timing
        cash_out[t] += buy_spec + kg_comm * comm_cost + kg_roast * roast_cost + var + fixed + shows
        cash_in[t + 1] += rev_spec + rev_comm + rodtep
        cash_in[t + 2] += rev_roast
    df = pd.DataFrame(rows)
    df["ebit"] = df.ebitda - df.dep
    df["cash_in"] = cash_in[:N]
    df["cash_out"] = cash_out[:N]
    df["inventory"] = inv_hist
    df["receivables"] = (df.revenue - df.cash_in).cumsum()
    start = a["wc_facility_start_month"]
    df["facility"] = [a["wc_advance_rate"] * (i_ + r_) if m_ >= start else 0.0
                      for i_, r_, m_ in zip(df.inventory, df.receivables, df.month)]
    df["interest"] = df.facility.shift(1, fill_value=0) * a["wc_interest"] / 12
    df["ebt"] = df.ebit - df.interest
    # tax with loss carry forward, paid annually (approximate monthly accrual)
    cum, tax = 0.0, []
    for v in df.ebt:
        prev = max(cum, 0)
        cum += v
        tax.append(max(0, max(cum, 0) - prev) * a["tax_rate"] if cum > 0 else 0)
    df["tax"] = tax
    df["pat"] = df.ebt - df.tax
    df["net_cash"] = df.cash_in - df.cash_out - df.tax - df.interest + df.facility.diff().fillna(df.facility)
    df.loc[0, "net_cash"] -= capex
    df["cum_cash"] = df.net_cash.cumsum()
    peak = -df.cum_cash.min()
    yearly = df.groupby("year")[["revenue", "rev_spec", "rev_comm", "rev_roast", "cogs", "gross", "var_selling",
                                 "fixed", "ebitda", "dep", "ebit", "interest", "ebt", "tax", "pat", "kg_spec", "kg_comm", "kg_roast"]].sum()
    yearly["gm_pct"] = yearly.gross / yearly.revenue
    yearly["ebitda_pct"] = yearly.ebitda / yearly.revenue
    yearly["npbt_pct"] = yearly.ebt / yearly.revenue
    yearly["npat_pct"] = yearly.pat / yearly.revenue
    # operating break-even: first month after which rolling-3m EBITDA stays >= 0
    roll = df.ebitda.rolling(3).sum()
    be_month = next((int(df.month[i]) for i in range(2, N) if (roll[i:] >= 0).all()), None)
    payback = next((int(df.month[i]) for i in range(N) if df.cum_cash[i] >= 0 and i > df.cum_cash.idxmin()), None)
    # break-even volume (Year-2 fixed cost base, Year-2 mix)
    y2 = yearly.loc[2]
    kg2 = y2.kg_spec + y2.kg_comm + y2.kg_roast
    contrib_per_kg = (y2.gross - y2.var_selling) / kg2
    be_kg = y2.fixed / contrib_per_kg
    return dict(scenario=scn, monthly=df, yearly=yearly, capex=capex, capex_items=a["capex"], peak_cash_need=peak,
                mvc=-df.cum_cash[:12].min() * (1 + a["contingency"]), peak_y1=-df.cum_cash[:12].min(), be_month=be_month, payback_month=payback,
                be_kg_y2=be_kg, contrib_per_kg=contrib_per_kg, unit=ue, fx=fx,
                prices=dict(spec=spec_price, comm=comm_price, roast=roast_price),
                costs=dict(spec=spec_cost, comm=comm_cost, roast=roast_cost))


def tornado(base_key="Base"):
    """One-at-a-time sensitivity on 3-year cumulative EBITDA."""
    base = run(base_key)["yearly"].ebitda.sum()
    tests = [
        ("Specialty price +/-12%", "spec_price_usd_kg", 0.88, 1.12),
        ("Specialty volume +/-30%", "vol_spec", 0.70, 1.30),
        ("Farm-gate premium 25% / 5%", "spec_quality_premium", None, None),
        ("Commercial margin -2% / +5%", "comm_gross_margin", None, None),
        ("Roasted price +/-10%", "roast_price_usd_kg", 0.90, 1.10),
        ("Fixed overhead +/-20%", "other_fixed", 1.20, 0.80),
        ("Payroll +/-20%", "payroll", 1.20, 0.80),
    ]
    res = []
    for label, key, lo, hi in tests:
        vals = []
        for mult, alt in ((lo, "lo"), (hi, "hi")):
            saved = deepcopy(ASSUMPTIONS[key])
            if key == "spec_quality_premium":
                ASSUMPTIONS[key] = 0.25 if alt == "lo" else 0.05
            elif key == "comm_gross_margin":
                ASSUMPTIONS[key] = -0.02 if alt == "lo" else 0.05
            elif isinstance(saved, list):
                ASSUMPTIONS[key] = [v * mult for v in saved]
            else:
                ASSUMPTIONS[key] = saved * mult
            vals.append(run(base_key)["yearly"].ebitda.sum())
            ASSUMPTIONS[key] = saved
        res.append(dict(driver=label, low=vals[0] - base, high=vals[1] - base))
    return base, pd.DataFrame(res)


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(__file__), "..", "data", "model")
    os.makedirs(out, exist_ok=True)
    for s in SCENARIOS:
        r = run(s)
        r["monthly"].to_csv(os.path.join(out, f"monthly_{s}.csv"), index=False)
        r["yearly"].to_csv(os.path.join(out, f"yearly_{s}.csv"))
        y = r["yearly"]
        print(f"\n=== {s}: capex {r['capex']/1e5:.1f} L | peak cash {r['peak_cash_need']/1e5:.1f} L | "
              f"MVC {r['mvc']/1e5:.1f} L | BE month {r['be_month']} | payback {r['payback_month']} | "
              f"BE vol Y2 {r['be_kg_y2']/1000:.1f} t @ Rs{r['contrib_per_kg']:.0f}/kg")
        print((y[["revenue", "gross", "ebitda", "ebit", "interest", "ebt", "pat"]] / 1e5).round(1).to_string())
        print(y[["gm_pct", "ebitda_pct", "npbt_pct", "npat_pct"]].round(3).to_string())
    for k, v in unit_economics().items():
        print(k, {kk: round(vv, 2) for kk, vv in v.items()})
    b, t = tornado()
    print("tornado base", round(b / 1e5, 1)); print((t.set_index("driver") / 1e5).round(1))
