package com.sightline.terminal.ui.dashboard

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Tune
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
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
import com.sightline.terminal.data.remote.Dossier
import com.sightline.terminal.data.remote.Quote
import com.sightline.terminal.data.remote.WatchRow
import com.sightline.terminal.ui.components.AnimatedTicker
import com.sightline.terminal.ui.components.ArcGauge
import com.sightline.terminal.ui.components.EmptyRadar
import com.sightline.terminal.ui.components.FreshnessBanner
import com.sightline.terminal.ui.components.Gap
import com.sightline.terminal.ui.components.GlassCard
import com.sightline.terminal.ui.components.KeyValue
import com.sightline.terminal.ui.components.LiveDot
import com.sightline.terminal.ui.components.Pill
import com.sightline.terminal.ui.components.SectionHeader
import com.sightline.terminal.ui.components.SignalBadge
import com.sightline.terminal.ui.components.SkeletonCard
import com.sightline.terminal.ui.components.SourceChip
import com.sightline.terminal.ui.components.Sparkline
import com.sightline.terminal.ui.components.SpringBar
import com.sightline.terminal.ui.components.convictionColor
import com.sightline.terminal.ui.components.signalColor
import com.sightline.terminal.ui.components.staggeredEntrance
import com.sightline.terminal.ui.nav.HeroScopes
import com.sightline.terminal.ui.nav.LocalContainer
import com.sightline.terminal.ui.theme.Palette
import com.sightline.terminal.ui.theme.Type
import com.sightline.terminal.util.ago
import com.sightline.terminal.util.fmtPct
import com.sightline.terminal.util.fmtPrice

private val PILLARS = listOf(
    "technical" to "Technical & Valuation", "supply" to "Supply & Arrivals",
    "earth" to "Weather & Physics", "events" to "Geopolitics & Events",
)

@Composable
fun DashboardScreen(hero: HeroScopes, onOpenTerminal: (String) -> Unit) {
    val container = LocalContainer.current
    val vm: DashboardViewModel = viewModel { DashboardViewModel(container.repository) }
    val watch by vm.watchlist.collectAsState()
    val quotes by vm.quotes.collectAsState()
    val selected by vm.selected.collectAsState()
    val dossier by vm.dossier.collectAsState()
    var showSettings by remember { mutableStateOf(false) }

    val rows: List<WatchRow> = watch.data.orEmpty()
    val quoteById = quotes.data.orEmpty().associateBy { it.id }

    LazyColumn(
        Modifier.fillMaxSize().statusBarsPadding(),
        contentPadding = PaddingValues(horizontal = 16.dp, vertical = 12.dp),
    ) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        LiveDot(if (watch.error == null) Palette.Emerald else Palette.Amber)
                        Spacer(Modifier.width(6.dp))
                        Text("COMMAND", style = Type.Label)
                    }
                    Text("AI Buy / Sell Advisor", style = Type.Figure.copy(fontSize = 24.sp))
                }
                IconButton(onClick = vm::refresh) { Icon(Icons.Rounded.Refresh, "refresh", tint = Palette.Slate) }
                IconButton(onClick = { showSettings = true }) { Icon(Icons.Rounded.Tune, "backend", tint = Palette.Slate) }
            }
            Gap(10)
            FreshnessBanner(watch.fromCache, watch.meta?.stale == true, ago(watch.fetchedAt), watch.error)
        }

        // ---------------------------------------------------------- selector chips
        if (rows.isNotEmpty()) item {
            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                itemsIndexed(rows) { i, r ->
                    val on = r.id == selected
                    Box(
                        Modifier.staggeredEntrance(i).clip(RoundedCornerShape(50))
                            .background(if (on) Palette.Emerald.copy(alpha = 0.16f) else Palette.Glass)
                            .clickable { vm.select(r.id) }.padding(horizontal = 12.dp, vertical = 7.dp)
                    ) {
                        Text(r.name?.substringBefore("(")?.trim()?.take(26) ?: r.id, color = if (on) Palette.Emerald else Palette.Slate,
                            fontSize = 12.sp, maxLines = 1)
                    }
                }
            }
            Gap(12)
        }

        // ---------------------------------------------------------- hero dossier
        item {
            val d = dossier.data
            AnimatedContent(
                targetState = d?.seriesId to (d == null && dossier.loading),
                transitionSpec = { fadeIn(tween(300)) togetherWith fadeOut(tween(150)) }, label = "hero",
            ) { (_, loading) ->
                when {
                    loading || (d == null && watch.loading) -> SkeletonCard(lines = 8)
                    d == null || d.status != "ok" -> GlassCard { EmptyRadar(watch.meta?.notes?.firstOrNull()
                        ?: "No data reached the app. Check your internet connection, then tap refresh.") }
                    else -> HeroDossier(d, hero, onOpenTerminal)
                }
            }
        }

        // ---------------------------------------------------------- watchlist
        item { SectionHeader("Watchlist · ranked by conviction") }
        if (rows.isEmpty() && watch.loading) items3Skeleton()
        itemsIndexed(rows, key = { _, r -> r.id }) { i, r ->
            WatchCard(r, quoteById[r.id], i, hero) { onOpenTerminal(r.id) }
            Gap(10)
        }
        item { Gap(24) }
    }

    if (showSettings) BackendDialog(container.liveUrl, container.sourceLabel, onDismiss = { showSettings = false }) {
        container.setLiveUrl(it); showSettings = false; vm.refresh()
    }
}

