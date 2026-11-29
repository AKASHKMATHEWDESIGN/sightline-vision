package com.sightline.terminal.ui.terminal

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.animateContentSize
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExposedDropdownMenuBox
import androidx.compose.material3.ExposedDropdownMenuDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.MenuAnchorType
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.viewmodel.compose.viewModel
import com.sightline.terminal.data.remote.Forecast
import com.sightline.terminal.ui.components.AnimatedTicker
import com.sightline.terminal.ui.components.FreshnessBanner
import com.sightline.terminal.ui.components.Gap
import com.sightline.terminal.ui.components.GlassCard
import com.sightline.terminal.ui.components.ImpactBadge
import com.sightline.terminal.ui.components.KeyValue
import com.sightline.terminal.ui.components.SectionHeader
import com.sightline.terminal.ui.components.SignalBadge
import com.sightline.terminal.ui.components.SkeletonBlock
import com.sightline.terminal.ui.components.SourceChip
import com.sightline.terminal.ui.components.SpringBar
import com.sightline.terminal.ui.components.staggeredEntrance
import com.sightline.terminal.ui.nav.HeroScopes
import com.sightline.terminal.ui.nav.LocalContainer
import com.sightline.terminal.ui.theme.Palette
import com.sightline.terminal.ui.theme.Type
import com.sightline.terminal.util.ago
import com.sightline.terminal.util.fmtPct
import com.sightline.terminal.util.fmtPrice
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

private val RANGES = listOf("3M" to 92, "6M" to 183, "1Y" to 400, "3Y" to 1100, "6Y" to 2200)
private val OVERLAYS = listOf("ema" to "EMA 20/50/200", "bb" to "Bollinger", "cone" to "ML cone", "volume" to "Volume")

