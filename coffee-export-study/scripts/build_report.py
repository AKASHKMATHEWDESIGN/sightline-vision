"""Assemble the feasibility study (HTML -> PDF via WeasyPrint)."""
import os, sys
from copy import deepcopy
import pandas as pd
import weasyprint

sys.path.insert(0, os.path.dirname(__file__))
import model

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA = os.path.join(ROOT, "data")
CH = os.path.join(ROOT, "report", "charts")
OUT_PDF = os.path.join(ROOT, "Kerala_Coffee_Export_Feasibility_Study.pdf")

L = lambda v: f"{'−' if v < 0 else ''}₹{abs(v)/1e5:,.1f} L"          # lakh
CR = lambda v: f"₹{v/1e7:,.2f} Cr"         # crore
P = lambda v: f"{v*100:,.1f}%"


def img(name, caption=None):
    c = f'<div class="cap">{caption}</div>' if caption else ""
    return f'<figure><img src="file://{CH}/{name}"/>{c}</figure>'


def table(head, rows, cls=""):
    h = "".join(f"<th>{x}</th>" for x in head)
    b = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="{cls}"><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>'


# ------------------------------------------------------------------ data prep
R = {s: model.run(s) for s in ["Worst", "Base", "Best"]}
B = R["Base"]
U = model.unit_economics()
M = model.MARKET
A = model.ASSUMPTIONS
fx = M["fx_inr_usd"]

# micro-pilot (absolute floor): 5 t specialty, no commercial FCL in year 1
saved = deepcopy(A)
A["vol_spec"] = [5, 40, 90]; A["vol_comm_fcl"] = [0, 6, 12]
MICRO = model.run("Base")
A.clear(); A.update(saved)

india25 = pd.read_csv(os.path.join(DATA, "india_x_090111_2025.csv"))
world25 = india25[india25.partnerDesc == "World"].iloc[0]
india24 = pd.read_csv(os.path.join(DATA, "india_x_090111_by_partner_2024.csv"))
world24 = india24[india24.partnerDesc == "World"].iloc[0]
lines25 = pd.read_csv(os.path.join(DATA, "india_x_coffee_lines_world_2025.csv")).set_index("cmdCode")

wm = pd.read_csv(os.path.join(DATA, "world_m_090111.csv")).groupby("reporterDesc")[["primaryValue", "netWgt"]].sum()
wm_tot = wm.primaryValue.sum()
india_imp = wm.loc["India"]

base_y = B["yearly"]


def pl_rows(r):
    y = r["yearly"]
    keys = [("Revenue", "revenue"), ("  Specialty", "rev_spec"), ("  Commercial", "rev_comm"), ("  Roasted", "rev_roast"),
            ("COGS", "cogs"), ("Gross profit", "gross"), ("Variable selling (bank/FX, agents)", "var_selling"),
            ("Fixed opex (payroll, rent, travel, shows…)", "fixed"), ("EBITDA", "ebitda"), ("Depreciation", "dep"),
            ("EBIT", "ebit"), ("Interest on packing credit", "interest"), ("Net profit before tax", "ebt"),
            ("Tax (25.17%, after loss carry-forward)", "tax"), ("Net profit after tax", "pat")]
    rows = []
    for lab, k in keys:
        cls = "b" if k in ("gross", "ebitda", "ebt", "pat", "revenue") else ""
        rows.append([f'<span class="{cls}">{lab}</span>'] + [f'<span class="{cls}">{L(y.loc[i, k])}</span>' for i in (1, 2, 3)])
    return rows


def margin_rows():
    rows = []
    for s in ["Worst", "Base", "Best"]:
        y = R[s]["yearly"]
        for i in (1, 2, 3):
            rows.append([s if i == 1 else "", f"Year {i}", P(y.loc[i, "gm_pct"]), P(y.loc[i, "ebitda_pct"]),
                         P(y.loc[i, "npbt_pct"]), P(y.loc[i, "npat_pct"])])
    return rows


scn_rows = []
for s in ["Worst", "Base", "Best"]:
    r = R[s]
    pb = f"Month {r['payback_month']}" if r["payback_month"] else "Not within 36 months"
    be = f"Month {r['be_month']}" if r["be_month"] else "Not reached"
    scn_rows.append([s, L(r["mvc"]), L(-r["monthly"].cum_cash.min()), be, pb,
                     f"{r['be_kg_y2']/1000:,.0f} t/yr", L(r["yearly"].ebitda.sum()), L(r["yearly"].pat.sum())])

ue_rows = []
for k, v in U.items():
    ue_rows.append([k, f"₹{v['raw_per_kg']:,.0f}", f"₹{v['clean_cost']:,.0f}", f"₹{v['landed_fob_cost']:,.0f}",
                    f"₹{v['fob_price']:,.0f}<br/><span class='m'>${v['fob_price']/fx:,.2f}/kg</span>",
                    f"<b>{'+' if v['margin']>=0 else '−'}₹{abs(v['margin']):,.0f}</b>", f"<b>{P(v['margin_pct'])}</b>"])

capex_rows = [[k, L(v)] for k, v in A["capex"].items()] + [["<b>Total fixed capital (CapEx)</b>", f"<b>{L(B['capex'])}</b>"]]

ycols = ["Year 1 (2027)", "Year 2 (2028)", "Year 3 (2029)"]
opex_rows = [
    ["Payroll (founder draw, QC/ops lead, procurement/FPO coordinator, accounts; +sales & Q-grader from Y2)"] + [L(x * 12) for x in A["payroll"]],
    ["Rent (Kalpetta/Sulthan Bathery office + 1,500 sq ft godown), utilities, internet"] + [L(x) for x in (396_000, 554_000, 713_000)],
    ["Travel, samples & courier (300 g samples to roasters), IT/SaaS, insurance, CA/CHA retainers"] + [L(x * 12 - y) for x, y in zip(A["other_fixed"], (396_000, 554_000, 713_000))],
    ["Trade shows & buyer visits (World of Coffee, SCA Expo, Coffee Board pavilions)"] + [L(x) for x in A["trade_shows"]],
    ["<b>Total fixed operating cost</b>"] + [f"<b>{L(base_y.loc[i,'fixed'])}</b>" for i in (1, 2, 3)],
]

wc_rows = [
    ["Specialty inventory: buy Jan–Apr (harvest), ship Apr–Dec", f"{A['vol_spec'][0]} t × ₹{U['Wayanad GI fine robusta micro-lot (specialty)']['landed_fob_cost']:,.0f}/kg",
     L(A['vol_spec'][0] * 1000 * U['Wayanad GI fine robusta micro-lot (specialty)']['landed_fob_cost'])],
    ["Commercial FCL (19.2 t, back-to-back), cash out at purchase, in 30 days after B/L (CAD)", f"{A['vol_comm_fcl'][0]} FCL × ₹{B['costs']['comm']:,.0f}/kg",
     L(A['vol_comm_fcl'][0] * 19200 * B['costs']['comm'])],
    ["Fixed opex runway until gross profit covers overhead", "≈ 12 months", L(base_y.loc[1, "fixed"])],
    ["Peak cumulative cash need in Year 1 (model, month-by-month)", "", f"<b>{L(B['peak_y1'])}</b>"],
    ["+15% contingency → <b>Recommended Phase-1 capital</b>", "", f"<b>{L(B['mvc'])}</b>"],
]

