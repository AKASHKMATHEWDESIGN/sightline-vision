package com.sightline.terminal.util

import java.text.NumberFormat
import java.util.Locale
import kotlin.math.abs

private val inLocale = Locale("en", "IN")

/** Price formatting with magnitude-aware precision (₹ uses Indian digit grouping). */
fun fmtPrice(v: Double?, unit: String? = null): String {
    if (v == null || v.isNaN()) return "—"
    val digits = when {
        abs(v) >= 10_000 -> 0
        abs(v) >= 100 -> 2
        abs(v) >= 1 -> 3
        else -> 4
    }
    val nf = NumberFormat.getNumberInstance(if (unit?.contains("₹") == true || unit == "INR") inLocale else Locale.US).apply {
        minimumFractionDigits = digits; maximumFractionDigits = digits
    }
    return nf.format(v)
}

fun fmtPct(v: Double?, signed: Boolean = true): String =
    if (v == null || v.isNaN()) "—" else (if (signed && v > 0) "+" else "") + String.format(Locale.US, "%.2f%%", v)

fun fmtCompactUsd(v: Double?): String {
    if (v == null) return "—"
    return when {
        v >= 1e9 -> String.format(Locale.US, "$%.2fB", v / 1e9)
        v >= 1e6 -> String.format(Locale.US, "$%.1fM", v / 1e6)
        v >= 1e3 -> String.format(Locale.US, "$%.0fK", v / 1e3)
        else -> String.format(Locale.US, "$%.0f", v)
    }
}

fun ago(epochMs: Long?): String? {
    epochMs ?: return null
    val m = (System.currentTimeMillis() - epochMs) / 60_000
    return when {
        m < 1 -> "just now"; m < 60 -> "${m}m ago"; m < 1440 -> "${m / 60}h ago"; else -> "${m / 1440}d ago"
    }
}
