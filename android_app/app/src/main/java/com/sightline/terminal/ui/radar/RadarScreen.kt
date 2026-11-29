package com.sightline.terminal.ui.radar

import androidx.compose.animation.AnimatedContent
import androidx.compose.foundation.layout.Arrangement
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
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.compose.viewModel
import com.airbnb.lottie.compose.LottieAnimation
import com.airbnb.lottie.compose.LottieCompositionSpec
import com.airbnb.lottie.compose.LottieConstants
import com.airbnb.lottie.compose.rememberLottieComposition
import com.patrykandpatrick.vico.compose.cartesian.CartesianChartHost
import com.patrykandpatrick.vico.compose.cartesian.axis.rememberBottom
import com.patrykandpatrick.vico.compose.cartesian.axis.rememberStart
import com.patrykandpatrick.vico.compose.cartesian.layer.rememberColumnCartesianLayer
import com.patrykandpatrick.vico.compose.cartesian.rememberCartesianChart
import com.patrykandpatrick.vico.compose.common.component.rememberLineComponent
import com.patrykandpatrick.vico.compose.common.fill
import com.patrykandpatrick.vico.core.cartesian.axis.HorizontalAxis
import com.patrykandpatrick.vico.core.cartesian.axis.VerticalAxis
import com.patrykandpatrick.vico.core.cartesian.data.CartesianChartModelProducer
import com.patrykandpatrick.vico.core.cartesian.data.columnSeries
import com.patrykandpatrick.vico.core.cartesian.layer.ColumnCartesianLayer
import com.sightline.terminal.R
import com.sightline.terminal.data.IntelRepository
import com.sightline.terminal.data.Resource
import com.sightline.terminal.data.remote.ClimateIdx
import com.sightline.terminal.data.remote.Earth
import com.sightline.terminal.data.remote.IntelEvent
import com.sightline.terminal.data.remote.Telemetry
import com.sightline.terminal.ui.components.FreshnessBanner
import com.sightline.terminal.ui.components.Gap
import com.sightline.terminal.ui.components.GlassCard
import com.sightline.terminal.ui.components.ImpactBadge
import com.sightline.terminal.ui.components.KeyValue
import com.sightline.terminal.ui.components.Pill
import com.sightline.terminal.ui.components.RiskMeter
import com.sightline.terminal.ui.components.SectionHeader
import com.sightline.terminal.ui.components.SkeletonCard
import com.sightline.terminal.ui.components.SourceChip
import com.sightline.terminal.ui.components.staggeredEntrance
import com.sightline.terminal.ui.nav.LocalContainer
import com.sightline.terminal.ui.theme.Palette
import com.sightline.terminal.ui.theme.Type
import com.sightline.terminal.util.ago
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch

class RadarViewModel(private val repo: IntelRepository) : ViewModel() {
    private val _earth = MutableStateFlow(Resource<Earth>(loading = true))
    val earth: StateFlow<Resource<Earth>> = _earth
    private val _local = MutableStateFlow(Resource<List<IntelEvent>>(loading = true))
    val local: StateFlow<Resource<List<IntelEvent>>> = _local
    private val _intl = MutableStateFlow(Resource<List<IntelEvent>>(loading = true))
    val intl: StateFlow<Resource<List<IntelEvent>>> = _intl

    init {
        viewModelScope.launch { repo.earth().collect { _earth.value = it } }
        viewModelScope.launch {
            repo.events(null).collect { r ->
                _local.value = r.copy(data = r.data?.filter { it.scope != "international" })
                _intl.value = r.copy(data = r.data?.filter { it.scope == "international" })
            }
        }
    }
}