# ------------------------------------------------------------------ HTML
CSS = """
html { background: #fff; } @page { size: A4; margin: 18mm 16mm 18mm 16mm;
  @bottom-left { content: "Kerala Coffee Export: Feasibility Study & Business Plan · Nov 2026"; font: 7pt Inter; color: #888; }
  @bottom-right { content: "Page " counter(page) " of " counter(pages); font: 7pt Inter; color: #888; } }
@page cover { margin: 0; @bottom-left { content: none } @bottom-right { content: none } }
* { box-sizing: border-box; }
body { font-family: Inter, sans-serif; font-size: 8.9pt; line-height: 1.5; color: #1d1d1f; }
h1 { font-size: 19pt; margin: 0 0 4mm; color: #10233f; page-break-before: always; letter-spacing: -0.2px; }
h1 .n { color: #257de0; margin-right: 6px; }
h2 { font-size: 12.5pt; color: #10233f; margin: 7mm 0 2mm; border-bottom: 1px solid #dde3ea; padding-bottom: 1.5mm; }
h3 { font-size: 10pt; color: #10233f; margin: 5mm 0 1.5mm; }
p { margin: 0 0 2.4mm; }
table { width: 100%; border-collapse: collapse; margin: 2mm 0 4mm; font-size: 7.9pt; page-break-inside: auto; }
tr { page-break-inside: avoid; }
th { background: #10233f; color: #fff; text-align: left; padding: 4px 6px; font-weight: 600; }
td { padding: 3.5px 6px; border-bottom: 1px solid #e8ecf1; vertical-align: top; }
tbody tr:nth-child(even) td { background: #f6f8fb; }
table.num td:not(:first-child), table.num th:not(:first-child) { text-align: right; }
table.lnum td:nth-child(n+3), table.lnum th:nth-child(n+3) { text-align: right; }
.b { font-weight: 700; }
.m { color: #666; font-size: 7pt; }
figure { margin: 2mm 0 4mm; page-break-inside: avoid; }
figure img { width: 100%; }
.cap { font-size: 7.2pt; color: #666; margin-top: 1mm; }
.box { border-left: 3px solid #257de0; background: #f2f7fd; padding: 3mm 4mm; margin: 3mm 0 4mm; page-break-inside: avoid; }
.warn { border-left-color: #f47230; background: #fff5ef; }
.good { border-left-color: #00a37f; background: #effaf6; }
.kpis { display: flex; gap: 3mm; margin: 3mm 0 4mm; }
.kpi { flex: 1; border: 1px solid #dde3ea; border-radius: 4px; padding: 2.5mm 3mm; }
.kpi .v { font-size: 14pt; font-weight: 700; color: #10233f; }
.kpi .l { font-size: 7pt; color: #666; }
ul, ol { margin: 0 0 2.5mm; padding-left: 5mm; }
li { margin-bottom: 1mm; }
.cover { page: cover; height: 290mm; background: #10233f; color: #fff; padding: 26mm 22mm 0; display: flex; flex-direction: column; }
.cover .t1 { font-size: 30pt; font-weight: 700; line-height: 1.15; margin-top: 22mm; }
.cover .t2 { font-size: 13pt; color: #9cc4f0; margin-top: 6mm; }
.cover .t3 { font-size: 9.5pt; color: #cfd8e3; margin-top: 18mm; line-height: 1.7; }
.cover .tag { font-size: 8pt; letter-spacing: 2px; color: #9cc4f0; text-transform: uppercase; }
.cover .foot { margin-top: auto; margin-bottom: 20mm; font-size: 7.5pt; color: #9fb0c4; border-top: 1px solid #2c4466; padding-top: 4mm; }
.two { display: flex; gap: 5mm; } .two > div { flex: 1; }
.small { font-size: 7.4pt; color: #555; }
.verdict { font-size: 13pt; font-weight: 700; color: #10233f; }
.src a { color: #257de0; text-decoration: none; word-break: break-all; }
.toc li { margin-bottom: 1.6mm; }
"""

bm = U["Robusta Cherry AB (commercial)"]
sp = U["Wayanad GI fine robusta micro-lot (specialty)"]

