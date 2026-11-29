package com.sightline.terminal.di

import android.content.Context
import com.sightline.terminal.BuildConfig
import com.sightline.terminal.data.IntelRepository
import com.sightline.terminal.data.local.IntelDatabase
import com.sightline.terminal.data.remote.IntelApi
import okhttp3.Cache
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import java.io.File
import java.util.concurrent.TimeUnit

/** Manual DI: one OkHttp client, a Retrofit API rebuilt when the backend URL changes, Room. */
class AppContainer(private val ctx: Context) {
    private val prefs = ctx.getSharedPreferences("sightline", Context.MODE_PRIVATE)

    var baseUrl: String = prefs.getString("base_url", null) ?: BuildConfig.API_BASE_URL
        private set

    private val http = OkHttpClient.Builder()
        .cache(Cache(File(ctx.cacheDir, "http"), 16L * 1024 * 1024))
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(45, TimeUnit.SECONDS)
        .retryOnConnectionFailure(true)
        .addInterceptor(HttpLoggingInterceptor().apply {
            level = if (BuildConfig.DEBUG) HttpLoggingInterceptor.Level.BASIC else HttpLoggingInterceptor.Level.NONE
        })
        .build()

    @Volatile private var api: IntelApi = buildApi(baseUrl)

    private fun buildApi(url: String): IntelApi =
        Retrofit.Builder().baseUrl(if (url.endsWith("/")) url else "$url/").client(http).build().create(IntelApi::class.java)

    fun setBaseUrl(url: String) {
        val u = url.trim().let { if (it.endsWith("/")) it else "$it/" }
        baseUrl = u
        prefs.edit().putString("base_url", u).apply()
        api = buildApi(u)
    }

    private val db = IntelDatabase.build(ctx)
    val repository = IntelRepository({ api }, db.cache())
}