private fun androidx.compose.foundation.lazy.LazyListScope.items3Skeleton() {
    items(3) { SkeletonCard(lines = 2); Gap(10) }
}

@Composable
private fun HeroDossier(d: Dossier, hero: HeroScopes, onOpen: (String) -> Unit) {
    GlassCard(Modifier.background(Palette.HeroGlow, RoundedCornerShape(20.dp)), onClick = { onOpen(d.seriesId) }) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                // Not a shared element: the watchlist card for the same series is on screen at the same
                // time and owns the "title-<id>" key that morphs into the terminal header.
                Text(d.name ?: d.seriesId, style = Type.FigureSm, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Text("as of ${d.asOf} · ${d.unit ?: ""}", style = Type.Mono)
            }
            SignalBadge(d.action, big = true)
        }
        Box(Modifier.fillMaxWidth().padding(vertical = 6.dp), contentAlignment = Alignment.Center) {
            ArcGauge(d.conviction?.toFloat(), size = 230.dp) {
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Text("CONVICTION", style = Type.Label)
                    AnimatedTicker("%.1f%%".format(d.conviction ?: 0.0), style = Type.Display,
                        rising = (d.conviction ?: 50.0) >= 50.0)
                    Text("evidence coverage ${d.coveragePct?.toInt() ?: 0}%", style = Type.Mono)
                }
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            d.entryZone?.let { Pill("Entry ${fmtPrice(it[0], d.unit)} – ${fmtPrice(it[1], d.unit)}", Palette.Emerald) }
            d.stop?.let { Pill("Stop ${fmtPrice(it, d.unit)}", Palette.Crimson) }
        }
        Gap(14)
        PILLARS.forEachIndexed { i, (k, label) ->
            val p = d.pillars[k]
            Column(Modifier.staggeredEntrance(i).padding(vertical = 5.dp)) {
                Row {
                    Text(label, style = Type.Mono.copy(color = Palette.Alabaster), modifier = Modifier.weight(1f))
                    Text(p?.score?.let { "%.0f".format(it) } ?: "n/a", style = Type.FigureSm.copy(
                        color = p?.score?.let { convictionColor(it.toFloat()) } ?: Palette.SlateDim))
                    Text("  ×${((p?.weight ?: 0.0) * 100).toInt()}%", style = Type.Mono)
                }
                Spacer(Modifier.height(5.dp))
                SpringBar(((p?.score ?: 0.0) / 100).toFloat(), p?.score?.let { convictionColor(it.toFloat()) } ?: Palette.Hairline)
            }
        }
        if (d.topDrivers.isNotEmpty()) {
            SectionHeader("Top verifiable drivers")
            d.topDrivers.forEachIndexed { i, dr ->
                Row(Modifier.staggeredEntrance(i + 4).padding(vertical = 5.dp)) {
                    Text(if (dr.effectPts >= 0) "▲" else "▼", color = if (dr.effectPts >= 0) Palette.Emerald else Palette.Crimson,
                        fontSize = 12.sp, modifier = Modifier.padding(top = 2.dp, end = 8.dp))
                    Column(Modifier.weight(1f)) {
                        Text(dr.evidence, style = Type.FigureSm.copy(fontSize = 13.sp))
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text("${dr.pillar} · ${"%+.1f".format(dr.effectPts)} pts  ", style = Type.Mono.copy(fontSize = 10.sp))
                            SourceChip(dr.source.removePrefix("https://").substringBefore("/").ifBlank { dr.source }, dr.source.takeIf { it.startsWith("http") })
                        }
                    }
                }
            }
        }
        d.pillars["events"]?.headlines?.takeIf { it.isNotEmpty() }?.let { hs ->
            SectionHeader("Headlines in the score")
            hs.forEach { h ->
                Row(Modifier.padding(vertical = 3.dp), verticalAlignment = Alignment.CenterVertically) {
                    com.sightline.terminal.ui.components.ImpactBadge(h.impact)
                    Spacer(Modifier.width(8.dp))
                    Column(Modifier.weight(1f)) {
                        Text(h.title, style = Type.Mono.copy(color = Palette.Alabaster), maxLines = 2, overflow = TextOverflow.Ellipsis)
                        SourceChip(h.published, h.url)
                    }
                }
            }
        }
        Gap(8)
        Text(d.disclaimer ?: "", style = Type.Mono.copy(fontSize = 10.sp, color = Palette.SlateDim))
    }
}

