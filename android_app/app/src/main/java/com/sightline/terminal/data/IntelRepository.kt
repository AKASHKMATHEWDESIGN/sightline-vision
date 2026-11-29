package com.sightline.terminal.data

import com.sightline.terminal.data.local.CacheDao
import com.sightline.terminal.data.local.CachedResponse
import com.sightline.terminal.data.remote.Dossier
import com.sightline.terminal.data.remote.Earth
import com.sightline.terminal.data.remote.Envelope
import com.sightline.terminal.data.remote.Forecast
import com.sightline.terminal.data.remote.Hierarchy
import com.sightline.terminal.data.remote.IntelApi
import com.sightline.terminal.data.remote.IntelEvent
import com.sightline.terminal.data.remote.Meta
import com.sightline.terminal.data.remote.Quote
import com.sightline.terminal.data.remote.TradeHub
import com.sightline.terminal.data.remote.WatchRow
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.serialization.KSerializer
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import okhttp3.ResponseBody

/**
 * UI state for any resource. `data` may be present while loading (cache-first), and an
 * error never discards the last good data: the UI shows it with a freshness banner instead.
 */
data class Resource<T>(
    val data: T? = null,
    val meta: Meta? = null,
    val loading: Boolean = false,
    val fromCache: Boolean = false,
    val fetchedAt: Long? = null,
    val error: String? = null,
)

class IntelRepository(private val api: () -> IntelApi, private val dao: CacheDao) {
    val json = Json { ignoreUnknownKeys = true; coerceInputValues = true; explicitNulls = false; isLenient = true }

    /** Offline-first: emit cache immediately, then network; on failure keep cache + error. */
    private fun <T> observe(key: String, ser: KSerializer<T>, fetch: suspend IntelApi.() -> ResponseBody): Flow<Resource<T>> = flow {
        val cached = dao.get(key)
        val cachedEnv = cached?.let { runCatching { json.decodeFromString(Envelope.serializer(ser), it.json) }.getOrNull() }
        emit(Resource(cachedEnv?.data, cachedEnv?.meta, loading = true, fromCache = cachedEnv != null, fetchedAt = cached?.fetchedAt))
        try {
            val body = api().fetch().string()
            val env = json.decodeFromString(Envelope.serializer(ser), body)
            val now = System.currentTimeMillis()
            dao.put(CachedResponse(key, body, now))
            emit(Resource(env.data, env.meta, loading = false, fromCache = false, fetchedAt = now))
        } catch (t: Throwable) {
            emit(Resource(cachedEnv?.data, cachedEnv?.meta, loading = false, fromCache = cachedEnv != null,
                fetchedAt = cached?.fetchedAt, error = t.message?.take(90) ?: t.javaClass.simpleName))
        }
    }

    fun commodities() = observe("commodities", ListSerializer(Quote.serializer())) { commodities() }
    fun watchlist() = observe("watchlist", ListSerializer(WatchRow.serializer())) { watchlist() }
    fun signal(id: String) = observe("signal:$id", Dossier.serializer()) { signal(id) }
    fun forecast(id: String) = observe("forecast:$id", Forecast.serializer()) { forecast(id) }
    fun chart(id: String, days: Int) = observe("chart:$id:$days", JsonElement.serializer()) { ohlcv(id, days) }
    fun hierarchy() = observe("hierarchy", Hierarchy.serializer()) { hierarchy() }
    fun trade(role: String?, q: String?) = observe("trade:${role.orEmpty()}:${q.orEmpty()}", TradeHub.serializer()) { trade(role, q) }
    fun events(scope: String?) = observe("events:${scope.orEmpty()}", ListSerializer(IntelEvent.serializer())) { events(scope) }
    fun earth() = observe("earth", Earth.serializer()) { earth() }

    suspend fun prune(maxAgeMs: Long = 14L * 24 * 3600 * 1000) = dao.prune(System.currentTimeMillis() - maxAgeMs)
}
