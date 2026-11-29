package com.sightline.terminal.di

import android.content.Context
import com.sightline.terminal.BuildConfig
import com.sightline.terminal.data.IntelRepository
import com.sightline.terminal.data.local.IntelDatabase
import com.sightline.terminal.data.remote.IntelApi
import com.sightline.terminal.data.remote.StaticIntelApi
import okhttp3.Cache
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import java.io.File
import java.util.concurrent.TimeUnit

/**
 * Manual DI. Two data-source modes behind one [IntelApi]:
 *  • PUBLISHED (default) — static JSON published by the scheduled GitHub workflow; no server needed.
 *  • LIVE — a running FastAPI backend (uvicorn backend.api.main:app), via Retrofit.
 */
class AppContainer(private val ctx: Context) {
    private val prefs = ctx.getSharedPreferences("sightline", Context.MODE_PRIVATE)

    /** Empty = published data; otherwise the live backend URL. */
    var liveUrl: String = prefs.getString("live_url", "") ?: ""
        private set
    val usingPublished: Boolean get() = liveUrl.isBlank()
    val publishedSources: List<String> = BuildConfig.STATIC_DATA_URLS.split(",").map { it.trim() }.filter { it.isNotEmpty() }
    val sourceLabel: String get() = if (usingPublished) "Published data (GitHub)" else liveUrl

    private val http = OkHttpClient.Builder()
        .cache(Cache(File(ctx.cacheDir, "http"), 32L * 1024 * 1024))
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(45, TimeUnit.SECONDS)
        .retryOnConnectionFailure(true)
        .addInterceptor(HttpLoggingInterceptor().apply {
            level = if (BuildConfig.DEBUG) HttpLoggingInterceptor.Level.BASIC else HttpLoggingInterceptor.Level.NONE
        })
        .build()

    @Volatile private var api: IntelApi = buildApi()

    private fun buildApi(): IntelApi =
        if (usingPublished) StaticIntelApi(publishedSources, http)
        else Retrofit.Builder().baseUrl(liveUrl.let { if (it.endsWith("/")) it else "$it/" }).client(http).build()
            .create(IntelApi::class.java)

    /** Pass "" to go back to published data. */
    fun setLiveUrl(url: String) {
        liveUrl = url.trim().let { if (it.isBlank() || it.endsWith("/")) it else "$it/" }
        prefs.edit().putString("live_url", liveUrl).apply()
        api = buildApi()
    }

    private val db = IntelDatabase.build(ctx)
    val repository = IntelRepository({ api }, db.cache())
}
