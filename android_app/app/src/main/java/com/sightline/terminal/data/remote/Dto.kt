package com.sightline.terminal.data.remote

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement

/* Every backend response: {"data": ..., "meta": {...}} */
@Serializable
data class Meta(
    @SerialName("generated_at") val generatedAt: String? = null,
    @SerialName("as_of") val asOf: String? = null,
    val sources: List<String> = emptyList(),
    val stale: Boolean = false,
    val notes: List<String> = emptyList(),
)

@Serializable
data class Envelope<T>(val data: T, val meta: Meta = Meta())

/* ---------------------------------------------------------------- quotes / watchlist */
@Serializable
data class Quote(
    val id: String, val name: String, val kind: String, val unit: String = "", val currency: String? = null,
    val last: Double, @SerialName("as_of") val asOf: String, val prev: Double? = null,
    @SerialName("change_pct") val changePct: Double? = null, val spark: List<Double> = emptyList(),
    val source: String = "", @SerialName("source_url") val sourceUrl: String = "",
    val signal: String? = null, val conviction: Double? = null,
)

@Serializable
data class Driver(
    val pillar: String = "", val factor: String = "", val evidence: String = "", val source: String = "",
    @SerialName("effect_pts") val effectPts: Double = 0.0,
)

@Serializable
data class WatchRow(
    val id: String, val name: String? = null, val action: String? = null, val conviction: Double? = null,
    val status: String? = null, @SerialName("as_of") val asOf: String? = null,
    @SerialName("last_price") val lastPrice: Double? = null, val unit: String? = null,
    val pillars: Map<String, Double?> = emptyMap(), @SerialName("entry_zone") val entryZone: List<Double>? = null,
    val stop: Double? = null, @SerialName("coverage_pct") val coveragePct: Double? = null,
    @SerialName("top_driver") val topDriver: Driver? = null,
)

/* ---------------------------------------------------------------- dossier */
@Serializable
data class Component(
    val name: String = "", val value: JsonElement? = null, val score: Double? = null, val text: String? = null,
    val source: String? = null,
)

@Serializable
data class Headline(val title: String, val impact: Int = 0, val url: String = "", val published: String = "")

@Serializable
data class Pillar(
    val score: Double? = null, val weight: Double = 0.0, val available: Boolean = false,
    val components: List<Component> = emptyList(), val headlines: List<Headline> = emptyList(),
)

@Serializable
data class Dossier(
    @SerialName("series_id") val seriesId: String, val name: String? = null, val unit: String? = null,
    val status: String = "", @SerialName("as_of") val asOf: String? = null,
    @SerialName("last_price") val lastPrice: Double? = null, val action: String? = null, val conviction: Double? = null,
    @SerialName("raw_score") val rawScore: Double? = null,
    @SerialName("evidence_coverage_pct") val coveragePct: Double? = null,
    @SerialName("target_entry_zone") val entryZone: List<Double>? = null,
    @SerialName("invalidation_stop") val stop: Double? = null, val atr14: Double? = null,
    val pillars: Map<String, Pillar> = emptyMap(), @SerialName("top_drivers") val topDrivers: List<Driver> = emptyList(),
    val method: String? = null, val disclaimer: String? = null,
)

/* ---------------------------------------------------------------- forecast */
@Serializable
data class Backtest(
    val status: String = "", @SerialName("mape_pct") val mape: Double? = null,
    @SerialName("naive_random_walk_mape_pct") val naiveMape: Double? = null,
    @SerialName("skill_vs_naive_pct") val skill: Double? = null,
    @SerialName("directional_accuracy_pct") val directional: Double? = null,
    @SerialName("band80_coverage_pct") val cov80: Double? = null, @SerialName("band95_coverage_pct") val cov95: Double? = null,
    @SerialName("band80_coverage_uncalibrated_pct") val cov80Raw: Double? = null,
    @SerialName("evaluation_points") val evalPoints: Int? = null, val folds: Int? = null,
    @SerialName("evaluation_start") val evalStart: String? = null, @SerialName("evaluation_end") val evalEnd: String? = null,
)

@Serializable
data class FeatureWeight(val feature: String, @SerialName("weight_pct") val weightPct: Double = 0.0)

@Serializable
data class Horizon(
    @SerialName("target_date") val targetDate: String, val median: Double, val band80: List<Double>, val band95: List<Double>,
    @SerialName("median_return_pct") val medianReturnPct: Double,
    @SerialName("model_weight") val modelWeight: Double = 1.0,
    @SerialName("feature_gain_pct") val featureGain: List<FeatureWeight> = emptyList(), val backtest: Backtest = Backtest(),
)

