package com.sightline.terminal.data.remote

import okhttp3.ResponseBody
import retrofit2.http.GET
import retrofit2.http.Query

/**
 * Raw-body endpoints: the repository stores the exact JSON in Room (offline-first) and
 * decodes it with kotlinx.serialization, so the cache and the network share one parser.
 */
interface IntelApi {
    @GET("commodities") suspend fun commodities(@Query("kind") kind: String? = null): ResponseBody
    @GET("markets/hierarchy") suspend fun hierarchy(): ResponseBody
    @GET("charts/ohlcv") suspend fun ohlcv(@Query("series_id") seriesId: String, @Query("days") days: Int = 400): ResponseBody
    @GET("forecast") suspend fun forecast(@Query("series_id") seriesId: String): ResponseBody
    @GET("advisor/signal") suspend fun signal(@Query("series_id") seriesId: String): ResponseBody
    @GET("advisor/watchlist") suspend fun watchlist(): ResponseBody
    @GET("trade/exporters-importers") suspend fun trade(
        @Query("role") role: String? = null, @Query("q") q: String? = null, @Query("hs") hs: String? = null,
    ): ResponseBody
    @GET("events/briefing") suspend fun events(
        @Query("scope") scope: String? = null, @Query("limit") limit: Int = 120,
    ): ResponseBody
    @GET("earth/weather-geology") suspend fun earth(@Query("region_ids") regionIds: String? = null): ResponseBody
}