@Composable
private fun WatchCard(r: WatchRow, q: Quote?, index: Int, hero: HeroScopes, onClick: () -> Unit) {
    GlassCard(Modifier.staggeredEntrance(index), onClick = onClick) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                with(hero.shared) {
                    Text(r.name ?: r.id, style = Type.FigureSm, maxLines = 1, overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.sharedElement(rememberSharedContentState("title-${r.id}"), hero.anim))
                }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    AnimatedTicker(fmtPrice(r.lastPrice, r.unit), style = Type.Figure.copy(fontSize = 18.sp),
                        rising = (q?.changePct ?: 0.0) >= 0)
                    Spacer(Modifier.width(8.dp))
                    q?.changePct?.let {
                        Text(fmtPct(it), style = Type.FigureSm.copy(fontSize = 12.sp,
                            color = if (it >= 0) Palette.Emerald else Palette.Crimson))
                    }
                }
                Text("${r.unit ?: ""} · ${r.asOf ?: ""}", style = Type.Mono.copy(fontSize = 10.sp))
            }
            Column(horizontalAlignment = Alignment.End) {
                with(hero.shared) {
                    Box(Modifier.sharedElement(rememberSharedContentState("spark-${r.id}"), hero.anim)) {
                        Sparkline(q?.spark.orEmpty(), Modifier.size(86.dp, 34.dp),
                            color = if ((q?.changePct ?: 0.0) >= 0) Palette.Emerald else Palette.Crimson)
                    }
                }
                Spacer(Modifier.height(6.dp))
                SignalBadge(r.action)
                Text("%.0f%%".format(r.conviction ?: 0.0), style = Type.FigureSm.copy(color = signalColor(r.action)))
            }
        }
        r.topDriver?.evidence?.takeIf { it.isNotBlank() }?.let {
            Gap(6); Text("↳ $it", style = Type.Mono.copy(fontSize = 11.sp), maxLines = 2, overflow = TextOverflow.Ellipsis)
        }
        r.entryZone?.let { KeyValue("Entry zone", "${fmtPrice(it[0], r.unit)} – ${fmtPrice(it[1], r.unit)}", Palette.Emerald) }
    }
}

@Composable
private fun BackendDialog(current: String, label: String, onDismiss: () -> Unit, onSave: (String) -> Unit) {
    var url by remember { mutableStateOf(current) }
    AlertDialog(
        onDismissRequest = onDismiss, containerColor = Palette.Glass,
        title = { Text("Data source", style = Type.FigureSm) },
        text = {
            Column {
                Text("Now: $label", style = Type.Mono.copy(color = Palette.Emerald))
                Gap(8)
                Text("Leave empty to use the published data (updated by the scheduled GitHub workflow, no server needed). " +
                    "Or enter a live FastAPI backend, e.g. http://192.168.1.20:8000/ (uvicorn backend.api.main:app --host 0.0.0.0).",
                    style = Type.Mono)
                Gap(8)
                OutlinedTextField(url, { url = it }, singleLine = true, placeholder = { Text("published data") })
            }
        },
        confirmButton = { TextButton({ onSave(url) }) { Text("Save", color = Palette.Emerald) } },
        dismissButton = {
            Row {
                TextButton({ onSave("") }) { Text("Use published", color = Palette.Sky) }
                TextButton(onDismiss) { Text("Cancel", color = Palette.Slate) }
            }
        },
    )
}
