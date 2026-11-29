package com.sightline.terminal.ui.components

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.composed
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.sightline.terminal.ui.theme.Palette
import com.sightline.terminal.ui.theme.Type
import kotlin.math.cos
import kotlin.math.sin

/* ------------------------------------------------------------------ shimmer skeleton */

/** Diagonal light sweep across a skeleton block — shown during refreshes instead of spinners. */
fun Modifier.shimmer(): Modifier = composed {
    val t = rememberInfiniteTransition(label = "shimmer")
    val x by t.animateFloat(-1f, 2f, infiniteRepeatable(tween(1300, easing = LinearEasing)), label = "x")
    background(
        Brush.linearGradient(
            listOf(Palette.Glass, Palette.GlassHi, Color(0xFF243048), Palette.GlassHi, Palette.Glass),
            start = Offset(x * 600f, 0f), end = Offset(x * 600f + 400f, 220f),
        )
    )
}

@Composable
fun SkeletonBlock(height: Dp, modifier: Modifier = Modifier, widthFraction: Float = 1f) {
    Box(modifier.fillMaxWidth(widthFraction).height(height).clip(RoundedCornerShape(10.dp)).shimmer())
}

@Composable
fun SkeletonCard(lines: Int = 3, modifier: Modifier = Modifier) {
    GlassCard(modifier) {
        SkeletonBlock(18.dp, widthFraction = 0.45f)
        repeat(lines) { i ->
            Spacer(Modifier.height(10.dp))
            SkeletonBlock(14.dp, widthFraction = if (i % 2 == 0) 0.92f else 0.7f)
        }
    }
}

/* ------------------------------------------------------------------ animated number ticker */

/**
 * Per-character odometer: each changed glyph slides vertically (up when the value rises,
 * down when it falls). Tabular figures keep widths constant so nothing reflows.
 */
@Composable
fun AnimatedTicker(
    text: String,
    style: TextStyle = Type.Figure,
    rising: Boolean? = null,
    modifier: Modifier = Modifier,
) {
    Row(modifier, verticalAlignment = Alignment.CenterVertically) {
        text.forEachIndexed { i, ch ->
            AnimatedContent(
                targetState = ch,
                transitionSpec = {
                    val dir = if (rising == false) -1 else 1
                    (slideInVertically(spring(dampingRatio = 0.8f, stiffness = Spring.StiffnessMediumLow)) { it * dir } + fadeIn(tween(160)))
                        .togetherWith(slideOutVertically(tween(180)) { -it * dir } + fadeOut(tween(120)))
                },
                label = "tick$i",
            ) { c -> Text(c.toString(), style = style) }
        }
    }
}

/* ------------------------------------------------------------------ conviction / risk arc gauge */

/**
 * 240° arc gauge drawn on Canvas. The needle and sweep are driven by an [Animatable] with
 * spring physics (dampingRatio = 0.7), so updates overshoot slightly and settle like a
 * physical instrument. Zone ticks mark the signal thresholds.
 */
