package com.sightline.terminal.data.remote

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.ResponseBody
import okhttp3.ResponseBody.Companion.toResponseBody
import java.io.IOException
import java.time.LocalDate

/**
 * Serverless data source: reads the JSON files that `backend/export_static.py` publishes to the
 * repository (static_api/), served free by raw.githubusercontent.com. Payloads are identical to
 * the live API; query features (chart range, role / search / scope filters) are applied here.
 *
 * `bases` are tried in order (e.g. the default branch first, then the feature branch), so the app
 * keeps working before and after a merge.
 */
class StaticIntelApi(private val bases: List<String>, private val http: OkHttpClient) : IntelApi {
    private val json = Json { ignoreUnknownKeys = true }
    private val mediaJson = "application/json".toMediaType()

    private suspend fun fetch(path: String): String = withContext(Dispatchers.IO) {
        var last: Exception? = null
        for (b in bases) {
            val url = (if (b.endsWith("/")) b else "$b/") + path
            try {
                http.newCall(Request.Builder().url(url).build()).execute().use { r ->
                    if (r.isSuccessful) return@withContext r.body!!.string()
                    last = IOException("HTTP ${r.code} for $path")
                }
            } catch (e: Exception) {
                last = e
            }
        }
        throw last ?: IOException("no data source")
    }

    private fun body(s: String): ResponseBody = s.toResponseBody(mediaJson)
    private fun body(e: JsonElement): ResponseBody = body(e.toString())

    /** Rebuild {"data": newData, "meta": meta} keeping the original meta. */
    private fun withData(env: JsonObject, data: JsonElement) = JsonObject(env + ("data" to data))

    override suspend fun commodities(kind: String?) = body(fetch("commodities.json"))
    override suspend fun hierarchy() = body(fetch("markets/hierarchy.json"))
    override suspend fun forecast(seriesId: String) = body(fetch("forecast/${safeId(seriesId)}.json"))
    override suspend fun signal(seriesId: String) = body(fetch("advisor/signal/${safeId(seriesId)}.json"))
    override suspend fun watchlist() = body(fetch("advisor/watchlist.json"))
    override suspend fun earth(regionIds: String?) = body(fetch("earth/weather-geology.json"))

    override suspend fun ohlcv(seriesId: String, days: Int): ResponseBody {
        val env = json.parseToJsonElement(fetch("charts/ohlcv/${safeId(seriesId)}.json")).jsonObject
        val data = env["data"]?.jsonObject ?: return body(env)
        val candles = data["candles"]?.jsonArray ?: return body(env)
        val lastT = candles.lastOrNull()?.jsonObject?.get("t")?.jsonPrimitive?.content ?: return body(env)
        val cutoff = LocalDate.parse(lastT).minusDays(days.toLong()).toString()
        fun keep(arr: JsonArray?, key: String) =
            JsonArray(arr.orEmpty().filter { (it.jsonObject[key]?.jsonPrimitive?.content ?: "") >= cutoff })
        val overlays = data["overlays"]?.jsonObject?.let { o -> JsonObject(o.mapValues { (_, v) -> keep(v.jsonArray, "t") }) }
        val sliced = JsonObject(data + mapOf(
            "candles" to keep(candles, "t"),
            "pins" to keep(data["pins"]?.jsonArray, "date"),
        ) + (overlays?.let { mapOf("overlays" to it) } ?: emptyMap()))
        return body(withData(env, sliced))
    }

    override suspend fun trade(role: String?, q: String?, hs: String?): ResponseBody {
        val env = json.parseToJsonElement(fetch("trade/exporters-importers.json")).jsonObject
        if (role == null && q.isNullOrBlank()) return body(env)
        val data = env["data"]!!.jsonObject
        val dir = data["directory"]!!.jsonArray.filter { e ->
            val o = e.jsonObject
            (role == null || o["role"]?.jsonPrimitive?.content == role) &&
                (q.isNullOrBlank() || o.values.any { it.toString().contains(q, ignoreCase = true) })
        }
        return body(withData(env, JsonObject(data + ("directory" to JsonArray(dir)))))
    }

    override suspend fun events(scope: String?, limit: Int): ResponseBody {
        val env = json.parseToJsonElement(fetch("events/briefing.json")).jsonObject
        if (scope == null) return body(env)
        val list = env["data"]!!.jsonArray.filter { it.jsonObject["scope"]?.jsonPrimitive?.content == scope }
        return body(withData(env, JsonArray(list.take(limit))))
    }

    companion object {
        /** Must match backend/export_static.py safe_id(). */
        fun safeId(id: String) = id.replace("|", "__").replace(" ", "_").replace("/", "-").replace("(", "").replace(")", "")
    }
}
