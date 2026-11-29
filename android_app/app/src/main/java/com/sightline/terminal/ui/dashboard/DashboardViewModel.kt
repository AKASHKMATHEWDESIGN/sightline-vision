package com.sightline.terminal.ui.dashboard

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.sightline.terminal.data.IntelRepository
import com.sightline.terminal.data.Resource
import com.sightline.terminal.data.remote.Dossier
import com.sightline.terminal.data.remote.Quote
import com.sightline.terminal.data.remote.WatchRow
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch

class DashboardViewModel(private val repo: IntelRepository) : ViewModel() {
    private val _watch = MutableStateFlow(Resource<List<WatchRow>>(loading = true))
    val watchlist: StateFlow<Resource<List<WatchRow>>> = _watch
    private val _quotes = MutableStateFlow(Resource<List<Quote>>(loading = true))
    val quotes: StateFlow<Resource<List<Quote>>> = _quotes
    private val _selected = MutableStateFlow<String?>(null)
    val selected: StateFlow<String?> = _selected
    private val _dossier = MutableStateFlow(Resource<Dossier>(loading = true))
    val dossier: StateFlow<Resource<Dossier>> = _dossier
    private var dossierJob: Job? = null

    init { refresh() }

    fun refresh() {
        viewModelScope.launch {
            repo.watchlist().collect { r ->
                _watch.value = r
                if (_selected.value == null) r.data?.firstOrNull()?.id?.let { select(it) }
            }
        }
        viewModelScope.launch { repo.commodities().collect { _quotes.value = it } }
        _selected.value?.let { select(it) }
        viewModelScope.launch { repo.prune() }
    }

    fun select(id: String) {
        _selected.value = id
        dossierJob?.cancel()
        dossierJob = viewModelScope.launch { repo.signal(id).collect { _dossier.value = it } }
    }
}
