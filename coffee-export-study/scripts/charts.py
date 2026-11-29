"""Charts for the Kerala coffee export feasibility report (matplotlib, print/light mode)."""
import os, sys
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

sys.path.insert(0, os.path.dirname(__file__))
import model

ROOT = os.path.join(os.path.dirname(__file__), "..")
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "report", "charts")
os.makedirs(OUT, exist_ok=True)

# reference palette (light mode) - fixed slot order
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
SEQ = ["#cfe2f8", "#9cc4f0", "#5fa0e8", "#257de0", "#1a5ea8"]  # one-hue blue ramp
SCN = {"Worst": ORANGE, "Base": BLUE, "Best": AQUA}

plt.rcParams.update({
    "font.family": "Inter", "font.size": 9, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "axes.titleweight": "semibold", "axes.titlesize": 10.5, "axes.titlecolor": INK, "axes.titlelocation": "left",
    "legend.frameon": False, "figure.dpi": 200, "text.parse_math": False,
})


def save(fig, name):
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, name), dpi=200, facecolor="white")
    plt.close(fig)


def rbar(ax, y, w, color, **kw):
    """horizontal bars, thin, with surface gap."""
    return ax.barh(y, w, color=color, height=0.62, edgecolor="white", linewidth=1.5, **kw)


def load_partner(f):
    d = pd.read_csv(os.path.join(DATA, f))
    w = d[d.partnerDesc == "World"]
    d = d[d.partnerDesc != "World"].groupby("partnerDesc", as_index=False)[["primaryValue", "netWgt"]].sum()
    d["usd_kg"] = d.primaryValue / d.netWgt
    return d.sort_values("primaryValue", ascending=False), w


def world(f):
    d = pd.read_csv(os.path.join(DATA, f)).groupby("reporterDesc", as_index=False)[["primaryValue", "netWgt"]].sum()
    d["usd_kg"] = d.primaryValue / d.netWgt.replace(0, float("nan"))
    return d.sort_values("primaryValue", ascending=False)