@Composable
fun TerminalScreen(hero: HeroScopes, initialSeries: String) {
    val container = LocalContainer.current
    val vm: TerminalViewModel = viewModel(key = "terminal") { TerminalViewModel(container.repository, initialSeries) }
    androidx.compose.runtime.LaunchedEffect(initialSeries) { if (vm.series.value != initialSeries) vm.open(initialSeries) }
    val series by vm.series.collectAsState()
    val chart by vm.chart.collectAsState()
    val fc by vm.forecast.collectAsState()
    val dossier by vm.dossier.collectAsState()
    val hier by vm.hierarchy.collectAsState()
    val days by vm.days.collectAsState()
    val pick by vm.mandi.collectAsState()
    var mode by remember { mutableStateOf(if (series.startsWith("MANDI|")) 1 else 0) }
    val overlays = remember { mutableStateMapOf("ema" to true, "bb" to false, "cone" to true, "volume" to true) }
    var pinJson by remember { mutableStateOf<String?>(null) }

    Column(Modifier.fillMaxSize().statusBarsPadding().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 12.dp)) {
        Text("PRO MARKET TERMINAL", style = Type.Label)
        Gap(8)
        SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
            listOf("Global · Futures · Stocks", "India · State › District › Market").forEachIndexed { i, l ->
                SegmentedButton(mode == i, { mode = i }, SegmentedButtonDefaults.itemShape(i, 2),
                    colors = SegmentedButtonDefaults.colors(activeContainerColor = Palette.Emerald.copy(alpha = 0.15f),
                        activeContentColor = Palette.Emerald, inactiveContainerColor = Palette.Glass, inactiveContentColor = Palette.Slate)) {
                    Text(l, fontSize = 11.sp, maxLines = 1)
                }
            }
        }
        Gap(10)
        AnimatedContent(mode, label = "selector") { m ->
            val h = hier.data
            if (m == 0) {
                Column {
                    h?.global?.forEach { (group, ids) ->
                        Text(group.uppercase(), style = Type.Label, modifier = Modifier.padding(top = 6.dp, bottom = 4.dp))
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            ids.forEach { id ->
                                FilterChip(series == id, { vm.open(id) }, label = { Text(h.names[id]?.substringBefore("(")?.trim() ?: id, fontSize = 11.sp, maxLines = 1) },
                                    colors = FilterChipDefaults.filterChipColors(selectedContainerColor = Palette.Emerald.copy(alpha = 0.16f),
                                        selectedLabelColor = Palette.Emerald, containerColor = Palette.Glass, labelColor = Palette.Slate))
                            }
                        }
                    }
                }
            } else {
                MandiSelector(h?.india.orEmpty(), pick) { vm.pickMandi(it) }
            }
        }
        Gap(12)
        FreshnessBanner(chart.fromCache, chart.meta?.stale == true, ago(chart.fetchedAt), chart.error)

        // -------------------------------------------------------------- header (shared element target)
        val payload = chart.data as? JsonObject
        val candles = payload?.get("candles")?.jsonArray
        val last = candles?.lastOrNull()?.jsonObject
        val prev = candles?.getOrNull(candles.size - 2)?.jsonObject
        val lastC = last?.get("c")?.jsonPrimitive?.content?.toDoubleOrNull()
        val prevC = prev?.get("c")?.jsonPrimitive?.content?.toDoubleOrNull()
        val unit = (payload?.get("meta") as? JsonObject)?.get("unit")?.jsonPrimitive?.content
        GlassCard {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    with(hero.shared) {
                        Text(vm.nameOf(chart.data) ?: series, style = Type.FigureSm, maxLines = 2, overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.sharedElement(rememberSharedContentState("title-$series"), hero.anim))
                    }
                    Row(verticalAlignment = Alignment.Bottom) {
                        AnimatedTicker(fmtPrice(lastC, unit), style = Type.Display.copy(fontSize = 28.sp), rising = (lastC ?: 0.0) >= (prevC ?: 0.0))
                        Spacer(Modifier.width(8.dp))
                        if (lastC != null && prevC != null && prevC != 0.0) {
                            val ch = 100 * (lastC / prevC - 1)
                            Text(fmtPct(ch), style = Type.FigureSm.copy(color = if (ch >= 0) Palette.Emerald else Palette.Crimson),
                                modifier = Modifier.padding(bottom = 5.dp))
                        }
                    }
                    Text("${unit ?: ""} · ${last?.get("t")?.jsonPrimitive?.content ?: ""}", style = Type.Mono)
                }
                Column(horizontalAlignment = Alignment.End) {
                    SignalBadge(dossier.data?.action)
                    dossier.data?.conviction?.let { Text("%.0f%% conviction".format(it), style = Type.Mono) }
                }
            }
            chart.meta?.sources?.firstOrNull()?.let { SourceChip(it.removePrefix("https://").take(48), it) }
        }
        Gap(10)

        // -------------------------------------------------------------- chart
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            RANGES.forEach { (l, d) ->
                FilterChip(days == d, { vm.setDays(d) }, label = { Text(l, fontSize = 11.sp) },
                    colors = FilterChipDefaults.filterChipColors(selectedContainerColor = Palette.GlassHi, selectedLabelColor = Palette.Alabaster,
                        containerColor = Palette.Obsidian, labelColor = Palette.SlateDim))
            }
        }
        Box(Modifier.fillMaxWidth().height(380.dp).clip(RoundedCornerShape(18.dp)).background(Palette.Obsidian)) {
            if (chart.data == null && chart.loading) SkeletonBlock(380.dp)
            else ChartWebView(chart.data?.toString(), overlays.toMap(), onPin = { pinJson = it }, modifier = Modifier.fillMaxSize())
        }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            OVERLAYS.forEach { (k, l) ->
                FilterChip(overlays[k] == true, { overlays[k] = !(overlays[k] ?: false) }, label = { Text(l, fontSize = 11.sp) },
                    colors = FilterChipDefaults.filterChipColors(selectedContainerColor = Palette.Emerald.copy(alpha = 0.14f),
                        selectedLabelColor = Palette.Emerald, containerColor = Palette.Glass, labelColor = Palette.Slate))
            }
        }
        Text("Tap a ▲▼ event pin or ☂ weather pin on the chart for details.", style = Type.Mono.copy(fontSize = 10.sp))
        Gap(6)

        // -------------------------------------------------------------- forecast & backtest
        ForecastPanel(fc.data, fc.loading)
        Gap(24)
    }

    pinJson?.let { js ->
        ModalBottomSheet(onDismissRequest = { pinJson = null }, containerColor = Palette.Glass) {
            val pins = runCatching { Json.parseToJsonElement(js).jsonArray }.getOrNull().orEmpty()
            Column(Modifier.padding(horizontal = 20.dp).padding(bottom = 28.dp)) {
                pins.forEach { p ->
                    val o = p.jsonObject
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        if (o["type"]?.jsonPrimitive?.content == "event") ImpactBadge(o["impact"]?.jsonPrimitive?.int ?: 0)
                        else Text("☂", color = Palette.Amber)
                        Spacer(Modifier.width(8.dp))
                        Text(o["date"]?.jsonPrimitive?.content ?: "", style = Type.Mono)
                    }
                    Text(o["title"]?.jsonPrimitive?.content ?: "", style = Type.FigureSm, modifier = Modifier.padding(vertical = 4.dp))
                    Text(o["detail"]?.jsonPrimitive?.content ?: "", style = Type.Mono)
                    o["url"]?.jsonPrimitive?.content?.let { SourceChip(it.removePrefix("https://").take(50), it) }
                    Gap(12)
                }
            }
        }
    }
}

