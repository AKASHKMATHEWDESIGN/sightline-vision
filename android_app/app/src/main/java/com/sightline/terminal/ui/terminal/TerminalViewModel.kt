package com.sightline.terminal.ui.terminal

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.sightline.terminal.data.IntelRepository
import com.sightline.terminal.data.Resource
import com.sightline.terminal.data.remote.Dossier
import com.sightline.terminal.data.remote.Forecast
import com.sightline.terminal.data.remote.Hierarchy
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonPrimitive

/** India cascading selection: state -> district -> market (or all) -> commodity. */
data class MandiPick(val state: String? = null, val district: String? = null, val market: String? = null, val commodity: String? = null) {
    val seriesId: String?
        get() = if (state != null && district != null && commodity != null) "MANDI|$state|$district|${market ?: "*"}|$commodity" else null
}

class TerminalViewModel(private val repo: IntelRepository, initial: String) : ViewModel() {
    val series = MutableStateFlow(initial)
    val days = MutableStateFlow(400)
    val mandi = MutableStateFlow(MandiPick())
    private val _chart = MutableStateFlow(Resource<JsonElement>(loading = true))
    val chart: StateFlow<Resource<JsonElement>> = _chart
    private val _fc = MutableStateFlow(Resource<Forecast>(loading = true))
    val forecast: StateFlow<Resource<Forecast>> = _fc
    private val _dossier = MutableStateFlow(Resource<Dossier>(loading = true))
    val dossier: StateFlow<Resource<Dossier>> = _dossier
    private val _hier = MutableStateFlow(Resource<Hierarchy>(loading = true))
    val hierarchy: StateFlow<Resource<Hierarchy>> = _hier
    private var jobs = listOf<Job>()

    init {
        viewModelScope.launch { repo.hierarchy().collect { _hier.value = it } }
        load()
    }

    fun open(id: String) { series.value = id; load() }
    fun setDays(d: Int) { days.value = d; load() }

    fun pickMandi(p: MandiPick) {
        mandi.value = p
        p.seriesId?.let { open(it) }
    }

    fun load() {
        jobs.forEach { it.cancel() }
        val id = series.value
        jobs = listOf(
            viewModelScope.launch { repo.chart(id, days.value).collect { _chart.value = it } },
            viewModelScope.launch { repo.forecast(id).collect { _fc.value = it } },
            viewModelScope.launch { repo.signal(id).collect { _dossier.value = it } },
        )
    }

    /** Display name from the chart payload meta (works for mandi ids too). */
    fun nameOf(chart: JsonElement?): String? =
        ((chart as? JsonObject)?.get("meta") as? JsonObject)?.get("name")?.jsonPrimitive?.content
}