html = f"""<html><head><meta charset="utf-8"><title>Kerala Coffee Export Feasibility</title><style>{CSS}</style></head><body>

<div class="cover">
 <div class="tag">Institutional feasibility study · Business plan</div>
 <div class="t1">Exporting Coffee Beans from Kerala</div>
 <div class="t2">Sourcing, buyers, trade flows, unit economics, capital required, and how to make it profitable</div>
 <div class="t3">
  Origin: Wayanad and the Malabar belt, Kerala, India<br/>
  Product: green coffee (HS 0901.11), mainly Wayanad GI Robusta, plus specialty micro-lots and roasted private label<br/>
  Target markets: Italy, Germany, Belgium/Netherlands, Russia, MENA (Libya, Algeria, Jordan, GCC), USA/Korea specialty<br/><br/>
  Data cut-off: 23 November 2026 (Coffee Board daily market report), UN Comtrade 2020–2025<br/>
  Prepared: 29 November 2026
 </div>
 <div class="foot">All prices are dated and sourced. The financial model is reproducible: scripts/model.py in this folder.
 Figures are estimates for planning, not investment, legal or tax advice. Re-verify live prices before contracting.</div>
</div>

<h1 style="page-break-before:avoid">Contents</h1>
<ol class="toc">
<li><b>Executive summary:</b> direct answers to your questions</li>
<li><b>Phase 1:</b> research and analytics toolkit (installed and used)</li>
<li><b>Phase 2A:</b> product, HS codes, bill of materials and Kerala sourcing</li>
<li><b>Phase 2B:</b> where Indian coffee goes, who buys it, and at what price</li>
<li><b>Phase 2C:</b> competition: global origins and Indian exporters</li>
<li><b>Phase 2D:</b> customer segmentation and verified buyer list</li>
<li><b>Regulation and compliance:</b> licences, EUDR, tariffs, shipping risk</li>
<li><b>Phase 3:</b> financial architecture and unit economics</li>
<li><b>Phase 3 (continued):</b> profitability, break-even and sensitivity</li>
<li><b>How to lock in profit:</b> 12 mechanisms</li>
<li><b>Phase 4:</b> investment verdict</li>
<li><b>Phase 4:</b> scale roadmap (Months 1–3, 4–12, Years 2–3)</li>
<li><b>Phase 4:</b> product diversification strategy</li>
<li><b>Appendix:</b> sources, data files and methodology</li>
</ol>

<h1><span class="n">1</span>Executive summary</h1>
<div class="kpis">
 <div class="kpi"><div class="v">${world25.primaryValue/1e9:.2f}B</div><div class="l">India green-coffee exports 2025 (UN Comtrade, HS 090111)</div></div>
 <div class="kpi"><div class="v">85,150 t</div><div class="l">Kerala output 2025-26 (97% Robusta), Coffee Board post-blossom</div></div>
 <div class="kpi"><div class="v">{L(B['mvc'])}</div><div class="l">Recommended Phase-1 capital (base case)</div></div>
 <div class="kpi"><div class="v">Month {B['be_month']}</div><div class="l">EBITDA break-even, base case (cash payback month {B['payback_month']})</div></div>
</div>

<h3>Your questions, answered directly</h3>
<p><b>1. Where does Kerala coffee go?</b> Kerala grows almost only Robusta, mostly in Wayanad. It leaves through Kochi and Mangalore as "Indian Robusta Cherry AB/AA" and "Robusta Parchment". In 2025 India's largest green-coffee buyers by value were <b>Italy (23%), Germany (12%), Belgium (10%), UAE, Jordan, Libya, Kuwait, Egypt, Korea and the Netherlands</b> (UN Comtrade). Coffee Board export permits for 1 Jan–17 Nov 2026 show <b>Italy 63.6 kt, Germany 34.3 kt, Russia 32.6 kt, UAE 22.3 kt, Turkey 19.5 kt, Libya 16.2 kt, Belgium 16.0 kt</b>. Italian espresso blends are the anchor market for Indian Robusta.</p>
<p><b>2. To whom?</b> Mostly not to roasters directly. About <b>77% of India's 2026 exports went through just 20 exporters</b>. These include multinational traders (Louis Dreyfus, NKG, ofi/Olam, Sucden, ECOM), soluble-coffee makers (CCL, Tata, Nestlé) and established Indian houses (Allana, Hangal, SLN). They sell to importers and traders in Trieste, Genoa, Hamburg and Antwerp, who then supply roasters such as Lavazza, Tchibo and JDE. The specialty and MENA buyers a newcomer can realistically reach are named in Section 6.</p>
<p><b>3. At what price do exporters buy and sell?</b> On 20 Nov 2026 Karnataka raw Robusta <b>dried cherry traded at ₹9,250–10,000 per 50 kg</b> (≈₹{bm['raw_per_kg']:.0f}/kg). That is ≈₹{bm['clean_cost']:.0f}/kg once hulled to clean bean. Exporters sold <b>Robusta Cherry AB at LIFFE + $350–415/t</b>, about <b>${bm['fob_price']/fx:.2f}/kg (₹{bm['fob_price']:.0f}) FOB</b>. Parchment AB fetched LIFFE + $1,300–1,500 (≈${U['Robusta Parchment AB (commercial)']['fob_price']/fx:.2f}/kg). Across all grades India averaged <b>${world25.primaryValue/world25.netWgt:.2f}/kg</b> in 2025, against $4.35 in 2024 and $2.24 in 2020.</p>
<p><b>4. What is the scope?</b> The market is large and growing: the world imported <b>${wm_tot/1e9:.1f}B</b> of green coffee in 2024, India exported a record $2.06B of all coffee in 2025, and Jan–Jun 2026 was up 25%. But plain commodity exporting is a <b>scale-and-spread game with 1–3% margins</b>, dominated by multinationals. <b>At this week's prices a newcomer buying cherry in the market and shipping Cherry AB would lose about ₹{-bm['margin']:.0f}/kg ({P(bm['margin_pct'])})</b>. Futures fell to a 2.75-year low and domestic prices have not followed yet.</p>
<p><b>5. How can you assure profit?</b> Do not compete on bulk commodity. The model that works for a new Kerala entrant is an <b>asset-light, specialty-led origin exporter</b>:</p>
<ul>
<li>Buy traceable, high-quality cherry or parchment from Wayanad farmers and FPOs at a 10–20% premium, using GI "Wayanad Robusta" and EUDR-ready geolocation as the selling point.</li>
<li>Sell micro-lots at about <b>${A['spec_price_usd_kg']:.2f}/kg FOB</b>, for a ~{P(sp['margin_pct'])} gross margin.</li>
<li>Trade commercial FCLs only back-to-back, when the spread is positive.</li>
<li>Add roasted private label (≈38% gross margin) once quality and buyers are proven.</li>
</ul>
<p>Section 10 lists the 12 concrete profit-protection mechanisms: FOB terms, price-to-be-fixed contracts with a LIFFE hedge, LC/CAD payment, ECGC cover, grade arbitrage and others.</p>

<div class="box"><span class="verdict">Verdict: conditional GO, as a specialty-led origin exporter. NO-GO as a bulk commodity trader.</span><br/>
Base case: {L(B['mvc'])} Phase-1 capital, EBITDA break-even in month {B['be_month']}. Year-3 revenue {CR(base_y.loc[3,'revenue'])} with
EBITDA margin {P(base_y.loc[3,'ebitda_pct'])} and net margin after tax {P(base_y.loc[3,'npat_pct'])}. The worst case (specialty prices 12% lower, volumes 30% lower) <b>never breaks even</b>.
The whole thesis therefore rests on one fact you can test cheaply: whether 3–5 importers will commit to Wayanad micro-lots at ≥ $6.80/kg. Run the ₹{MICRO['mvc']/1e5:.0f} L micro-pilot first.</div>

<h1><span class="n">2</span>Phase 1: research &amp; analytics toolkit</h1>
<p>Every tool below is free and open-source or an official free government API, with no paid subscription. Each was installed in this workspace and used to produce the numbers in this report. Corporate trade databases (Panjiva, Volza, Trade Atlas) are paid, so they were deliberately excluded.</p>
{table(["Tool / source", "Type", "Why it is optimal", "Used here for"], [
 ["<b>comtradeapicall</b> (UN official Python client)", "Trade data API", "Official UN Comtrade data; the public preview endpoint needs no API key; HS-6 by partner and year", "India HS 090111 exports by partner 2020–25; world importers and exporters 2023–24; mirror imports from India"],
 ["<b>Playwright</b> + headless Chromium", "Browser automation", "Coffee Board publishes daily PDFs behind ASP.NET postback links that curl cannot reach", "Downloaded the live 23-Nov-2026 Market Report and 17-Nov-2026 Export Report (country, exporter and grade tables)"],
 ["<b>Crawl4AI 0.9.6</b>, <b>Scrapy 2.20</b>", "Deep crawling", "Best free crawlers for scaling to B2B directories and importer sites, with JS rendering and politeness controls", "Installed for the next step: crawling importer websites and trade-fair exhibitor lists (Section 12)"],
 ["<b>requests + BeautifulSoup4</b>", "Scraping", "Lightweight parsing of static government pages", "Indexed the Coffee Board market-study library and exporter directory"],
 ["<b>pypdf / pdfplumber</b>", "PDF extraction", "Extracts tables from government PDFs", "Parsed 8 Coffee Board PDFs: embassy importer lists for Germany, Algeria and Bahrain; the exporter database; registration rules"],
 ["<b>pandas / numpy</b>", "Analytics", "Industry standard", "Trade aggregation; the 36-month, 3-scenario financial model (scripts/model.py)"],
 ["<b>Matplotlib / Seaborn</b>", "Charts", "Publication-quality static charts for print", "11 charts in this report"],
 ["<b>WeasyPrint 70</b> (ReportLab as fallback)", "PDF generation", "HTML/CSS to PDF with paged media, running footers and page counters", "This document"],
 ["Live web search", "Research", "Fills gaps: futures, EUDR status, freight, tariffs", "Dated price points and regulation (all cited in the Appendix)"],
])}
<div class="box"><b>Free buyer-discovery tools to use next</b> (no subscription):
<ul>
<li><b>ImportYeti</b>: free US bill-of-lading search. Search "India" + "coffee" to see exactly which US importers receive Indian green coffee and from which shipper.</li>
<li><b>Coffee Board Trade Enquiry portal</b> and its embassy market-study reports, the source of the Germany, Algeria and Bahrain importer lists in Section 6.</li>
<li><b>ITC Trade Map</b>: free registration for developing-country users; gives 8-digit mirror data.</li>
<li><b>Algrano, Beyco, Raw Material</b>: direct-to-roaster green-coffee marketplaces named in Coffee Board's Germany report.</li>
<li><b>OpenCorporates and EU VIES VAT check</b>: verify that any buyer legally exists before you ship.</li>
</ul></div>
<p class="small">Environment note: the network allowlist initially blocked UN Comtrade and Coffee Board. Both hosts were added to the workspace environment (with your approval prompt), and the data was then pulled live.</p>

<h1><span class="n">3</span>Phase 2A: product, HS codes, bill of materials and Kerala sourcing</h1>
<h2>3.1 HS classification</h2>
{table(["Code", "Description", "India export 2025 (Comtrade)", "Unit value"], [
 ["<b>0901.11</b>", "Coffee, not roasted, not decaffeinated (green beans): <b>the core product</b>", f"${lines25.loc[90111,'primaryValue']/1e6:,.0f}M · {lines25.loc[90111,'netWgt']/1e6:,.0f} kt", f"${lines25.loc[90111,'primaryValue']/lines25.loc[90111,'netWgt']:.2f}/kg"],
 ["0901.12", "Green, decaffeinated", f"${lines25.loc[90112,'primaryValue']/1e6:,.1f}M", f"${lines25.loc[90112,'primaryValue']/lines25.loc[90112,'netWgt']:.2f}/kg"],
 ["0901.21", "Roasted, not decaffeinated (diversification)", f"${lines25.loc[90121,'primaryValue']/1e6:,.1f}M", f"${lines25.loc[90121,'primaryValue']/lines25.loc[90121,'netWgt']:.2f}/kg"],
 ["2101.11", "Instant / soluble coffee extracts", f"${lines25.loc[210111,'primaryValue']/1e6:,.0f}M", f"${lines25.loc[210111,'primaryValue']/lines25.loc[210111,'netWgt']:.2f}/kg"],
], "lnum")}
<p>India's 8-digit ITC-HS lines under 0901.11 split by grade. The 0901.11.1x lines are Arabica plantation, .2x Arabica cherry, .3x Robusta parchment and .4x Robusta cherry, each sub-coded AB, PB, C, black/brown, bulk or other. For Wayanad Robusta Cherry AB the line is <b>0901.11.41</b>. Verify the exact 8-digit code on ICEGATE / DGFT ITC-HS before filing a shipping bill.</p>

<h2>3.2 Bill of materials: one 20-ft FCL of green coffee (19.2 t, 320 × 60 kg bags)</h2>
{table(["Input", "Quantity / spec", "Indicative cost", "Source / supplier"], [
 ["Dried Robusta cherry (raw)", "≈ 32 t at ~60% out-turn", f"₹{bm['raw_per_kg']:.0f}/kg → ≈ {L(32000*bm['raw_per_kg'])}", "Wayanad growers, FPOs, village traders, ICTA auctions"],
 ["or washed Robusta parchment", "≈ 24 t at ~80% out-turn", f"₹{M['raw_rob_parch_inr_50kg']/50:.0f}/kg", "Estates and growers with pulping units"],
 ["Hulling, grading, colour-sorting (job-work)", "per kg clean", "₹6/kg (commercial) · ₹18/kg (specialty hand-sorted)", "Licensed curing works, e.g. Yeskay Coffee Curing Works (Kalpetta), Neelgiri Coffee Curing Works (Mananthavady)"],
 ["Jute bags, 60 kg (food-grade, unprinted/stencilled)", "330 incl. spares", "₹90–120 each", "Kolkata and Kochi jute mills"],
 ["Hermetic liners (GrainPro or equivalent), specialty only", "1 per bag", "≈ $3–4 each", "GrainPro India distributors"],
 ["Container lining (kraft/dry-bag), desiccants", "1 set", "₹4,000–6,000", "Kochi CFS vendors"],
 ["Fumigation + phytosanitary certificate", "per lot", "₹3,000–5,000", "Approved fumigator; Plant Quarantine Station Kochi"],
 ["Coffee Board export permit + ICO certificate of origin", "per shipment", "Nominal (online e-permit)", "Coffee Board e-permit system"],
 ["Inland haulage Wayanad → Kochi port (~250 km)", "1 truck / FCL", "₹30,000–38,000", "Local transporters"],
 ["CHA / customs broker, CFS handling, THC", "per FCL", "₹18,000–28,000", "Kochi CHAs"],
 ["Quality: moisture, screen size, defect count, cupping", "per lot", "In-house lab (CapEx) + Coffee Board QC (TIES list)", "Own lab + Coffee Board Quality Division"],
])}
<p class="small">Out-turn ratios (60% for dried Robusta cherry, 80% for parchment) are trade-norm assumptions. Measure them on your own first lots, because ±2 points moves cost by ±₹11/kg.</p>

<h2>3.3 Kerala supply base</h2>
<ul>
<li><b>Production:</b> Coffee Board's 2025-26 post-blossom estimate puts Kerala at <b>85,150 t</b> (+17% y/y), of which <b>83,000 t is Robusta</b>. India total is 4.03 lakh t.</li>
<li><b>Wayanad</b> produced &gt; 61,000 t in FY24 (Statista / Coffee Board), about 70% of Kerala's Robusta. It has about <b>60,000 growers, 95% of them smallholders</b>, a fragmented base that is ideal for a quality-premium aggregator.</li>
<li><b>Harvest:</b> Robusta is picked Dec–Mar and dried in Jan–Apr, so working capital peaks Jan–May.</li>
<li><b>Differentiators:</b> GI-registered "Wayanaad Robusta Coffee"; ODOP special mention (2025); GI coffees' export unit values rose about 30% in FY2025-26 (PIB). Coffee Board's "Robusta Kaapi Royale" premium grade sold 6,176 t in 2026 YTD. Monsooned Malabar is cured on the Malabar coast.</li>
</ul>

<h2>3.4 Sourcing prices today (Coffee Board, 20–23 Nov 2026)</h2>
{table(["Raw coffee (Karnataka reference)", "₹ / 50 kg", "₹ / kg raw", "Export differential", "Export FOB ≈"], [
 ["Robusta cherry (dried)", "9,250 – 10,000", f"₹{M['raw_rob_cherry_inr_50kg']/50:.0f}", "LIFFE +350 to +415 $/t (Cherry AB)", f"${bm['fob_price']/fx:.2f}/kg"],
 ["Robusta parchment", "16,500 – 17,000", f"₹{M['raw_rob_parch_inr_50kg']/50:.0f}", "LIFFE +1,300 to +1,500 $/t (Parchment AB)", f"${U['Robusta Parchment AB (commercial)']['fob_price']/fx:.2f}/kg"],
 ["Arabica cherry", "10,500 – 12,000", f"₹{M['raw_ar_cherry_inr_50kg']/50:.0f}", "NY −25 to −30 c/lb (Cherry AB)", f"${U['Arabica Cherry AB (commercial)']['fob_price']/fx:.2f}/kg"],
 ["Arabica parchment", "21,750 – 22,500", f"₹{M['raw_ar_parch_inr_50kg']/50:.0f}", "NY +15 to +18 c/lb (Plantation A)", f"${U['Arabica Plantation A (commercial)']['fob_price']/fx:.2f}/kg"],
])}
<p>Benchmarks on 20 Nov 2026: ICE Robusta Jan-27 <b>$2,881/t</b> (a 2.75-year low, down from a $4,044 peak on 6 Jul 2026); ICE Arabica Mar-27 <b>268.5 c/lb</b>; ICO Robusta indicator 145.25 c/lb; ₹92.98/US$. ICTA auction (19 Nov): Robusta Cherry BBB ₹352/kg, Robusta Parchment BBB ₹320/kg.</p>
{img("06_value_chain.png", "Where each rupee goes on a kilo of Wayanad Robusta. CIF assumes ≈$0.13/kg sea freight and insurance Kochi→Genoa (≈$2,500 per TEU / 19.2 t). Source: Coffee Board 20-Nov-2026; model.")}

<h2>3.5 Competing raw-material origins (global Robusta and green-coffee suppliers)</h2>
{table(["Origin", "2024 exports (Comtrade)", "Unit value $/kg", "Typical MOQ / lead time", "Position vs Indian Robusta"], [
 ["Brazil (conilon + arabica)", "$11.34B · 2,769 kt", "4.09", "FCL; 30–45 days to EU", "Price setter; cheaper natural conilon"],
 ["Viet Nam (Robusta)", "$2.98B (2023)", "2.88 (2023)", "FCL; 25–35 days", "Main Robusta rival; lower grade and price"],
 ["Indonesia", "$1.62B", "5.19", "FCL; quoted $3,900–5,100/t FOB Belawan (May 2026)", "Similar positioning"],
 ["Uganda (Robusta)", "$1.55B", "4.01", "FCL; 35–50 days", "Fast-growing washed and natural Robusta"],
 ["<b>India</b>", f"<b>${world24.primaryValue/1e9:.2f}B · {world24.netWgt/1e6:.0f} kt</b>", f"<b>{world24.primaryValue/world24.netWgt:.2f}</b>", "FCL 19.2 t; specialty 1–5 t; 3–6 weeks contract→ship", "Premium Robusta: washed, screened, low defects; Italy's espresso favourite"],
])}
<p><b>Demand bottleneck insight:</b> India is itself a large <b>importer</b> of green coffee: ${india_imp.primaryValue/1e6:,.0f}M and {india_imp.netWgt/1e6:,.0f} kt in 2024 at ${india_imp.primaryValue/india_imp.netWgt:.2f}/kg, mostly cheap Vietnamese and Ugandan Robusta. Soluble makers (CCL, Tata, Nestlé) process it for re-export, which reached 110,800 t of instant in 2026 YTD. This pulls domestic Robusta prices up and squeezes pure green exporters. It also explains why <b>domestic raw prices are currently above export parity</b>.</p>

<h1><span class="n">4</span>Phase 2B: where Indian coffee goes, who buys it, and at what price</h1>
{img("01_india_trend.png", "India green coffee (HS 090111) exports, 2020–2025. Value rose 2.9× while volume rose only 10%: price, not tonnage, drove the boom. Source: UN Comtrade (reporter India).")}
{img("02_india_destinations.png", "Left: top buyers of Indian green coffee by value, 2025. Right: price paid per kg. Kuwait, Jordan and the Netherlands pay the most because they buy Arabica plantation grades for Arabic and specialty coffee; Italy and Libya buy volume Robusta. Source: UN Comtrade.")}
<h3>Coffee Board permits: destinations, 1 Jan – 17 Nov 2026 (tonnes, incl. re-exports)</h3>
{table(["Country", "Arabica", "Robusta", "Instant (GBE)", "Total", "What they buy"], [
 ["Italy", "3,756", "56,538", "3,285", "<b>63,579</b>", "Robusta cherry/parchment for espresso blends"],
 ["Germany", "9,156", "23,766", "1,393", "<b>34,318</b>", "Hamburg/Bremen traders and roasters; extract makers"],
 ["Russian Federation", "1,171", "4,286", "27,120", "<b>32,577</b>", "Mostly instant; the fastest-growing buyer"],
 ["UAE", "2,691", "11,799", "7,730", "<b>22,312</b>", "Re-export hub for GCC, Iran and CIS"],
 ["Turkey", "602", "6,557", "12,344", "<b>19,503</b>", "Instant + Robusta"],
 ["Libya", "138", "14,034", "2,040", "<b>16,212</b>", "Robusta for traditional dark roasts"],
 ["Belgium", "4,347", "9,600", "2,047", "<b>15,995</b>", "Antwerp trading and warehousing hub"],
 ["Jordan", "8,155", "2,359", "1,444", "<b>11,959</b>", "Arabica for Arabic/Turkish coffee"],
 ["USA", "1,601", "1,180", "7,835", "<b>10,881</b>", "Instant + specialty lots"],
 ["Netherlands", "3,788", "2,938", "3,719", "<b>10,446</b>", "Specialty importers and decaf processors"],
 ["Malaysia · Poland · Egypt · Australia · Greece · Kuwait · Korea · UK · Saudi · France", "", "", "", "≈ 69,500", ""],
 ["<b>Total (all destinations)</b>", "58,778", "195,436", "159,552", "<b>414,353</b>", "Value $2.00B · ₹4,53,116/t avg"],
], "num")}

<h1><span class="n">5</span>Phase 2C: competition (global origins and Indian exporters)</h1>
{img("03_world_importers.png", "Global demand: the world's largest green-coffee importers, 2024. Source: UN Comtrade, all reporters, partner = World. Spain's quantity was unreported.")}
{img("04_world_exporters.png", "Global supply: top exporters. Viet Nam and Ethiopia had not reported 2024 data to Comtrade at the time of extraction (Viet Nam was #2 in 2023 at $2.98B). India ranked #6 in 2024 at 4.0% share.")}
{img("05_exporters_2026.png", "Indian competitive landscape. Source: Coffee Board exporter-wise export report, permits 1 Jan–17 Nov 2026. The top 20 exporters handled 77% of the 414 kt.")}
<h3>How the incumbents compete</h3>
{table(["Competitor type", "Examples (2026 YTD tonnes)", "Pricing strategy", "Your angle against them"], [
 ["Global trading houses", "Louis Dreyfus 32.7k · NKG 23.7k · ofi 20.1k · Sucden 15.6k · ECOM 13.9k", "Razor-thin differentials, hedged on LIFFE, financed at LIBOR-type rates; win on scale and logistics", "Don't fight them; <b>sell them</b> your off-grades and surplus domestically"],
 ["Soluble manufacturers", "CCL 38.4k · Indus 23.9k · Tata 21.3k · Nestlé 8.1k", "Buy cheap Robusta (incl. imported) and sell instant at $9–11/kg", "Not a competitor for specialty; a buyer for your BBB/black-bits"],
 ["Indian export houses", "Allana 21.5k · Hangal 13.3k · SLN 15.1k · High Range 10.3k · BCK Intermark 8.3k", "Grade specialists, long buyer relationships in Italy and MENA", "Compete on traceability, GI story, micro-lots and EUDR data"],
 ["Small Kerala exporters", "Gracious Coffee, Emil Traders, Biowin Agro, Perfetto Naturals, Biorich Agro (Coffee Board directory)", "Organic/spice-linked niches, small lots", "Potential partners or toll curers; benchmark their offers"],
])}
{img("11_grade_mix.png", "India's 2026 export mix by type. Robusta cherry (mostly Wayanad and Coorg) is the single biggest category. *Instant includes re-exports of imported beans processed in India.")}

<h1><span class="n">6</span>Phase 2D: customer segmentation &amp; buyer list</h1>
<h2>6.1 Segments, ranked by fit for a new Kerala exporter</h2>
{table(["Segment", "Lot size", "Price level", "Payment norm", "Fit"], [
 ["A. Specialty green importers (EU/US/UK/Korea/Australia)", "1–5 t lots, LCL", "$6.5–9/kg FOB for 80+ cup-score fine Robusta", "Net 30 after arrival, or CAD", "★★★★★ <b>Primary target</b>"],
 ["B. Direct-trade roasters via marketplaces (Algrano, Beyco)", "0.3–3 t", "Highest per kg", "Platform-escrowed", "★★★★ Brand building"],
 ["C. Italian/EU traders and roasters (Trieste, Genoa, Hamburg, Antwerp)", "FCL 19.2 t", "LIFFE + $350–550", "CAD / LC at sight", "★★★ Volume, thin margin"],
 ["D. MENA Robusta buyers (Libya, Algeria, Egypt, Jordan)", "FCL", "LIFFE + diff; price-sensitive", "LC essential", "★★★ Volume; credit risk"],
 ["E. GCC and Indian-diaspora retail (roasted private label)", "Pallets", "$10–12/kg roasted", "CAD / advance", "★★★★ From Year 2; Hormuz risk"],
 ["F. Domestic sale to MNC exporters and instant makers", "Truck lots", "Domestic market price", "7–15 days", "★★★ Zero export risk; liquidity outlet"],
])}
<h2>6.2 Buyer list: named, sourced importers</h2>
<p class="small">"Source" says where each name was verified. These are leads, not guarantees. Before shipping, verify any buyer's registration (OpenCorporates, EU VIES, national registry), ask for two supplier references, and insist on LC or CAD terms for the first two shipments. Personal contact details printed in embassy reports are not reproduced here; use the company's official channel or the cited report.</p>
{table(["Company", "Country / city", "Type", "Buys", "Source"], [
 ["Neumann Kaffee Gruppe (incl. InterAmerican Coffee)", "Germany, Hamburg", "World's largest green trader; also exports from India (NKG India)", "All grades", "Coffee Board Germany report; CB exporter data"],
 ["Hamburg Coffee Company (Hacofco)", "Germany, Hamburg", "Green-coffee importer/trader", "Robusta & Arabica", "Coffee Board Germany report (contacts listed)"],
 ["List + Beisler", "Germany, Hamburg", "Green-coffee importer", "Specialty and commercial", "Coffee Board Germany report"],
 ["Rehm &amp; Co.", "Germany, Hamburg/Bremen", "Green-coffee trader", "Commercial", "Coffee Board Germany report"],
 ["Deutsche Extrakt Kaffee (DEK)", "Germany, Hamburg", "Soluble-coffee manufacturer", "Robusta (extraction grades)", "Coffee Board Germany report"],
 ["Quijote Kaffee", "Germany, Hamburg", "Direct-trade specialty roaster", "Specialty green", "Coffee Board Germany report"],
 ["J.J. Darboven · Melitta · Speicherstadt Kaffeerösterei", "Germany", "Roasters", "Arabica + Robusta blends", "Coffee Board Germany report"],
 ["Sandalj Trading Company", "Italy, Trieste", "Green importer (~160k bags/yr, est. 1946)", "Robusta + Arabica for Italian roasters", "Trade press (Comunicaffè, GCR)"],
 ["Royal Coffee", "USA, Oakland", "Specialty importer", "<b>Currently lists Indian Robusta lots</b> (Cherry Robusta, Organic Robusta Cherry A; Feb–Mar 2026 shipments)", "royalcoffee.com India page"],
 ["Algrano · Beyco · Raw Material", "Switzerland · Netherlands · global", "Producer-to-roaster marketplaces", "Specialty lots", "Coffee Board Germany report"],
 ["EPE TAFADIS SPA (Madar Holding)", "Algeria", "State-owned green importer and processor", "Robusta-heavy", "Coffee Board Algeria report, Feb 2026"],
 ["Groupe Agrodiv / DICOPA", "Algeria", "State-owned green importer", "Robusta", "Coffee Board Algeria report"],
 ["Africafé · Algo Food (Aroma Café) · Groupe Labelle (Bonal) · Groupe Ammar · TBH Food · Café Boukhari", "Algeria", "Importer-roasters", "Dark-roast Robusta", "Coffee Board Algeria report"],
 ["Altura Enterprises WLL · Bilna General Trading · 80+ Specialty Coffee Roastery", "Bahrain", "Importers / roaster; marked \"Interested\" in the embassy survey", "Green + roasted", "Coffee Board Bahrain report, 2026"],
 ["Lavazza · Massimo Zanetti · Kimbo (Italy); Tchibo · JDE Peet's (DE/NL)", "EU", "Large roasters; buy via the traders above", "Indian Robusta for espresso blends", "Industry-known; approach via importers"],
])}
<p class="small">Not named, deliberately: Libyan, Jordanian, Kuwaiti and Russian importers. They are large buyers, but no reliable public source verified individual firms. To get vetted names in those markets, use Coffee Board Trade Enquiries, the Indian embassy commercial wings and ImportYeti-style manifest data.</p>

<h1><span class="n">7</span>Regulation, compliance &amp; external risk</h1>
<h2>7.1 Licences: sequence and cost</h2>
{table(["Step", "Authority", "Cost / time"], [
 ["1. Incorporate a Pvt Ltd company (needed for the 25.17% tax regime and for bank credit) or an LLP", "MCA", "₹15–25k · 2–3 weeks"],
 ["2. PAN, GST registration + <b>LUT</b> for zero-rated exports (no IGST outflow)", "CBIC", "Free · 1–2 weeks"],
 ["3. Importer-Exporter Code (IEC)", "DGFT", "₹500 · 1–3 days"],
 ["4. <b>Coffee Board Registration-cum-Membership Certificate (RCMC)</b>, mandatory to export coffee", "Coffee Board", "₹5,000 per 3 years; renew on time or the registration lapses"],
 ["5. FSSAI licence (central, for export)", "FSSAI", "₹7,500/yr"],
 ["6. Per shipment: <b>Export Permit + ICO Certificate of Origin</b> via online e-permit; post-shipment documents (B/L, CoO, invoice) back to the Board", "Coffee Board", "Online, per lot"],
 ["7. Per shipment: phytosanitary certificate, fumigation, shipping bill on ICEGATE", "PQ Kochi / Customs", "₹5–10k per lot"],
 ["8. Optional: ECGC export credit insurance; EU organic / Rainforest Alliance certification", "ECGC / certifiers", "0.3–0.8% of invoice"],
])}
<h2>7.2 Material external risks (as of Nov 2026)</h2>
<div class="box warn"><b>EU Deforestation Regulation (EUDR).</b> Main obligations apply to large and medium operators from <b>30 December 2026</b>, and to micro and small operators from 30 June 2027 (Reg. (EU) 2025/2650). India is rated <b>low risk</b>, but <b>plot-level geolocation of every farm is still required</b>. Coffee Board's tender for EUDR digital-traceability service providers was <b>annulled on 27 Nov 2026</b>, so there is no government platform yet. A small exporter that maps its farms itself (GPS polygons, legality records) has a real selling edge with EU buyers. Budgeted in CapEx and per-kg traceability cost.</div>
<div class="box warn"><b>Strait of Hormuz crisis (2026).</b> Shipping through Hormuz was ~65% below pre-war levels in mid-November (UKMTO), and the strait is described as restricted or effectively closed. UAE (Jebel Ali), Kuwait, Bahrain and Dammam routes face delays and freight spikes; West-India→Jebel Ali spot rates hit $6,216/FEU in April 2026. <b>Implication:</b> keep GCC roasted-product plans in Year 2+, ship to Jordan via Aqaba and to Saudi via Jeddah (Red Sea), and price GCC deals FOB so the buyer carries freight risk.</div>
<div class="box warn"><b>Price volatility.</b> Robusta moved from $4,044 (Jul) to $2,881/t (Nov) in 2026, a 29% drop. On a 19.2 t FCL that swings value by ≈₹21 lakh. Unhedged open positions are the #1 way small exporters go bankrupt. See the mechanisms in Section 10.</div>
<div class="box"><b>Tariffs and incentives.</b> EU import duty on green coffee is 0%. The US exempted coffee from reciprocal tariffs in Nov 2025 (India's $82.5M of tea and coffee freed from the 50% tariff), though trade press notes residual legal ambiguity. <b>RoDTEP</b> lists 1.3% for HS 0901, but the scheme's extension beyond 31 Dec 2026 is unconfirmed, so it is <b>excluded from the base case</b> as upside only. Coffee Board export-promotion and ICDP schemes are also upside.</div>

<h1><span class="n">8</span>Phase 3: financial architecture &amp; unit economics</h1>
<h2>8.1 Business model modelled</h2>
<p><b>Asset-light merchant exporter</b> based in Wayanad. There is no own curing plant: hulling, grading and sorting are done on job-work at a licensed curing works. Phase 1 starts in January 2027 with the harvest. Three revenue lines:</p>
<ul>
<li><b>Specialty:</b> {A['vol_spec'][0]} → {A['vol_spec'][1]} → {A['vol_spec'][2]} t per year.</li>
<li><b>Commercial back-to-back FCLs:</b> {A['vol_comm_fcl'][0]} → {A['vol_comm_fcl'][1]} → {A['vol_comm_fcl'][2]} containers.</li>
<li><b>Roasted private label from Year 2:</b> {A['vol_roast'][1]} → {A['vol_roast'][2]} t.</li>
</ul>
<p>Prices are fixed at 20-Nov-2026 levels, with no price-recovery assumed.</p>
<h2>8.2 Unit economics per kg (₹, at today's spot prices)</h2>
{table(["Product", "Raw ₹/kg", "Clean-bean cost", "Full cost to FOB", "FOB price", "Margin/kg", "Gross %"], ue_rows, "num")}
{img("07_unit_margins.png", "At today's prices, buying cherry or parchment in the open market and shipping commercial Robusta loses money: domestic prices sit about $190/t above export parity after the LIFFE crash. Specialty and roasted lines carry the business. Commercial FCLs are therefore modelled as back-to-back trades executed only when the spread is positive (base +2%, worst −2%, best +5%).")}
<p class="small">Specialty cost build: market parchment ₹335/kg + 15% quality premium to farmers = ₹385/kg → ÷0.80 out-turn = ₹482. Add hand-sorting ₹18, hermetic packaging ₹14, EUDR mapping and cupping ₹6, logistics and documents ₹8, and a 3% reject allowance of ₹15, for a total of ₹543/kg ($5.84). Sale price ${A['spec_price_usd_kg']:.2f}/kg FOB (base), $8.00 (best), $6.30 (worst). <b>This price is the critical assumption: validate it with 3+ importer offers before committing capital.</b></p>

<h2>8.3 Fixed capital (CapEx)</h2>
{table(["Item", "Amount"], capex_rows, "num")}
<h2>8.4 Operating expenses (base case)</h2>
{table(["Fixed cost line", *ycols], opex_rows, "num")}
<p class="small">Variable costs: bank and FX charges 0.6% of revenue; agent/broker commission 1% on commercial FCLs. Working capital: specialty purchased Jan–Apr and shipped Apr–Dec, cash 30 days after shipment; commercial cash 30 days after B/L; roasted 60 days. From Month 13 a <b>packing-credit / PCFC facility</b> finances 70% of inventory and receivables at 9.5% p.a. Year 1 is equity-only, because banks rarely lend before a track record exists.</p>

<h2>8.5 Minimum viable capital</h2>
{table(["Component (Year 1, base)", "Basis", "Amount"], wc_rows, "num")}
<div class="two">
<div class="box good"><b>Absolute floor, "micro-pilot": {L(MICRO['mvc'])}</b><br/>5 t of specialty micro-lots and no commercial container in Year 1. Tests price and buyer appetite with the least cash at risk. Recommended first step.</div>
<div class="box"><b>Full Phase-1 pilot: {L(B['mvc'])}</b><br/>10 t specialty + 1 back-to-back FCL + CapEx + 12-month overhead runway + 15% contingency. The Year-3 scale-up needs a further ≈{L(-B['monthly'].cum_cash.min() - B['peak_y1'])} of equity or a larger bank line (peak cumulative need {L(-B['monthly'].cum_cash.min())} in month {int(B['monthly'].cum_cash.idxmin())+1}).</div>
</div>

<h1><span class="n">9</span>Profitability, break-even &amp; sensitivity</h1>
<h2>9.1 Base-case profit and loss</h2>
{table(["₹", *ycols], pl_rows(B), "num")}
<h2>9.2 Margin stack by scenario</h2>
{table(["Scenario", "Year", "Gross margin", "EBITDA margin", "Net margin before tax", "Net margin after tax"], margin_rows(), "num")}
<p class="small">Tax: Indian domestic company under Section 115BAA at 22% + 10% surcharge + 4% cess = <b>25.17%</b>, with business losses carried forward. Exports are GST zero-rated under LUT. Scenario drivers: Worst = specialty $6.30/kg, roasted $9.50, commercial −2%, volumes ×0.7, INR 3% stronger. Best = $8.00, $11.50, +5%, ×1.25, INR 3% weaker.</p>
<h2>9.3 Break-even</h2>
{table(["Scenario", "Phase-1 capital", "Peak cash need (36 m)", "EBITDA break-even", "Cash payback", "Break-even volume (Y2 mix)", "3-yr EBITDA", "3-yr PAT"], scn_rows, "num")}
<p>Break-even volume = Year-2 fixed costs ÷ contribution per kg. In the base case the business needs about <b>{B['be_kg_y2']/1000:,.0f} t a year</b> at a ₹{B['contrib_per_kg']:,.0f}/kg blended contribution. That is roughly 40 t of specialty plus 4 FCLs. In the worst case contribution collapses to ₹{R['Worst']['contrib_per_kg']:,.0f}/kg and break-even becomes unreachable.</p>
{img("08_cash_curve.png", "Cumulative cash including CapEx, working capital, packing-credit drawdowns, interest and tax. The dip in months 25–28 is the Year-3 harvest purchase (90 t of specialty bought Jan–Apr).")}
{img("09_scenarios.png", "Revenue and EBITDA by year and scenario.")}
{img("10_tornado.png", "Specialty selling price dominates every other variable: ±12% on price swings 3-year EBITDA by ±₹112 lakh. Overheads matter far less. Spend management effort on price and quality, not on cost-cutting.")}

<h1><span class="n">10</span>How to lock in profit: 12 mechanisms</h1>
<ol>
<li><b>Sell FOB Kochi, never CIF</b> while freight is volatile (Hormuz, Red Sea). The buyer carries freight and insurance risk.</li>
<li><b>Back-to-back only.</b> Never buy a commercial lot without a signed sale contract. Buy only when domestic price ≤ export differential minus ₹15/kg of costs.</li>
<li><b>Use "price-to-be-fixed" (PTBF) contracts.</b> Agree the differential, such as LIFFE + $400, and fix the futures price when you buy the raw coffee. You lock your margin and the buyer takes market direction.</li>
<li><b>Hedge any open position on ICE through an AD bank or broker</b>, which resident exporters may do under RBI rules. Never carry unhedged inventory above one month's sales.</li>
<li><b>Get paid safely:</b> confirmed LC at sight or CAD for new buyers, 30% advance for roasted goods, and <b>ECGC</b> cover for open account.</li>
<li><b>Book FX forwards</b> for each confirmed sale. A ₹2 move on ₹93/$ is 2% of revenue, the entire commercial margin.</li>
<li><b>Grade arbitrage:</b> export the AA/AB/PB grades and sell BBB, black-bits and triage domestically to instant makers (CCL, Tata), which keeps realisation on every kilo.</li>
<li><b>Quality premium:</b> run selective ripe-cherry picking, raised-bed drying and a cupping score on every lot. An 80+ cup score is what moves a Robusta from $3.3 to $6–9/kg.</li>
<li><b>Monetise GI and traceability:</b> GI "Wayanaad Robusta", farm GPS polygons and EUDR-ready due-diligence data become a price premium and a buyer-retention moat after 30 Dec 2026.</li>
<li><b>Pre-sell the harvest:</b> send offer samples Oct–Dec, sign forward contracts before buying in Jan–Mar, and pre-finance through packing credit against the contract.</li>
<li><b>Measure out-turn on every lot</b> and pay farmers on out-turn or quality, not weight alone. A 2-point out-turn error erases the commercial margin.</li>
<li><b>Capture upside schemes:</b> RoDTEP (1.3% if extended), Coffee Board export-promotion and quality-improvement grants, and MSME interest-equalisation where notified. Treat these as bonus, not as the business case.</li>
</ol>

<h1><span class="n">11</span>Phase 4: investment verdict</h1>
<p class="verdict">Conditional GO, as a specialty-led, asset-light origin exporter. Do not enter as a commodity bulk trader.</p>
<div class="two"><div>
<h3>Why it can work</h3>
<ul>
<li>A structural demand shift: India's coffee exports doubled in value over 2020–25. GI coffees' unit values rose about 30% in FY2025-26, and buyers are diversifying away from Brazil and Vietnam (Coffee Board Germany report).</li>
<li>Wayanad has 60,000 fragmented smallholders and almost no farm-to-importer traceable channel, so an aggregator adds real value.</li>
<li>EUDR turns traceability into a barrier to entry, and the first movers who map farms win.</li>
<li>It is asset-light: about ₹15 L CapEx and outsourced curing, so cash goes into inventory, not plant.</li>
</ul>
</div><div>
<h3>Fatal risks</h3>
<ul>
<li><b>Price validation:</b> if specialty sells at ≤ $6.3/kg, the business never breaks even (worst case).</li>
<li><b>Unhedged price exposure:</b> a 29% Robusta drop inside 2026 alone.</li>
<li><b>Counterparty and fraud risk</b> with unknown MENA and online "buyers". Use LC/CAD only.</li>
<li><b>Quality failure</b> (moisture, mould, ochratoxin) leads to rejected containers. QC is non-negotiable.</li>
<li>Working capital concentrated Jan–May; Hormuz disruptions to GCC; uncertain EUDR rules.</li>
</ul>
</div></div>
<div class="box"><b>Hidden moats if executed well:</b>
<ol>
<li>Exclusive sourcing contracts with the best Wayanad FPOs and estates.</li>
<li>A farm-polygon EUDR dataset that competitors lack.</li>
<li>Cupping-score track record and lot-level reviews on importer platforms.</li>
<li>A Malabar-coast origin story (Monsooned Malabar, Wayanad GI) that commodity origins cannot copy.</li>
</ol></div>
<p><b>Investability right now:</b> Robusta is at a 2.75-year low and domestic prices are above export parity. This is a <b>poor moment to open commodity positions</b>, but a <b>good moment to build sourcing relationships</b> and sell specialty forward for the Jan–Mar 2027 harvest. Invest in stages: the ₹{MICRO['mvc']/1e5:.0f} L micro-pilot first, then the full pilot only after 3 signed buyers at ≥ $6.80/kg.</p>

<h1><span class="n">12</span>Phase 4: step-by-step scale roadmap</h1>
<h3>Months 1–3 (Dec 2026 – Feb 2027): foundation and price proof</h3>
<ul>
<li>Incorporate the Pvt Ltd; obtain GST + LUT, IEC, Coffee Board RCMC and FSSAI. Open an EEFC account and request a packing-credit limit.</li>
<li>Sign MoUs with 2–3 Wayanad FPOs and 10–20 quality-minded growers. Map farm polygons with GPS and fix out-turn-based pricing.</li>
<li>Set up the cupping lab and agree a job-work deal with a curing works (Kalpetta/Mananthavady). Do an R-Grader course.</li>
<li>Build 20 kg of pre-shipment samples. Send 300 g samples to 40 importers: Royal Coffee, Hacofco, List + Beisler, Quijote, Sandalj, Algrano and others.</li>
<li><b>Target:</b> 3 signed forward contracts at ≥ $6.80/kg FOB.</li>
</ul>
<h3>Months 4–12 (Mar – Dec 2027): first shipments</h3>
<ul>
<li>Ship 5–10 t of specialty in 1–3 t lots. Execute 1 back-to-back commercial FCL to an Italian or German trader under CAD, to learn the commercial process.</li>
<li>Exhibit with the Coffee Board pavilion at World of Coffee and SCA. List lots on Algrano.</li>
<li>Collect cup scores and buyer feedback; publish lot reports.</li>
<li>Prepare EUDR due-diligence packs for EU buyers.</li>
<li><b>Target:</b> ≈ {L(base_y.loc[1,'revenue'])} revenue and 5+ repeat-intent buyers.</li>
</ul>
<h3>Year 2 (2028): repeat and finance</h3>
<ul>
<li>Scale to 40 t specialty and 6 FCLs; activate PCFC at 70% advance.</li>
<li>Hire a sales manager and a QC lead. Launch roasted private label (10 t) for diaspora retailers and specialty cafés, via Aqaba/Jeddah or the EU.</li>
<li><b>Target:</b> ≈ {CR(base_y.loc[2,'revenue'])} revenue and EBITDA-positive from month {B['be_month']}.</li>
</ul>
<h3>Year 3 (2029): scale and moat</h3>
<ul>
<li>90 t specialty, 12 FCLs and 30 t roasted.</li>
<li>Consider owning a small pulping and drying station (≈₹40–60 L) for washed and honey Robusta, and add Monsooned Malabar lots.</li>
<li>Pursue certifications (Rainforest Alliance or organic) where buyers pay.</li>
<li><b>Target:</b> ≈ {CR(base_y.loc[3,'revenue'])} revenue, {P(base_y.loc[3,'ebitda_pct'])} EBITDA margin and {L(base_y.loc[3,'pat'])} PAT.</li>
</ul>

<h1><span class="n">13</span>Phase 4: product diversification strategy</h1>
{table(["Product (launch when)", "Operational synergy", "Indicative margin impact", "Notes"], [
 ["<b>Roasted private label</b> (Year 2)", "Same beans, toll roaster in Kochi or Bengaluru, same buyers", "≈38% gross vs 19% specialty green", "HS 0901.21; ~18% roast weight loss; shelf-life and labelling compliance in each market"],
 ["<b>Monsooned Malabar AA</b> (Year 2–3)", "Malabar-coast origin; buy from monsooning curers", "Premium over Cherry AA; strong Nordic/US demand", "GI product; 3,583 t of Monsooned Arabica AA exported in 2026 YTD"],
 ["<b>Cascara</b> (dried coffee-cherry husk) (Year 2)", "A by-product of your own wet processing, otherwise waste", "Near-100% incremental margin on the by-product", "Food-safety testing; EU novel-food status must be checked per use"],
 ["<b>Wayanad spices:</b> black pepper, cardamom, turmeric (Year 2)", "Same farmers, same godown, same GCC/EU buyers and container", "Fills containers; 10–20% gross", "Needs Spices Board registration"],
 ["<b>Green-coffee extract</b> for nutraceuticals (Year 3, via contract manufacturer)", "Uses low grades and black-bits", "Turns sub-₹300 beans into a high-value ingredient", "Vidya Herbs exports 15.7 kt (2026 YTD) in this space"],
 ["<b>Coffee tourism and estate stays</b> (Year 3)", "Wayanad tourism; buyer visits double as experiences", "High margin, small scale", "Strengthens the brand and buyer loyalty"],
 ["<b>Instant / freeze-dried own label</b> (Year 3+)", "Toll-processed by CCL or Indus-type plants", "Medium margin; highest scale", "Only after strong distribution exists"],
])}

<h1><span class="n">14</span>Appendix: sources, data and methodology</h1>
<h3>Primary data pulled in this workspace (coffee-export-study/data/)</h3>
<ul class="small">
<li>UN Comtrade public API (comtradeapi.un.org/public/v1/preview): India HS 090111 exports by partner 2020–2025; India coffee product lines 2023–25; world importers and exporters 2023–24; mirror imports from India 2024. CSVs in data/.</li>
<li>Coffee Board of India, Daily Coffee Market Report, 23 Nov 2026 (futures, differentials, Karnataka raw prices, ICTA auction, exports to 20 Nov).</li>
<li>Coffee Board of India, Daily Report on Export of Coffee, 17 Nov 2026 (country-wise, exporter-wise and grade-wise permits).</li>
<li>Coffee Board market-study reports: Germany (2026), Algeria (Feb 2026), Bahrain (2026), Canada, China; Database on Indian Coffee Exporters; Exporter registration terms.</li>
</ul>
<h3>Web sources (accessed Nov 2026)</h3>
<ul class="small src">
<li>India 2025 exports $2.06B; H1-2026 +25%: dtnext.in · deccanherald.com · indiashippingnews.com</li>
<li>Kerala 85,150 t / Robusta 83,000 t; India 4.03 lakh t: agrospectrumindia.com · informistmedia.com · stonex.com</li>
<li>Wayanad: 60,000 farmers and GI recognition: onmanorama.com (30 Sep 2026) · india.gov.in ODOP · pib.gov.in (PRID 2196210)</li>
<li>ICE futures Nov 2026: perfectdailygrind.com · woodpeckerscoffee.com · kensingtoncoffeeco.com</li>
<li>EUDR delay: trade.ec.europa.eu "Delay until December 2026"; Reg. (EU) 2025/2650; India low-risk: Implementing Reg. (EU) 2025/1093 via tracextech.com · eudr.live</li>
<li>Hormuz: iranintl.com (UKMTO, 21 Nov 2026) · aljazeera.com (24 Nov 2026) · hormuz.now · spglobal.com (WCI India–Middle East rates)</li>
<li>RoDTEP: dgft.gov.in · ey.com alert (Feb 2026) · taxscan.in · newkerala.com (extension to Dec 2026)</li>
<li>US tariff exemption for coffee: outlookbusiness.com · scmp.com · algrano.com</li>
<li>Registration and fees: coffeeboard.gov.in/Exporter.aspx and "Export registration.pdf"</li>
<li>Royal Coffee India lots: royalcoffee.com/region/asia-pacific-islands/india/ · Sandalj: gcrmag.com · comunicaffe.com</li>
<li>Indonesia Robusta FOB: specialtycoffee.id (May 2026)</li>
</ul>
<h3>Methodology and limitations</h3>
<p class="small">
<ul class="small">
<li>Comtrade "primaryValue" is the reporter's declared value (FOB for exports, CIF for imports). Values for 2025 are as first reported and may be revised.</li>
<li>Coffee Board permit data is provisional.</li>
<li>Out-turn ratios, processing, packing and logistics costs, and the specialty selling price are trade-norm estimates. They are flagged as assumptions and must be validated with quotes.</li>
<li>The financial model is monthly, 36 months, three scenarios, plus a one-at-a-time tornado sensitivity. It is fully reproducible with <i>python3 scripts/model.py</i>.</li>
<li>Not legal, tax or investment advice. Consult a chartered accountant and the Coffee Board before filing.</li>
</ul></p>
</body></html>"""

with open(os.path.join(ROOT, "report", "report.html"), "w") as f:
    f.write(html)
weasyprint.HTML(string=html, base_url=ROOT).write_pdf(OUT_PDF)
print("PDF:", OUT_PDF)