@Composable
private fun MandiSelector(tree: Map<String, Map<String, Map<String, List<String>>>>, pick: MandiPick, onPick: (MandiPick) -> Unit) {
    if (tree.isEmpty()) {
        GlassCard {
            Text("No verified Agmarknet data on the server yet.", style = Type.FigureSm)
            Text("data.gov.in must be reachable from the backend and DATA_GOV_IN_API_KEY set for full coverage. " +
                "The terminal never shows placeholder mandi prices.", style = Type.Mono)
        }
        return
    }
    Column(Modifier.animateContentSize(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Dropdown("State", tree.keys.sorted(), pick.state) { onPick(MandiPick(state = it)) }
        val districts = pick.state?.let { tree[it]?.keys?.sorted() }.orEmpty()
        if (districts.isNotEmpty()) Dropdown("District", districts, pick.district) { onPick(pick.copy(district = it, market = null, commodity = null)) }
        val markets = pick.state?.let { s -> pick.district?.let { tree[s]?.get(it)?.keys?.sorted() } }.orEmpty()
        if (markets.isNotEmpty()) Dropdown("Market", listOf("All markets (median)") + markets, pick.market ?: "All markets (median)") {
            onPick(pick.copy(market = if (it.startsWith("All markets")) null else it, commodity = null))
        }
        val comms = pick.state?.let { s -> pick.district?.let { d ->
            val m = tree[s]?.get(d).orEmpty()
            (if (pick.market == null) m.values.flatten() else m[pick.market].orEmpty()).distinct().sorted()
        } }.orEmpty()
        if (comms.isNotEmpty()) Dropdown("Commodity", comms, pick.commodity) { onPick(pick.copy(commodity = it)) }
    }
}

@Composable
private fun Dropdown(label: String, options: List<String>, value: String?, onSelect: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    ExposedDropdownMenuBox(open, { open = it }) {
        OutlinedTextField(
            value ?: "", {}, readOnly = true, label = { Text(label) }, singleLine = true,
            trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(open) },
            colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = Palette.Emerald, unfocusedBorderColor = Palette.Hairline,
                focusedTextColor = Palette.Alabaster, unfocusedTextColor = Palette.Alabaster),
            modifier = Modifier.fillMaxWidth().menuAnchor(MenuAnchorType.PrimaryNotEditable),
        )
        ExposedDropdownMenu(open, { open = false }, containerColor = Palette.GlassHi) {
            options.forEach { o -> DropdownMenuItem({ Text(o) }, { onSelect(o); open = false }) }
        }
    }
}