@Composable
fun RadarScreen() {
    val container = LocalContainer.current
    val vm: RadarViewModel = viewModel { RadarViewModel(container.repository) }
    val earth by vm.earth.collectAsState()
    val local by vm.local.collectAsState()
    val intl by vm.intl.collectAsState()
    var tab by remember { mutableIntStateOf(0) }
    val e = earth.data
    val regions = e?.regions.orEmpty().filter { e?.telemetry?.containsKey(it.id) == true }
    var region by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(regions) { if (region == null) region = regions.firstOrNull { it.id == "wayanad" }?.id ?: regions.firstOrNull()?.id }
    val feed = if (tab == 0) local else intl

    LazyColumn(Modifier.fillMaxSize().statusBarsPadding(), contentPadding = PaddingValues(16.dp)) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("EARTH PHYSICS & EVENT RADAR", style = Type.Label)
                    Text("Weather · soil · ENSO · seismic", style = Type.Figure.copy(fontSize = 22.sp))
                }
                val comp = rememberLottieComposition(LottieCompositionSpec.RawRes(R.raw.radar_pulse))
                LottieAnimation(comp.value, iterations = LottieConstants.IterateForever, modifier = Modifier.size(56.dp))
            }
            Gap(8)
            FreshnessBanner(earth.fromCache, earth.meta?.stale == true, ago(earth.fetchedAt), earth.error)
        }
        if (e == null && earth.loading) item { SkeletonCard(4); Gap(); SkeletonCard(6) }
        e?.let { data ->
            item {
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    data.climate["ONI"]?.let { ClimateCard("ENSO · ONI", it, Modifier.weight(1f)) }
                    data.climate["DMI"]?.let { ClimateCard("IOD · DMI", it, Modifier.weight(1f)) }
                }
                Gap(12)
                LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    items(regions) { r ->
                        FilterChip(region == r.id, { region = r.id }, label = { Text(r.name.substringBefore(" ("), fontSize = 11.sp) },
                            colors = FilterChipDefaults.filterChipColors(selectedContainerColor = Palette.Amber.copy(alpha = 0.15f),
                                selectedLabelColor = Palette.Amber, containerColor = Palette.Glass, labelColor = Palette.Slate))
                    }
                }
                Gap(10)
            }
            item { AnimatedContent(region, label = "region") { id -> data.telemetry[id]?.let { TelemetryCard(it) } } }
            item { SectionHeader("USGS seismic & volcanic-arc monitor · 30 days") }
            item {
                GlassCard {
                    if (data.quakes.isEmpty()) Text("No M2.5+ events in watch zones (or M6+ globally) in the last 30 days.", style = Type.Mono)
                    data.quakes.take(12).forEachIndexed { i, q ->
                        Row(Modifier.staggeredEntrance(i, 25).padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                            Text("M%.1f".format(q.mag), style = Type.FigureSm.copy(color = when {
                                q.mag >= 6 -> Palette.Crimson; q.mag >= 5 -> Palette.Amber; else -> Palette.Slate }), modifier = Modifier.width(52.dp))
                            Column(Modifier.weight(1f)) {
                                Text(q.place ?: q.id, style = Type.Mono.copy(color = Palette.Alabaster), maxLines = 1, overflow = TextOverflow.Ellipsis)
                                Text("${q.zone.replace('_', ' ')} · ${q.time.take(16).replace('T', ' ')} UTC · ${q.depth?.let { "%.0f km".format(it) } ?: ""}",
                                    style = Type.Mono.copy(fontSize = 10.sp))
                            }
                            q.url?.let { SourceChip("USGS", it) }
                        }
                    }
                }
            }
        }
        item {
            SectionHeader("Event radar · 2-bullet briefings")
            SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
                listOf("Kerala · All-India", "International").forEachIndexed { i, l ->
                    SegmentedButton(tab == i, { tab = i }, SegmentedButtonDefaults.itemShape(i, 2),
                        colors = SegmentedButtonDefaults.colors(activeContainerColor = Palette.Emerald.copy(alpha = 0.15f),
                            activeContentColor = Palette.Emerald, inactiveContainerColor = Palette.Glass, inactiveContentColor = Palette.Slate)) {
                        Text(l, fontSize = 12.sp)
                    }
                }
            }
            Gap(10)
            FreshnessBanner(feed.fromCache, feed.meta?.stale == true, ago(feed.fetchedAt), feed.error)
        }
        if (feed.data == null && feed.loading) item { SkeletonCard(3); Gap(); SkeletonCard(3) }
        itemsIndexed(feed.data.orEmpty(), key = { _, ev -> "$tab-${ev.id}" }) { i, ev ->
            EventCard(ev, i); Gap(8)
        }
        item { Gap(30) }
    }
}

