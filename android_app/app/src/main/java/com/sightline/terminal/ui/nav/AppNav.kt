package com.sightline.terminal.ui.nav

import androidx.compose.animation.AnimatedVisibilityScope
import androidx.compose.animation.SharedTransitionLayout
import androidx.compose.animation.SharedTransitionScope
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CandlestickChart
import androidx.compose.material.icons.rounded.Language
import androidx.compose.material.icons.rounded.Radar
import androidx.compose.material.icons.rounded.Speed
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.dp
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import com.sightline.terminal.di.AppContainer
import com.sightline.terminal.ui.dashboard.DashboardScreen
import com.sightline.terminal.ui.radar.RadarScreen
import com.sightline.terminal.ui.terminal.TerminalScreen
import com.sightline.terminal.ui.theme.Palette
import com.sightline.terminal.ui.trade.TradeHubScreen

/** Scopes required by Modifier.sharedElement, handed down to screens that take part in hero transitions. */
data class HeroScopes(val shared: SharedTransitionScope, val anim: AnimatedVisibilityScope)

val LocalContainer = compositionLocalOf<AppContainer> { error("no container") }

private data class Tab(val route: String, val label: String, val icon: ImageVector)
private val tabs = listOf(
    Tab("dashboard", "Advisor", Icons.Rounded.Speed),
    Tab("terminal?series=KC", "Terminal", Icons.Rounded.CandlestickChart),
    Tab("trade", "Trade", Icons.Rounded.Language),
    Tab("radar", "Radar", Icons.Rounded.Radar),
)

@Composable
fun AppRoot(container: AppContainer) {
    val nav = rememberNavController()
    val entry by nav.currentBackStackEntryAsState()
    val route = entry?.destination?.route.orEmpty()
    androidx.compose.runtime.CompositionLocalProvider(LocalContainer provides container) {
        Scaffold(
            containerColor = Palette.Obsidian,
            bottomBar = {
                NavigationBar(containerColor = Palette.Glass, tonalElevation = 0.dp) {
                    tabs.forEach { t ->
                        val selected = route.substringBefore("?") == t.route.substringBefore("?")
                        NavigationBarItem(
                            selected = selected,
                            onClick = {
                                nav.navigate(t.route) {
                                    popUpTo(nav.graph.findStartDestination().id) { saveState = true }
                                    launchSingleTop = true; restoreState = true
                                }
                            },
                            icon = { Icon(t.icon, t.label) },
                            label = { Text(t.label) },
                            colors = NavigationBarItemDefaults.colors(
                                selectedIconColor = Palette.Emerald, selectedTextColor = Palette.Emerald,
                                indicatorColor = Palette.Emerald.copy(alpha = 0.12f),
                                unselectedIconColor = Palette.SlateDim, unselectedTextColor = Palette.SlateDim,
                            ),
                        )
                    }
                }
            },
        ) { pad ->
            Box(Modifier.fillMaxSize().background(Palette.Obsidian).padding(pad)) {
                SharedTransitionLayout {
                    NavHost(
                        nav, startDestination = "dashboard",
                        enterTransition = { fadeIn(tween(260)) }, exitTransition = { fadeOut(tween(180)) },
                    ) {
                        composable("dashboard") {
                            DashboardScreen(HeroScopes(this@SharedTransitionLayout, this)) { id ->
                                nav.navigate("terminal?series=${android.net.Uri.encode(id)}")
                            }
                        }
                        composable(
                            "terminal?series={series}",
                            arguments = listOf(navArgument("series") { type = NavType.StringType; defaultValue = "KC" }),
                        ) { e ->
                            TerminalScreen(HeroScopes(this@SharedTransitionLayout, this), e.arguments?.getString("series") ?: "KC")
                        }
                        composable("trade") { TradeHubScreen() }
                        composable("radar") { RadarScreen() }
                    }
                }
            }
        }
    }
}