@Composable
private fun ForecastPanel(f: Forecast?, loading: Boolean) {
    SectionHeader("ML forecast · LightGBM quantiles · walk-forward · CQR-calibrated")
    when {
        f == null && loading -> GlassCard { SkeletonBlock(18.dp, widthFraction = 0.5f); Gap(); SkeletonBlock(60.dp) }
        f == null -> return
        f.status != "ok" -> GlassCard {
            Text("No forecast: ${f.status.replace('_', ' ')}", style = Type.FigureSm)
            Text("The model refuses to forecast series with < 400 days of verified history.", style = Type.Mono)
        }
        else -> Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            f.horizons.toSortedMap(compareBy { it.toInt() }).entries.forEachIndexed { i, (h, hz) ->
                GlassCard(Modifier.staggeredEntrance(i)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("${h}-day", style = Type.Label, modifier = Modifier.width(56.dp))
                        Column(Modifier.weight(1f)) {
                            Row(verticalAlignment = Alignment.Bottom) {
                                AnimatedTicker(fmtPrice(hz.median, f.unit), style = Type.Figure.copy(fontSize = 20.sp))
                                Spacer(Modifier.width(6.dp))
                                Text(fmtPct(hz.medianReturnPct), style = Type.FigureSm.copy(fontSize = 12.sp,
                                    color = if (hz.medianReturnPct >= 0) Palette.Emerald else Palette.Crimson), modifier = Modifier.padding(bottom = 3.dp))
                            }
                            Text("80% ${fmtPrice(hz.band80[0], f.unit)} – ${fmtPrice(hz.band80[1], f.unit)}   95% ${fmtPrice(hz.band95[0], f.unit)} – ${fmtPrice(hz.band95[1], f.unit)}",
                                style = Type.Mono.copy(fontSize = 11.sp))
                            Text("target ${hz.targetDate}", style = Type.Mono.copy(fontSize = 10.sp))
                        }
                    }
                    val bt = hz.backtest
                    if (bt.status == "ok") {
                        Gap(8)
                        if (hz.modelWeight == 0.0) {
                            Text("No demonstrated edge over a random walk on held-out data → median = last price; bands are calibrated.",
                                style = Type.Mono.copy(fontSize = 11.sp, color = Palette.Amber))
                            Gap(4)
                        }
                        KeyValue("Held-out MAPE vs naive", "${bt.mape}%  vs  ${bt.naiveMape}%",
                            if ((bt.skill ?: 0.0) > 0) Palette.Emerald else Palette.Amber)
                        KeyValue("Skill vs random walk", fmtPct(bt.skill), if ((bt.skill ?: 0.0) > 0) Palette.Emerald else Palette.Amber)
                        KeyValue("Directional accuracy", bt.directional?.let { "$it%" } ?: "n/a (flat median)",
                            if ((bt.directional ?: 0.0) > 52) Palette.Emerald else Palette.Slate)
                        KeyValue("Calibrated coverage 80% / 95%", "${bt.cov80}% / ${bt.cov95}%")
                        KeyValue("Model weight · held-out pts", "${(hz.modelWeight * 100).toInt()}% · ${bt.evalPoints ?: "—"}")
                        bt.evalStart?.let { Text("evaluated ${it} → ${bt.evalEnd}, never used for fitting", style = Type.Mono.copy(fontSize = 10.sp)) }
                    }
                    if (hz.featureGain.isNotEmpty()) {
                        Gap(6)
                        Text("TOP FEATURE WEIGHTS", style = Type.Label)
                        hz.featureGain.take(5).forEach { fw ->
                            Row(Modifier.padding(vertical = 3.dp), verticalAlignment = Alignment.CenterVertically) {
                                Text(fw.feature, style = Type.Mono.copy(fontSize = 11.sp), modifier = Modifier.width(140.dp), maxLines = 1)
                                Box(Modifier.weight(1f)) { SpringBar((fw.weightPct / 100).toFloat(), Palette.Sky, height = 6.dp) }
                                Text(" ${"%.0f".format(fw.weightPct)}%", style = Type.Mono.copy(fontSize = 11.sp))
                            }
                        }
                    }
                }
            }
        }
    }
}
