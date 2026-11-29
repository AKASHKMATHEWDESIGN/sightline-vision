package com.sightline.terminal.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.OpenInNew
import androidx.compose.material.icons.rounded.CloudOff
import androidx.compose.material.icons.rounded.History
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.airbnb.lottie.compose.LottieAnimation
import com.airbnb.lottie.compose.LottieCompositionSpec
import com.airbnb.lottie.compose.LottieConstants
import com.airbnb.lottie.compose.rememberLottieComposition
import com.sightline.terminal.R
import com.sightline.terminal.ui.theme.Palette
import com.sightline.terminal.ui.theme.Type

private val CardShape = RoundedCornerShape(20.dp)

/** Frosted-glass card: elevated obsidian surface with a 1dp gradient hairline. */
@Composable
fun GlassCard(modifier: Modifier = Modifier, onClick: (() -> Unit)? = null, content: @Composable ColumnScope.() -> Unit) {
    Column(
        modifier
            .fillMaxWidth()
            .clip(CardShape)
            .background(Palette.Glass)
            .border(BorderStroke(1.dp, Palette.CardBorder), CardShape)
            .then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier)
            .padding(16.dp),
        content = content,
    )
}

@Composable
fun SectionHeader(title: String, trailing: @Composable () -> Unit = {}) {
    Row(Modifier.fillMaxWidth().padding(top = 18.dp, bottom = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(title.uppercase(), style = Type.Label, modifier = Modifier.weight(1f))
        trailing()
    }
}

fun signalColor(action: String?): Color = when (action) {
    "STRONG BUY", "ACCUMULATE" -> Palette.Emerald
    "HOLD" -> Palette.Sky
    "WAIT FOR DIP" -> Palette.Amber
    "REDUCE / SELL" -> Palette.Crimson
    else -> Palette.SlateDim
}

@Composable
fun SignalBadge(action: String?, big: Boolean = false) {
    val c = signalColor(action)
    Box(
        Modifier.clip(RoundedCornerShape(50)).background(c.copy(alpha = 0.14f)).border(1.dp, c.copy(alpha = 0.6f), RoundedCornerShape(50))
            .padding(horizontal = if (big) 14.dp else 9.dp, vertical = if (big) 6.dp else 3.dp)
    ) {
        Text(action ?: "NO SIGNAL", color = c, fontSize = if (big) 14.sp else 10.sp, fontWeight = FontWeight.Bold, letterSpacing = 0.8.sp)
    }
}

/** Impact badge on the −5…+5 scale. */
@Composable
fun ImpactBadge(score: Int) {
    val c = when {
        score >= 2 -> Palette.Emerald; score <= -2 -> Palette.Crimson; score != 0 -> Palette.Amber; else -> Palette.SlateDim
    }
    Box(Modifier.clip(RoundedCornerShape(8.dp)).background(c.copy(alpha = 0.16f)).padding(horizontal = 8.dp, vertical = 3.dp)) {
        Text(if (score > 0) "+$score" else "$score", color = c, style = Type.FigureSm.copy(fontSize = 12.sp, color = c))
    }
}

@Composable
fun Pill(text: String, color: Color = Palette.Slate, modifier: Modifier = Modifier) {
    Box(modifier.clip(RoundedCornerShape(50)).background(Palette.GlassHi).border(1.dp, Palette.Hairline, RoundedCornerShape(50))
        .padding(horizontal = 10.dp, vertical = 4.dp)) {
        Text(text, color = color, style = Type.FigureSm.copy(fontSize = 12.sp, color = color), maxLines = 1)
    }
}

/** Tappable source attribution — every number in the app links back to where it came from. */
@Composable
fun SourceChip(label: String, url: String?) {
    val uri = LocalUriHandler.current
    Row(
        Modifier.clip(RoundedCornerShape(6.dp)).then(if (!url.isNullOrBlank()) Modifier.clickable { runCatching { uri.openUri(url) } } else Modifier)
            .padding(vertical = 2.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(Icons.AutoMirrored.Rounded.OpenInNew, null, tint = Palette.SlateDim, modifier = Modifier.size(11.dp))
        Spacer(Modifier.width(4.dp))
        Text(label, style = Type.Mono.copy(fontSize = 10.sp), maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

/** Shown when content comes from the offline cache or the backend flags a dataset as stale. */
@Composable
fun FreshnessBanner(fromCache: Boolean, stale: Boolean, ageText: String?, error: String?) {
    if (!fromCache && !stale && error == null) return
    val c = if (error != null && fromCache) Palette.Amber else if (stale) Palette.Amber else Palette.Sky
    Row(
        Modifier.fillMaxWidth().padding(bottom = 10.dp).clip(RoundedCornerShape(12.dp)).background(c.copy(alpha = 0.10f))
            .border(1.dp, c.copy(alpha = 0.35f), RoundedCornerShape(12.dp)).padding(horizontal = 12.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(if (error != null) Icons.Rounded.CloudOff else Icons.Rounded.History, null, tint = c, modifier = Modifier.size(16.dp))
        Spacer(Modifier.width(8.dp))
        Text(
            buildString {
                if (fromCache) append("Offline cache") else append("Live")
                ageText?.let { append(" · fetched $it") }
                if (stale) append(" · source data stale — last verified snapshot shown")
                if (error != null) append(" · network: $error")
            },
            style = Type.Mono.copy(color = c, fontSize = 11.sp),
        )
    }
}

@Composable
fun EmptyRadar(message: String) {
    val comp = rememberLottieComposition(LottieCompositionSpec.RawRes(R.raw.radar_pulse))
    Column(Modifier.fillMaxWidth().padding(24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        LottieAnimation(comp.value, iterations = LottieConstants.IterateForever, modifier = Modifier.size(140.dp))
        Text(message, style = Type.Mono, modifier = Modifier.padding(top = 8.dp))
    }
}

/** Minimal sparkline (Canvas, no allocation per frame beyond the path). */
@Composable
fun Sparkline(values: List<Double>, modifier: Modifier = Modifier, color: Color = Palette.Emerald) {
    if (values.size < 2) return
    Canvas(modifier) {
        val min = values.min(); val max = values.max(); val span = (max - min).takeIf { it > 0 } ?: 1.0
        val p = Path()
        values.forEachIndexed { i, v ->
            val x = size.width * i / (values.size - 1)
            val y = size.height - (size.height * ((v - min) / span)).toFloat()
            if (i == 0) p.moveTo(x, y) else p.lineTo(x, y)
        }
        drawPath(p, color, style = Stroke(width = 2.dp.toPx(), cap = StrokeCap.Round))
        drawCircle(color, 3.dp.toPx(), Offset(size.width, size.height - (size.height * ((values.last() - min) / span)).toFloat()))
    }
}

@Composable
fun KeyValue(k: String, v: String, color: Color = Palette.Alabaster) {
    Row(Modifier.fillMaxWidth().padding(vertical = 3.dp), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(k, style = Type.Mono)
        Text(v, style = Type.FigureSm.copy(color = color))
    }
}

@Composable
fun Gap(h: Int = 12) = Spacer(Modifier.height(h.dp))