@Composable
private fun ClimateCard(title: String, c: ClimateIdx, modifier: Modifier) {
    val col = when {
        c.phase.startsWith("El Niño") || c.phase.startsWith("Positive") -> Palette.Amber
        c.phase.startsWith("La Niña") || c.phase.startsWith("Negative") -> Palette.Sky
        else -> Palette.Slate
    }
    GlassCard(modifier) {
        Text(title, style = Type.Label)
        Text("%+.2f".format(c.value), style = Type.Figure.copy(color = col))
        Text(c.phase, style = Type.FigureSm.copy(fontSize = 12.sp, color = col))
        Text("${c.period} · trend ${c.trend.joinToString(" → ") { "%+.1f".format(it) }}", style = Type.Mono.copy(fontSize = 10.sp))
        SourceChip("NOAA", c.source)
    }
}

@Composable
private fun TelemetryCard(t: Telemetry) {
    GlassCard {
        Text(t.region, style = Type.FigureSm)
        Text("${t.country} · observed to ${t.lastObserved}", style = Type.Mono)
        Gap(8)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceEvenly) {
            RiskMeter(t.soilRoot?.let { (it * 100).toFloat() }, "ROOT-ZONE\nWETNESS %")
            RiskMeter(t.precip30?.let { p -> t.precip30Normal?.takeIf { it > 0 }?.let { (100 * p / it).toFloat().coerceAtMost(100f) } },
                "30-DAY RAIN\n% OF NORMAL")
        }
        Gap(6)
        KeyValue("30-day rain", "${t.precip30?.let { "%.0f".format(it) } ?: "—"} mm  (normal ${t.precip30Normal?.let { "%.0f".format(it) } ?: "—"})",
            if ((t.precip30Anom ?: 0.0) < -25) Palette.Amber else Palette.Alabaster)
        KeyValue("Anomaly", t.precip30Anom?.let { "%+.0f%%".format(it) } ?: "—")
        KeyValue("Root-zone soil z-score", t.soilRootZ?.let { "%+.2f".format(it) } ?: "—",
            if ((t.soilRootZ ?: 0.0) < -1) Palette.Crimson else Palette.Alabaster)
        KeyValue("Tmax anomaly", t.tmaxAnom?.let { "%+.1f °C".format(it) } ?: "—")
        KeyValue("Next 16 days", "${t.fc16?.let { "%.0f".format(it) } ?: "—"} mm vs ${t.fc16Normal?.let { "%.0f".format(it) } ?: "—"} normal")
        if (t.forecastDaily.isNotEmpty()) {
            Gap(8)
            Text("16-DAY RAINFALL FORECAST (mm/day)", style = Type.Label)
            RainColumns(t.forecastDaily.map { it.precip ?: 0.0 })
        }
        Row {
            SourceChip("NASA POWER (observed)", "https://power.larc.nasa.gov/")
            Spacer(Modifier.width(12.dp))
            SourceChip("Open-Meteo (forecast)", "https://open-meteo.com/")
        }
    }
}

@Composable
private fun RainColumns(values: List<Double>) {
    val producer = remember { CartesianChartModelProducer() }
    LaunchedEffect(values) { producer.runTransaction { columnSeries { series(values) } } }
    CartesianChartHost(
        rememberCartesianChart(
            rememberColumnCartesianLayer(ColumnCartesianLayer.ColumnProvider.series(
                rememberLineComponent(fill(Palette.Sky), thickness = 8.dp))),
            startAxis = VerticalAxis.rememberStart(),
            bottomAxis = HorizontalAxis.rememberBottom(),
        ),
        producer, Modifier.fillMaxWidth().height(150.dp),
    )
}

@Composable
private fun EventCard(ev: IntelEvent, i: Int) {
    GlassCard(Modifier.staggeredEntrance(i)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            ImpactBadge(ev.impact)
            Spacer(Modifier.width(8.dp))
            Pill(ev.domain, Palette.Slate)
            Spacer(Modifier.width(6.dp))
            Text(ev.horizon.substringBefore(" ("), style = Type.Mono.copy(fontSize = 10.sp), modifier = Modifier.weight(1f), maxLines = 1)
        }
        Gap(8)
        Text("• ${ev.bullet1}", style = Type.FigureSm.copy(fontSize = 13.sp))
        Gap(4)
        Text("• ${ev.bullet2}", style = Type.Mono.copy(fontSize = 12.sp))
        Gap(6)
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("${ev.published?.take(10) ?: ""} · ${ev.publisher ?: ev.source ?: ""}  ", style = Type.Mono.copy(fontSize = 10.sp),
                maxLines = 1, modifier = Modifier.weight(1f, fill = false))
            SourceChip("verified source", ev.url)
        }
    }
}