@Composable
fun ArcGauge(
    value: Float?,                       // 0..100 (null = no data)
    size: Dp = 220.dp,
    stroke: Dp = 14.dp,
    thresholds: List<Float> = listOf(30f, 45f, 60f, 75f),
    colorFor: (Float) -> Color = ::convictionColor,
    center: @Composable () -> Unit = {},
) {
    val anim = remember { Animatable(0f) }
    LaunchedEffect(value) {
        anim.animateTo((value ?: 0f).coerceIn(0f, 100f), spring(dampingRatio = 0.7f, stiffness = Spring.StiffnessVeryLow))
    }
    val v = anim.value
    val col = if (value == null) Palette.SlateDim else colorFor(v)
    Box(Modifier.size(size), contentAlignment = Alignment.Center) {
        Canvas(Modifier.size(size)) {
            val sw = stroke.toPx()
            val inset = sw / 2 + 6.dp.toPx()
            val arcSize = Size(this.size.width - inset * 2, this.size.height - inset * 2)
            val tl = Offset(inset, inset)
            // track
            drawArc(Palette.Hairline, 150f, 240f, false, tl, arcSize, style = Stroke(sw, cap = StrokeCap.Round))
            // glow + value sweep
            drawArc(col.copy(alpha = 0.18f), 150f, 240f * v / 100f, false, tl, arcSize, style = Stroke(sw * 2.2f, cap = StrokeCap.Round))
            drawArc(
                Brush.sweepGradient(listOf(Palette.Crimson, Palette.Amber, Palette.Emerald, Palette.Emerald), center = this.center),
                150f, 240f * v / 100f, false, tl, arcSize, style = Stroke(sw, cap = StrokeCap.Round),
            )
            // threshold ticks
            val r = arcSize.width / 2
            thresholds.forEach { th ->
                val a = Math.toRadians((150 + 240 * th / 100).toDouble())
                val c = this.center
                drawLine(Palette.Obsidian, Offset(c.x + (r - sw) * cos(a).toFloat(), c.y + (r - sw) * sin(a).toFloat()),
                    Offset(c.x + (r + sw) * cos(a).toFloat(), c.y + (r + sw) * sin(a).toFloat()), strokeWidth = 3.dp.toPx())
            }
            // needle dot
            rotate(150 + 240 * v / 100f) {
                drawCircle(Palette.Alabaster, radius = sw * 0.42f, center = Offset(this.center.x + r, this.center.y))
            }
        }
        center()
    }
}

fun convictionColor(v: Float): Color = when {
    v >= 60f -> Palette.Emerald
    v >= 45f -> Palette.Sky
    v >= 30f -> Palette.Amber
    else -> Palette.Crimson
}

/** Physical-risk meter: same instrument, amber/crimson scale (higher = more supply stress). */
@Composable
fun RiskMeter(value: Float?, label: String, size: Dp = 120.dp) {
    ArcGauge(value, size = size, stroke = 9.dp, thresholds = listOf(50f, 70f),
        colorFor = { if (it >= 70) Palette.Crimson else if (it >= 50) Palette.Amber else Palette.Emerald }) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            AnimatedTicker(value?.let { "%.0f".format(it) } ?: "—", style = Type.FigureSm)
            Text(label, style = Type.Label, textAlign = TextAlign.Center)
        }
    }
}

/* ------------------------------------------------------------------ staggered entrance */

/** Fade + rise with a per-index delay; use on list items for a cascading entrance. */
fun Modifier.staggeredEntrance(index: Int, baseDelayMs: Int = 45): Modifier = composed {
    val a = remember { Animatable(0f) }
    LaunchedEffect(Unit) {
        a.animateTo(1f, tween(durationMillis = 420, delayMillis = (index.coerceAtMost(14)) * baseDelayMs, easing = FastOutSlowInEasing))
    }
    graphicsLayer {
        alpha = a.value
        translationY = (1f - a.value) * 28.dp.toPx()
    }
}

/** Horizontal bar whose fill springs to its target width. */
@Composable
fun SpringBar(fraction: Float, color: Color, modifier: Modifier = Modifier, height: Dp = 8.dp) {
    val f by animateFloatAsState(fraction.coerceIn(0f, 1f), spring(dampingRatio = 0.7f, stiffness = Spring.StiffnessLow), label = "bar")
    Box(modifier.fillMaxWidth().height(height).clip(RoundedCornerShape(height)).background(Palette.Hairline)) {
        Box(Modifier.fillMaxWidth(f).height(height).clip(RoundedCornerShape(height))
            .background(Brush.horizontalGradient(listOf(color.copy(alpha = 0.55f), color))))
    }
}

/** Soft breathing dot for "live" indicators. */
@Composable
fun LiveDot(color: Color = Palette.Emerald, modifier: Modifier = Modifier) {
    val t = rememberInfiniteTransition(label = "live")
    val s by t.animateFloat(0.6f, 1f, infiniteRepeatable(tween(900), RepeatMode.Reverse), label = "s")
    Box(modifier.padding(2.dp).size(8.dp).graphicsLayer { scaleX = s; scaleY = s; alpha = s }.clip(RoundedCornerShape(50))
        .background(color))
}
