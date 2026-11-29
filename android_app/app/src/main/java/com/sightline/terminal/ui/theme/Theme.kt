package com.sightline.terminal.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

/** Obsidian & Emerald institutional palette. */
object Palette {
    val Obsidian = Color(0xFF090D16)        // app background
    val Glass = Color(0xFF121826)           // elevated card
    val GlassHi = Color(0xFF182033)         // pressed / nested
    val Hairline = Color(0xFF1F2A3D)
    val Alabaster = Color(0xFFF8FAFC)       // primary text
    val Slate = Color(0xFF94A3B8)           // secondary text
    val SlateDim = Color(0xFF64748B)
    val Emerald = Color(0xFF10B981)         // bullish
    val EmeraldDeep = Color(0xFF047857)
    val Crimson = Color(0xFFEF4444)         // bearish
    val Amber = Color(0xFFF59E0B)           // macro / geological warnings
    val Sky = Color(0xFF38BDF8)
    val Violet = Color(0xFFA78BFA)

    /** 1dp border gradient for frosted glass cards. */
    val CardBorder = Brush.linearGradient(listOf(Color(0x33F8FAFC), Color(0x0DF8FAFC), Color(0x2210B981)))
    val HeroGlow = Brush.radialGradient(listOf(Color(0x3310B981), Color(0x00090D16)))
}

@Immutable
data class SignalColors(val bull: Color, val bear: Color, val warn: Color, val neutral: Color)

val LocalSignal = staticCompositionLocalOf { SignalColors(Palette.Emerald, Palette.Crimson, Palette.Amber, Palette.Slate) }

/** Tabular figures: every digit has the same advance width, so live tickers never jitter. */
const val TNUM = "tnum"
private val base = FontFamily.Default

object Type {
    val Display = TextStyle(fontFamily = base, fontWeight = FontWeight.SemiBold, fontSize = 34.sp, letterSpacing = (-0.5).sp,
        fontFeatureSettings = TNUM, color = Palette.Alabaster)
    val Figure = TextStyle(fontFamily = base, fontWeight = FontWeight.SemiBold, fontSize = 22.sp, fontFeatureSettings = TNUM,
        color = Palette.Alabaster)
    val FigureSm = TextStyle(fontFamily = base, fontWeight = FontWeight.Medium, fontSize = 14.sp, fontFeatureSettings = TNUM,
        color = Palette.Alabaster)
    val Mono = TextStyle(fontFamily = FontFamily.Monospace, fontSize = 12.sp, fontFeatureSettings = TNUM, color = Palette.Slate)
    val Label = TextStyle(fontFamily = base, fontWeight = FontWeight.Medium, fontSize = 11.sp, letterSpacing = 0.8.sp,
        color = Palette.Slate)
}

private val scheme = darkColorScheme(
    primary = Palette.Emerald, onPrimary = Palette.Obsidian, secondary = Palette.Amber, error = Palette.Crimson,
    background = Palette.Obsidian, onBackground = Palette.Alabaster, surface = Palette.Glass, onSurface = Palette.Alabaster,
    surfaceVariant = Palette.GlassHi, onSurfaceVariant = Palette.Slate, outline = Palette.Hairline,
    surfaceContainer = Palette.Glass, surfaceContainerHigh = Palette.GlassHi,
)

private val typography = Typography().let { t ->
    t.copy(
        titleLarge = t.titleLarge.copy(fontWeight = FontWeight.SemiBold, color = Palette.Alabaster),
        titleMedium = t.titleMedium.copy(fontWeight = FontWeight.SemiBold, color = Palette.Alabaster),
        bodyMedium = t.bodyMedium.copy(color = Palette.Alabaster, fontFeatureSettings = TNUM),
        bodySmall = t.bodySmall.copy(color = Palette.Slate, fontFeatureSettings = TNUM),
        labelSmall = Type.Label,
    )
}

@Composable
fun SightlineTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = scheme, typography = typography, content = content)
}