def main():
    # 1. India green-coffee exports trend (value only -> one axis), annotate volume
    years, vals, vols = [], [], []
    for y in range(2020, 2026):
        f = f"india_x_090111_by_partner_{y}.csv" if y < 2025 else "india_x_090111_2025.csv"
        _, w = load_partner(f)
        years.append(y); vals.append(w.primaryValue.iloc[0] / 1e6); vols.append(w.netWgt.iloc[0] / 1e6)
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 2.6))
    axs[0].bar(years, vals, color=BLUE, width=0.6, edgecolor="white", linewidth=1.5)
    for x, v in zip(years, vals):
        axs[0].text(x, v + 20, f"${v:,.0f}M", ha="center", fontsize=7.5, color=INK)
    axs[0].set_title("Export value, US$ million"); axs[0].set_ylim(0, max(vals) * 1.15)
    axs[1].bar(years, [v / q for v, q in zip(vals, vols)], color=BLUE, width=0.6, edgecolor="white", linewidth=1.5)
    for x, v, q in zip(years, vals, vols):
        axs[1].text(x, v / q + 0.08, f"${v/q:.2f}", ha="center", fontsize=7.5, color=INK)
        axs[1].text(x, 0.15, f"{q:.0f}kt", ha="center", fontsize=6.5, color="white")
    axs[1].set_title("Unit value, US$/kg  (volume in bar)"); axs[1].set_ylim(0, 7)
    for a in axs: a.set_xticks(years)
    save(fig, "01_india_trend.png")

    # 2. India top destinations 2025 (value) + price paid
    d, _ = load_partner("india_x_090111_2025.csv")
    top = d.head(12).iloc[::-1]
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.3), gridspec_kw={"width_ratios": [1.4, 1]})
    rbar(axs[0], top.partnerDesc, top.primaryValue / 1e6, BLUE)
    for i, v in enumerate(top.primaryValue / 1e6):
        axs[0].text(v + 3, i, f"{v:,.0f}", va="center", fontsize=7, color=INK)
    axs[0].set_title("Value bought, US$ million")
    axs[0].grid(axis="y", visible=False)
    rbar(axs[1], top.partnerDesc, top.usd_kg, BLUE)
    avg = (d.primaryValue.sum() / d.netWgt.sum())
    axs[1].axvline(avg, color=INK2, lw=1, ls="--")
    axs[1].text(avg + 0.05, 11.6, f"avg ${avg:.2f}", fontsize=7, color=INK2)
    for i, v in enumerate(top.usd_kg):
        axs[1].text(v + 0.08, i, f"{v:.2f}", va="center", fontsize=7, color=INK)
    axs[1].set_yticklabels([]); axs[1].set_title("Price paid, US$/kg"); axs[1].set_xlim(0, 9)
    axs[1].grid(axis="y", visible=False)
    save(fig, "02_india_destinations.png")

    # 3. world importers 2024
    wm = world("world_m_090111.csv").head(12).iloc[::-1]
    tot = world("world_m_090111.csv").primaryValue.sum()
    fig, ax = plt.subplots(figsize=(7.2, 3.0))
    rbar(ax, wm.reporterDesc, wm.primaryValue / 1e9, BLUE)
    for i, (v, p) in enumerate(zip(wm.primaryValue, wm.usd_kg)):
        lab = f"${v/1e9:.2f}B  ({100*v/tot:.1f}%)" + (f"  ·  ${p:.2f}/kg" if p == p and p < 50 else "")
        ax.text(v / 1e9 + 0.05, i, lab, va="center", fontsize=7, color=INK)
    ax.set_xlim(0, 8.5); ax.grid(axis="y", visible=False)
    ax.set_title(f"World's largest green-coffee importers, 2024 (total reported ${tot/1e9:.1f}B)")
    save(fig, "03_world_importers.png")

    # 4. world exporters 2024 vs 2023 (Vietnam/Ethiopia missing in 2024 file)
    wx = world("world_x_090111.csv").head(10)
    wx23 = world("world_x_090111_2023.csv").set_index("reporterDesc")
    fig, ax = plt.subplots(figsize=(7.2, 2.9))
    xs = range(len(wx))
    ax.bar([x - 0.2 for x in xs], [wx23.primaryValue.get(c, 0) / 1e9 for c in wx.reporterDesc], width=0.38,
           color=SEQ[1], label="2023", edgecolor="white", linewidth=1.2)
    ax.bar([x + 0.2 for x in xs], wx.primaryValue / 1e9, width=0.38, color=BLUE, label="2024",
           edgecolor="white", linewidth=1.2)
    ax.set_xticks(list(xs)); ax.set_xticklabels([c.replace("United Rep. of ", "") for c in wx.reporterDesc],
                                                rotation=0, fontsize=7.5)
    for x, c, p in zip(xs, wx.reporterDesc, wx.usd_kg):
        ax.text(x + 0.2, wx.primaryValue.iloc[x] / 1e9 + 0.15, f"${p:.2f}", ha="center", fontsize=6.5, color=INK)
    ax.set_title("Top green-coffee exporters, US$B (label = 2024 unit value $/kg)")
    ax.legend(loc="upper right", ncol=2)
    save(fig, "04_world_exporters.png")

    # 5. India exporter league table 2026 YTD (Coffee Board)
    ex = pd.DataFrame([
        ("CCL Products", 38414), ("Louis Dreyfus Co. India", 32709), ("Indus Coffee", 23899),
        ("NKG India Coffee", 23666), ("Allana Consumer Products", 21520), ("Tata Consumer Products", 21271),
        ("ofi (Olam) India", 20082), ("Vidya Herbs", 15656), ("Sucden Coffee India", 15557),
        ("S.L.N. Coffee", 15096), ("ECOM Commodities India", 13888), ("Hangal Coffee Exporting", 13343),
    ], columns=["name", "t"]).iloc[::-1]
    fig, ax = plt.subplots(figsize=(7.2, 3.1))
    rbar(ax, ex.name, ex.t / 1000, BLUE)
    for i, v in enumerate(ex.t / 1000):
        ax.text(v + 0.4, i, f"{v:.1f} kt  ({100*v*1000/414353:.1f}%)", va="center", fontsize=7, color=INK)
    ax.set_xlim(0, 48); ax.grid(axis="y", visible=False)
    ax.set_title("India's largest coffee exporters, 1 Jan – 17 Nov 2026 (kt, share of 414 kt)", loc="center")
    save(fig, "05_exporters_2026.png")

    # 6. value chain: Wayanad robusta, Rs/kg green-equivalent
    ue = model.unit_economics()["Robusta Cherry AB (commercial)"]
    fx = model.MARKET["fx_inr_usd"]
    steps = [("Farmer: dried cherry\n(per kg raw)", ue["raw_per_kg"]),
             ("Clean-coffee\nequivalent", ue["clean_cost"]),
             ("Exporter FOB\ncost (Kochi)", ue["landed_fob_cost"]),
             ("Export price FOB\nLIFFE+$380", ue["fob_price"]),
             ("CIF Genoa\n(+freight/ins.)", ue["fob_price"] + 0.13 * fx),
             ("Importer → roaster\n(+5%)", (ue["fob_price"] + 0.13 * fx) * 1.05)]
    fig, ax = plt.subplots(figsize=(7.2, 2.7))
    ax.bar([s[0] for s in steps], [s[1] for s in steps], color=[SEQ[1], SEQ[2], SEQ[3], BLUE, BLUE, BLUE],
           width=0.6, edgecolor="white", linewidth=1.5)
    for i, (_, v) in enumerate(steps):
        ax.text(i, v + 6, f"₹{v:,.0f}\n${v/fx:.2f}", ha="center", fontsize=7, color=INK)
    ax.set_ylim(0, 430); ax.tick_params(axis="x", labelsize=7)
    ax.set_title("Robusta value chain at 20-Nov-2026 prices (₹ per kg)")
    save(fig, "06_value_chain.png")

    # 7. unit economics margin by product
    U = model.unit_economics()
    names = list(U.keys())
    m = [U[n]["margin_pct"] * 100 for n in names]
    fig, ax = plt.subplots(figsize=(7.2, 2.6))
    cols = [ORANGE if v < 0 else BLUE for v in m]
    y = range(len(names))[::-1]
    ax.barh(list(y), m, color=cols, height=0.6, edgecolor="white", linewidth=1.5)
    ax.set_yticks(list(y)); ax.set_yticklabels(names, fontsize=7.5)
    ax.axvline(0, color=INK2, lw=0.8)
    for yy, v, n in zip(y, m, names):
        ax.text(v + (1 if v >= 0 else -1), yy, f"{v:+.1f}%  (₹{U[n]['margin']:+.0f}/kg)", va="center",
                ha="left" if v >= 0 else "right", fontsize=7, color=INK)
    ax.set_xlim(-32, 66); ax.grid(axis="y", visible=False)
    ax.set_title("Gross margin % at 20-Nov-2026 spot prices", loc="center")
    save(fig, "07_unit_margins.png")

    # 8. cumulative cash curves
    fig, ax = plt.subplots(figsize=(7.2, 2.9))
    for s in ["Worst", "Base", "Best"]:
        r = model.run(s)
        df = r["monthly"]
        ax.plot(df.month, df.cum_cash / 1e5, color=SCN[s], lw=2, label=s)
        lo = df.cum_cash.idxmin()
        ax.scatter([df.month[lo]], [df.cum_cash[lo] / 1e5], s=22, color=SCN[s], edgecolor="white", zorder=3)
        ax.text(df.month.iloc[-1] + 0.5, df.cum_cash.iloc[-1] / 1e5, f"{s}  ₹{df.cum_cash.iloc[-1]/1e5:,.0f}L",
                va="center", fontsize=7.5, color=INK)
    ax.axhline(0, color=INK2, lw=0.8)
    ax.set_xlim(1, 44); ax.set_xticks([1, 6, 12, 18, 24, 30, 36])
    ax.set_xlabel("Month (1 = Jan 2027)"); ax.set_title("Cumulative cash position, ₹ lakh (after capex, WC finance & tax)")
    ax.legend(loc="lower left", ncol=3)
    save(fig, "08_cash_curve.png")

    # 9. yearly revenue and EBITDA by scenario (two separate panels, one axis each)
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 2.6))
    w = 0.26
    for j, s in enumerate(["Worst", "Base", "Best"]):
        y = model.run(s)["yearly"]
        axs[0].bar([i + (j - 1) * w for i in range(3)], y.revenue / 1e7, width=w, color=SCN[s], label=s,
                   edgecolor="white", linewidth=1.2)
        axs[1].bar([i + (j - 1) * w for i in range(3)], y.ebitda / 1e5, width=w, color=SCN[s], label=s,
                   edgecolor="white", linewidth=1.2)
    for a, t in zip(axs, ["Revenue, ₹ crore", "EBITDA, ₹ lakh"]):
        a.set_xticks(range(3)); a.set_xticklabels(["Year 1", "Year 2", "Year 3"]); a.set_title(t)
    axs[1].axhline(0, color=INK2, lw=0.8)
    axs[0].legend(loc="upper left")
    save(fig, "09_scenarios.png")

    # 10. tornado
    base, t = model.tornado()
    t["span"] = t.high.abs() + t.low.abs()
    t = t.sort_values("span")
    fig, ax = plt.subplots(figsize=(7.2, 2.7))
    ax.barh(t.driver, t.low / 1e5, color=ORANGE, height=0.6, edgecolor="white", linewidth=1.5, label="Downside")
    ax.barh(t.driver, t.high / 1e5, color=BLUE, height=0.6, edgecolor="white", linewidth=1.5, label="Upside")
    ax.axvline(0, color=INK2, lw=0.8)
    for i, (lo, hi) in enumerate(zip(t.low / 1e5, t.high / 1e5)):
        ax.text(lo - 2, i, f"{lo:+.0f}".replace("-", "−"), va="center", ha="right", fontsize=7, color=INK)
        ax.text(hi + 2, i, f"{hi:+.0f}", va="center", ha="left", fontsize=7, color=INK)
    ax.set_xlim(-150, 150); ax.grid(axis="y", visible=False); ax.tick_params(axis="y", labelsize=7.5)
    ax.set_title(f"Sensitivity of 3-year cumulative EBITDA (base ₹{base/1e5:.0f} lakh), change in ₹ lakh")
    ax.legend(loc="lower right", ncol=2)
    save(fig, "10_tornado.png")

    # 11. grade mix of India's 2026 exports (Coffee Board, GBE tonnes)
    g = pd.Series({"Robusta cherry": 172134, "Instant (GBE)*": 159552, "Arabica plantation": 46551,
                   "Robusta parchment": 23302, "Arabica cherry": 12227, "Roasted & R&G": 587})
    fig, ax = plt.subplots(figsize=(7.2, 2.2))
    g = g.sort_values()
    rbar(ax, g.index, g.values / 1000, BLUE)
    for i, v in enumerate(g.values / 1000):
        ax.text(v + 1.5, i, f"{v:.1f} kt ({100*v*1000/g.sum():.1f}%)", va="center", fontsize=7, color=INK)
    ax.set_xlim(0, 210); ax.grid(axis="y", visible=False)
    ax.set_title("What India exports: 1 Jan – 17 Nov 2026, thousand tonnes green-bean-equivalent")
    save(fig, "11_grade_mix.png")
    print("charts written to", OUT)


if __name__ == "__main__":
    main()
