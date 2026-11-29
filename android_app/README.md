# Sightline Terminal (Android)

Kotlin · Jetpack Compose · Material 3 · Retrofit + OkHttp · Room (offline-first) · Lottie Compose ·
TradingView Lightweight Charts (bundled, offline) · Vico · Compose Animation (`AnimatedContent`,
`animateFloatAsState`, `SharedTransitionLayout`, Canvas gauges).

## Build

```bash
cd android_app
./gradlew assembleDebug                                   # backend = http://10.0.2.2:8000/ (emulator → host)
./gradlew assembleDebug -PapiBaseUrl=https://your-api/    # bake another backend URL
```

The backend URL can also be changed at runtime from the Advisor screen (tune icon).
Requires JDK 17+ and Android SDK 35.

## Screens

| Screen | What it shows |
|---|---|
| **Advisor** | Hero conviction arc gauge (Canvas, spring physics, dampingRatio 0.7), STRONG BUY…REDUCE badge, odometer ticker, entry zone & stop pills, 4 animated pillar bars, top-3 verifiable drivers with source links, headlines used in the score, ranked watchlist with shared-element hero transition into the terminal |
| **Terminal** | Global (futures / FX / stocks / boards) or India cascading State › District › Market › Commodity selector; Lightweight-Charts candlesticks + volume, EMA 20/50/200 & Bollinger toggles, shaded ML forecast cone (80 % / 95 %), tappable event ▲▼ and weather ☂ pins → bottom sheet; 7/14/30-day quantile forecasts with walk-forward MAPE vs naive, directional accuracy, band coverage and feature weights |
| **Trade** | HS-code flow cards (top importers, exporters, India's destinations with $/kg), animated international-vs-domestic ₹/kg spread bars, searchable verified directory (importers / exporters / competitors) with copy and CSV export |
| **Radar** | ENSO (ONI) & IOD (DMI) phase cards, per-district root-zone wetness and 30-day rain gauges, 16-day rainfall forecast columns (Vico), USGS seismic / volcanic-arc monitor, split Kerala·India / International event feed with impact badges and 2-bullet briefs |

## Design system (`ui/theme`, `ui/components`)

Obsidian `#090D16`, glass cards `#121826` with 1 dp gradient hairline, alabaster `#F8FAFC` text, emerald `#10B981`
(bull), crimson `#EF4444` (bear), amber `#F59E0B` (macro / geological). All figures use `fontFeatureSettings = "tnum"`.
Motion: shimmer skeletons, per-glyph odometer tickers, spring arc gauges, staggered list entrance, spring bars, Lottie radar.
`MainActivity` requests the display's highest refresh-rate mode so animations run at 90/120 Hz where the panel supports it.

## Data integrity in the client

Every list/detail is served cache-first from Room, then refreshed. Network failures never blank the UI: the last good
payload stays with an "Offline cache · fetched 3h ago" banner, and backend `stale` flags render an amber banner. Empty
datasets show an explicit empty state — the app never fabricates numbers.
