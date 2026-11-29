package com.sightline.terminal.ui.trade

import android.content.Intent
import androidx.compose.animation.AnimatedContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material.icons.rounded.IosShare
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.compose.viewModel
import com.sightline.terminal.data.IntelRepository
import com.sightline.terminal.data.Resource
import com.sightline.terminal.data.remote.DirEntry
import com.sightline.terminal.data.remote.FlowRow
import com.sightline.terminal.data.remote.TradeFlow
import com.sightline.terminal.data.remote.TradeHub
import com.sightline.terminal.ui.components.EmptyRadar
import com.sightline.terminal.ui.components.FreshnessBanner
import com.sightline.terminal.ui.components.Gap
import com.sightline.terminal.ui.components.GlassCard
import com.sightline.terminal.ui.components.KeyValue
import com.sightline.terminal.ui.components.Pill
import com.sightline.terminal.ui.components.SectionHeader
import com.sightline.terminal.ui.components.SkeletonCard
import com.sightline.terminal.ui.components.SourceChip
import com.sightline.terminal.ui.components.SpringBar
import com.sightline.terminal.ui.components.staggeredEntrance
import com.sightline.terminal.ui.nav.LocalContainer
import com.sightline.terminal.ui.theme.Palette
import com.sightline.terminal.ui.theme.Type
import com.sightline.terminal.util.ago
import com.sightline.terminal.util.fmtCompactUsd
import com.sightline.terminal.util.fmtPrice
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch

class TradeViewModel(private val repo: IntelRepository) : ViewModel() {
    private val _hub = MutableStateFlow(Resource<TradeHub>(loading = true))
    val hub: StateFlow<Resource<TradeHub>> = _hub
    private var job: Job? = null
    init { load(null) }
    fun load(role: String?) {
        job?.cancel()
        job = viewModelScope.launch { repo.trade(role, null).collect { _hub.value = it } }
    }
}

private val ROLES = listOf(null to "All", "importer" to "Importers / buyers", "exporter" to "Exporters", "competitor" to "Competitors")

@Composable
fun TradeHubScreen() {
    val container = LocalContainer.current
    val vm: TradeViewModel = viewModel { TradeViewModel(container.repository) }
    val hub by vm.hub.collectAsState()
    var role by remember { mutableStateOf<String?>(null) }
    var query by remember { mutableStateOf("") }
    val flows = hub.data?.flows.orEmpty()
    var hs by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(flows.keys) { if (hs == null || hs !in flows) hs = flows.keys.firstOrNull() }
    val clip = LocalClipboardManager.current
    val ctx = LocalContext.current
    val snack = remember { SnackbarHostState() }
    val scope = rememberCoroutineScope()
    val dir = hub.data?.directory.orEmpty().filter { d ->
        query.isBlank() || listOf(d.name, d.country, d.city, d.products, d.verifiedBy).any { it?.contains(query, true) == true }
    }

    Box(Modifier.fillMaxSize()) {
        LazyColumn(Modifier.fillMaxSize().statusBarsPadding(), contentPadding = PaddingValues(16.dp)) {
            item {
                Text("GLOBAL TRADE HUB", style = Type.Label)
                Text("Flows, spreads & verified counterparties", style = Type.Figure.copy(fontSize = 22.sp))
                Gap(8)
                FreshnessBanner(hub.fromCache, hub.meta?.stale == true, ago(hub.fetchedAt), hub.error)
            }
            if (hub.data == null && hub.loading) item { SkeletonCard(5); Gap(); SkeletonCard(4) }
            if (flows.isNotEmpty()) {
                item {
                    LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        items(flows.values.toList()) { f ->
                            FilterChip(hs == f.hs, { hs = f.hs }, label = { Text("HS ${f.hs} · ${f.description.take(22)}", fontSize = 11.sp) },
                                colors = FilterChipDefaults.filterChipColors(selectedContainerColor = Palette.Emerald.copy(alpha = 0.15f),
                                    selectedLabelColor = Palette.Emerald, containerColor = Palette.Glass, labelColor = Palette.Slate))
                        }
                    }
                    Gap(10)
                }
                item { AnimatedContent(hs, label = "hs") { code -> flows[code]?.let { FlowCards(it) } } }
            } else if (!hub.loading) item { GlassCard { EmptyRadar("No verified UN Comtrade flows yet — run the trade stage of the pipeline.") } }

            item {
                SectionHeader("Counterparty directory · ${dir.size}") {
                    IconButton(onClick = {
                        val csv = buildString {
                            appendLine("name,role,country,city,products,verified_by,source_url")
                            dir.forEach { d -> appendLine(listOf(d.name, d.role, d.country, d.city, d.products, d.verifiedBy, d.sourceUrl)
                                .joinToString(",") { "\"${(it ?: "").replace("\"", "'")}\"" }) }
                        }
                        ctx.startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).apply {
                            type = "text/csv"; putExtra(Intent.EXTRA_TEXT, csv); putExtra(Intent.EXTRA_SUBJECT, "Sightline counterparties")
                        }, "Export directory"))
                    }) { Icon(Icons.Rounded.IosShare, "export", tint = Palette.Slate) }
                }
                OutlinedTextField(query, { query = it }, Modifier.fillMaxWidth(), singleLine = true,
                    leadingIcon = { Icon(Icons.Rounded.Search, null, tint = Palette.SlateDim) },
                    placeholder = { Text("Search name, country, city, product…", color = Palette.SlateDim) },
                    colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = Palette.Emerald, unfocusedBorderColor = Palette.Hairline,
                        focusedTextColor = Palette.Alabaster, unfocusedTextColor = Palette.Alabaster))
                Gap(8)
                LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    items(ROLES) { (r, l) ->
                        FilterChip(role == r, { role = r; vm.load(r) }, label = { Text(l, fontSize = 11.sp) },
                            colors = FilterChipDefaults.filterChipColors(selectedContainerColor = Palette.Emerald.copy(alpha = 0.15f),
                                selectedLabelColor = Palette.Emerald, containerColor = Palette.Glass, labelColor = Palette.Slate))
                    }
                }
                Gap(8)
            }
            itemsIndexed(dir, key = { i, d -> "${d.name}|${d.role}|$i" }) { i, d ->
                DirCard(d, i) {
                    clip.setText(AnnotatedString(listOfNotNull(d.name, d.city, d.country, d.products, d.sourceUrl).joinToString(" · ")))
                    scope.launch { snack.showSnackbar("Copied ${d.name}") }
                }
                Gap(8)
            }
            item { Gap(30) }
        }
        SnackbarHost(snack, Modifier.align(Alignment.BottomCenter))
    }
}

