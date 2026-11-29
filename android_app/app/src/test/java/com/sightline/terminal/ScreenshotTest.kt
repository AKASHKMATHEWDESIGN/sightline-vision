package com.sightline.terminal

import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.onNodeWithText
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.github.takahirom.roborazzi.captureRoboImage
import com.sightline.terminal.di.AppContainer
import com.sightline.terminal.ui.nav.AppRoot
import com.sightline.terminal.ui.theme.SightlineTheme
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/**
 * Renders the real app (real Retrofit/OkHttp → real FastAPI backend → Room cache) inside
 * Robolectric's native graphics pipeline and saves PNGs to app/build/screens/.
 * Start the backend first:  uvicorn backend.api.main:app --port 8000
 * (The WebView chart is not rasterised by Robolectric; it is verified separately in Chromium.)
 */
@RunWith(AndroidJUnit4::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [34], qualifiers = "w411dp-h1500dp-xxhdpi")
class ScreenshotTest {
    @get:Rule val rule = createAndroidComposeRule<androidx.activity.ComponentActivity>()

    private fun container(): AppContainer =
        AppContainer(ApplicationProvider.getApplicationContext()).also {
            // "published" = render from the static JSON the app uses by default; otherwise a live backend URL
            val src = System.getProperty("sightline.test.api") ?: "published"
            it.setLiveUrl(if (src == "published") "" else src)
        }

    /** Infinite animations (shimmer, Lottie, live dot) never go idle: drive the clock by hand. */
    private fun pumpUntil(timeoutMs: Long = 45_000, cond: () -> Boolean) {
        rule.mainClock.autoAdvance = false
        val end = System.currentTimeMillis() + timeoutMs
        while (System.currentTimeMillis() < end) {
            rule.mainClock.advanceTimeBy(64)
            org.robolectric.shadows.ShadowLooper.idleMainLooper()   // run Dispatchers.Main continuations
            Thread.sleep(40)
            if (runCatching(cond).getOrDefault(false)) break
        }
        repeat(80) { rule.mainClock.advanceTimeBy(50); org.robolectric.shadows.ShadowLooper.idleMainLooper(); Thread.sleep(5) }   // let springs/entrances settle
    }

    private fun has(text: String) = rule.onAllNodesWithText(text, substring = true).fetchSemanticsNodes().isNotEmpty()

    private fun open(tab: String?, readyText: String, file: String) {
        rule.setContent { SightlineTheme { AppRoot(container()) } }
        if (tab != null) {
            pumpUntil(5_000) { has(tab) }
            rule.onNodeWithText(tab).performClick()
        }
        pumpUntil { has(readyText) }
        rule.onRoot().captureRoboImage("build/screens/$file.png")
    }

    @Test fun advisorDashboard() = open(null, "evidence coverage", "1_advisor_dashboard")
    @Test fun proTerminal() = open("Terminal", "Held-out MAPE", "2_terminal")
    @Test fun tradeHub() = open("Trade", "TOP IMPORTERS", "3_trade_hub")
    @Test fun earthRadar() = open("Radar", "USGS SEISMIC", "4_earth_radar")
}