@Serializable
data class Forecast(
    @SerialName("series_id") val seriesId: String, val status: String, val name: String? = null, val unit: String? = null,
    @SerialName("last_close") val lastClose: Double? = null, @SerialName("last_date") val lastDate: String? = null,
    val horizons: Map<String, Horizon> = emptyMap(),
)

/* ---------------------------------------------------------------- hierarchy */
@Serializable
data class Hierarchy(
    val india: Map<String, Map<String, Map<String, List<String>>>> = emptyMap(),
    val global: Map<String, List<String>> = emptyMap(),
    val names: Map<String, String> = emptyMap(),
)

/* ---------------------------------------------------------------- trade */
@Serializable
data class DirEntry(
    val name: String, val role: String, val country: String, val city: String? = null, val products: String? = null,
    @SerialName("verified_by") val verifiedBy: String? = null, @SerialName("source_url") val sourceUrl: String? = null,
)

@Serializable
data class FlowRow(
    val country: String, @SerialName("value_usd") val valueUsd: Double, @SerialName("net_kg") val netKg: Double? = null,
    @SerialName("usd_per_kg") val usdPerKg: Double? = null,
)

@Serializable
data class Spread(
    @SerialName("international_inr_per_kg") val intl: Double, @SerialName("international_basis") val intlBasis: String,
    @SerialName("domestic_inr_per_kg") val domestic: Double, @SerialName("domestic_basis") val domesticBasis: String,
    @SerialName("domestic_as_of") val domesticAsOf: String, @SerialName("spread_pct") val spreadPct: Double,
)

@Serializable
data class TradeFlow(
    val hs: String, val description: String, val year: Int,
    @SerialName("top_importers") val importers: List<FlowRow> = emptyList(),
    @SerialName("top_exporters") val exporters: List<FlowRow> = emptyList(),
    @SerialName("india_top_partners") val indiaPartners: List<FlowRow> = emptyList(),
    @SerialName("intl_vs_domestic") val spread: Spread? = null, @SerialName("source_url") val sourceUrl: String = "",
)

@Serializable
data class TradeHub(val directory: List<DirEntry> = emptyList(), val flows: Map<String, TradeFlow> = emptyMap())

/* ---------------------------------------------------------------- events */
@Serializable
data class IntelEvent(
    val id: String, val published: String? = null, val title: String, val publisher: String? = null,
    @SerialName("bullet_1") val bullet1: String, @SerialName("bullet_2") val bullet2: String,
    val domain: String = "", val scope: String = "", @SerialName("impact_score") val impact: Int = 0,
    @SerialName("time_horizon") val horizon: String = "", val commodities: String? = null,
    @SerialName("verified_source_url") val url: String, val source: String? = null,
)

/* ---------------------------------------------------------------- earth */
@Serializable
data class Region(val id: String, val name: String, val country: String, val state: String = "", val lat: Double, val lon: Double,
                  val role: String = "")

@Serializable
data class FcDay(val date: String, @SerialName("precip_mm") val precip: Double? = null, @SerialName("tmax_c") val tmax: Double? = null)

@Serializable
data class Telemetry(
    @SerialName("region_id") val regionId: String, val region: String, val country: String = "",
    @SerialName("last_observed") val lastObserved: String? = null,
    @SerialName("precip_30d_mm") val precip30: Double? = null, @SerialName("precip_30d_normal_mm") val precip30Normal: Double? = null,
    @SerialName("precip_30d_anom_pct") val precip30Anom: Double? = null,
    @SerialName("soil_root_wetness") val soilRoot: Double? = null, @SerialName("soil_root_z") val soilRootZ: Double? = null,
    @SerialName("tmax_anom_c") val tmaxAnom: Double? = null,
    @SerialName("forecast_16d_mm") val fc16: Double? = null, @SerialName("forecast_16d_normal_mm") val fc16Normal: Double? = null,
    @SerialName("forecast_daily") val forecastDaily: List<FcDay> = emptyList(),
)

@Serializable
data class ClimateIdx(val value: Double, val period: String, val phase: String, val source: String = "",
                      @SerialName("trend_3") val trend: List<Double> = emptyList())

@Serializable
data class Quake(
    val id: String, val time: String, val mag: Double, val lat: Double, val lon: Double,
    @SerialName("depth_km") val depth: Double? = null, val place: String? = null,
    @SerialName("watch_zone") val zone: String = "", @SerialName("source_url") val url: String? = null,
)

@Serializable
data class Earth(
    val regions: List<Region> = emptyList(), val telemetry: Map<String, Telemetry> = emptyMap(),
    val climate: Map<String, ClimateIdx> = emptyMap(), val quakes: List<Quake> = emptyList(),
)