@Composable
private fun FlowCards(f: TradeFlow) {
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        f.spread?.let { s ->
            GlassCard {
                Text("INTERNATIONAL vs DOMESTIC · ₹/kg", style = Type.Label)
                Gap(8)
                val max = maxOf(s.intl, s.domestic)
                BarLine("Export unit value", s.intl, max, Palette.Emerald, "₹${fmtPrice(s.intl, "₹")}")
                BarLine("Domestic", s.domestic, max, Palette.Sky, "₹${fmtPrice(s.domestic, "₹")}")
                Gap(4)
                Text("Spread ${if (s.spreadPct >= 0) "+" else ""}${s.spreadPct}%", style = Type.FigureSm.copy(
                    color = if (s.spreadPct >= 0) Palette.Emerald else Palette.Crimson))
                Text("${s.intlBasis}\n${s.domesticBasis} (as of ${s.domesticAsOf})", style = Type.Mono.copy(fontSize = 10.sp))
            }
        }
        FlowList("Top importers ${f.year} · who is buying", f.importers, Palette.Emerald)
        FlowList("Top exporters ${f.year} · competition", f.exporters, Palette.Amber)
        FlowList("India's top destinations ${f.year}", f.indiaPartners, Palette.Sky)
        SourceChip("UN Comtrade · HS ${f.hs}", f.sourceUrl)
    }
}

@Composable
private fun FlowList(title: String, rows: List<FlowRow>, color: androidx.compose.ui.graphics.Color) {
    if (rows.isEmpty()) return
    GlassCard {
        Text(title.uppercase(), style = Type.Label)
        Gap(6)
        val max = rows.maxOf { it.valueUsd }
        rows.take(10).forEachIndexed { i, r ->
            Column(Modifier.staggeredEntrance(i, 30)) {
                BarLine(r.country, r.valueUsd, max, color,
                    fmtCompactUsd(r.valueUsd) + (r.usdPerKg?.let { "  ·  $${"%.2f".format(it)}/kg" } ?: ""))
            }
        }
    }
}

@Composable
private fun BarLine(label: String, v: Double, max: Double, color: androidx.compose.ui.graphics.Color, value: String) {
    Column(Modifier.padding(vertical = 4.dp)) {
        Row {
            Text(label, style = Type.Mono.copy(color = Palette.Alabaster, fontSize = 12.sp), modifier = Modifier.weight(1f), maxLines = 1,
                overflow = TextOverflow.Ellipsis)
            Text(value, style = Type.FigureSm.copy(fontSize = 12.sp))
        }
        Spacer(Modifier.size(3.dp))
        SpringBar((v / max).toFloat(), color, height = 6.dp)
    }
}

@Composable
private fun DirCard(d: DirEntry, i: Int, onCopy: () -> Unit) {
    GlassCard(Modifier.staggeredEntrance(i)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(d.name, style = Type.FigureSm, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Text(listOfNotNull(d.city, d.country).joinToString(", "), style = Type.Mono)
            }
            Pill(d.role.replaceFirstChar { it.uppercase() }, when (d.role) {
                "importer", "buyer" -> Palette.Emerald; "competitor" -> Palette.Amber; else -> Palette.Sky
            })
            IconButton(onClick = onCopy) { Icon(Icons.Rounded.ContentCopy, "copy", tint = Palette.SlateDim, modifier = Modifier.size(18.dp)) }
        }
        d.products?.let { Text(it, style = Type.Mono.copy(fontSize = 11.sp), maxLines = 2, overflow = TextOverflow.Ellipsis) }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("✓ ", color = Palette.Emerald, fontSize = 11.sp)
            Box(Modifier.width(280.dp)) { SourceChip(d.verifiedBy ?: "source", d.sourceUrl) }
        }
    }
}
