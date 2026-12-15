package com.example

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CompareArrows
import androidx.compose.material.icons.rounded.Home
import androidx.compose.material.icons.rounded.Person
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.click
import androidx.compose.ui.test.hasScrollToIndexAction
import androidx.compose.ui.test.hasTestTag
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performScrollToNode
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipeLeft
import androidx.compose.ui.test.swipeUp
import androidx.compose.ui.unit.dp
import com.example.data.model.EligibilityStatus
import com.example.data.model.OfferFilterState
import com.example.data.repository.FakePriceRepository
import com.example.data.repository.FakeStudentPerkRepository
import com.example.data.repository.PriceRepository
import com.example.ui.screens.compare.PriceCardItem
import kotlinx.coroutines.flow.MutableStateFlow
import com.example.ui.components.AmbientBackground
import com.example.ui.components.BottomNavTab
import com.example.ui.components.BrandBadge
import com.example.ui.components.FloatingGlassDock
import com.example.ui.components.GoogleBlue
import com.example.ui.components.GoogleGreen
import com.example.ui.components.GoogleRed
import com.example.ui.components.GoogleYellow
import com.example.ui.components.PriceAtlasChart
import com.example.ui.components.ambientOrbSpecs
import com.example.ui.screens.detail.OfferDetailScreen
import com.example.ui.screens.home.HomeHubScreen
import com.example.ui.screens.perks.StudentPerksScreen
import com.example.ui.screens.quick.LowPriceQuickScreen
import com.example.ui.theme.Accent
import com.example.ui.theme.AppTheme
import com.example.viewmodel.OfferDetailViewModel
import com.example.viewmodel.QuickTabViewModel
import com.example.viewmodel.StudentPerksViewModel
import dev.chrisbanes.haze.HazeState
import dev.chrisbanes.haze.hazeSource
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], qualifiers = "w320dp-h720dp")
class ExpressiveUiTest {
    @get:Rule val compose = createComposeRule()

    @Test fun compactTwoColumnTilesAndLastCategoryAreReachable() {
        val dark = mutableStateOf(false)
        compose.setContent {
            AppTheme(darkTheme = dark.value) {
                HomeHubScreen(emptyList(), {}, { _, _ -> }, {}, {})
            }
        }
        fun checkRow(first: String, second: String, min: Int, max: Int): Float {
            val left = compose.onNodeWithTag("home_feature_$first").fetchSemanticsNode().boundsInRoot
            val right = compose.onNodeWithTag("home_feature_$second").fetchSemanticsNode().boundsInRoot
            assertEquals(left.width, right.width, 1f)
            assertEquals(left.height, right.height, 1f)
            assertEquals(left.top, right.top, 1f)
            assertTrue(right.left > left.right)
            with(compose.density) {
                assertTrue(left.height in min.dp.toPx()..max.dp.toPx())
            }
            return left.height
        }
        val hero = checkRow("MEMBERSHIP", "LOW_PRICE", 136, 168)
        val compact = checkRow("WATCHLIST", "RELAY", 86, 120)
        assertTrue(hero > compact)
        compose.onNodeWithTag("home_feature_ORDERS").assertIsDisplayed()
        compose.onNodeWithTag("home_feature_LATENCY").assertIsDisplayed()

        dark.value = true
        val last = "home_category_OFFICIAL_MSRP"
        compose.onNode(hasScrollToIndexAction()).performScrollToNode(hasTestTag(last))
        compose.onNodeWithTag(last).assertIsDisplayed()
    }

    @Test fun badgesLoadWithReadableMonochromeContrastInBothThemes() {
        val dark = mutableStateOf(false)
        val allBrandDrawables = listOf(
            R.drawable.ic_brand_alibabacloud,
            R.drawable.ic_brand_anthropic,
            R.drawable.ic_brand_applemusic,
            R.drawable.ic_brand_azure_color,
            R.drawable.ic_brand_baidu,
            R.drawable.ic_brand_claude_color,
            R.drawable.ic_brand_cursor,
            R.drawable.ic_brand_deepseek_color,
            R.drawable.ic_brand_figma,
            R.drawable.ic_brand_gemini_color,
            R.drawable.ic_brand_github,
            R.drawable.ic_brand_githubcopilot,
            R.drawable.ic_brand_google,
            R.drawable.ic_brand_jetbrains,
            R.drawable.ic_brand_netflix,
            R.drawable.ic_brand_notion,
            R.drawable.ic_brand_openai,
            R.drawable.ic_brand_wps,
            R.drawable.ic_brand_youtube,
        )
        compose.setContent {
            AppTheme(darkTheme = dark.value) {
                val scheme = MaterialTheme.colorScheme
                val a = scheme.onSurface.luminance()
                val b = scheme.surfaceContainerHigh.luminance()
                assertTrue((maxOf(a, b) + 0.05f) / (minOf(a, b) + 0.05f) >= 4.5f)
                Column {
                    listOf(
                        "ChatGPT Plus", "Claude Pro", "Cursor Pro", "百度网盘", "GitHub",
                        "JetBrains", "Notion Plus", "Microsoft Azure", "Apple Music",
                        "Figma", "阿里云", "WPS 超级会员 Pro", "夸克网盘",
                    ).forEach { BrandBadge(it) }
                    allBrandDrawables.forEach { resId ->
                        Icon(painterResource(resId), contentDescription = null, tint = Color.Unspecified)
                    }
                }
            }
        }
        compose.waitForIdle()
        dark.value = true
        compose.waitForIdle()
    }

    @Test fun studentFilterRowsAlignAndClipAtHorizontalPadding() {
        val model = StudentPerksViewModel(FakeStudentPerkRepository())
        compose.setContent { AppTheme(darkTheme = false) { StudentPerksScreen(model) } }
        val expectedMargin = with(compose.density) { 16.dp.toPx() }
        val row1Left = compose.onNodeWithTag("perk_status_全部条件").fetchSemanticsNode().boundsInRoot.left
        val row2Left = compose.onNodeWithTag("perk_category_全部品类").fetchSemanticsNode().boundsInRoot.left
        val cardLeft = compose.onNodeWithTag("perk_card_perk-github-pack").fetchSemanticsNode().boundsInRoot.left
        assertEquals(expectedMargin, row1Left, 2f)
        assertEquals(expectedMargin, row2Left, 2f)
        assertEquals(expectedMargin, cardLeft, 2f)

        compose.onNodeWithTag("perk_category_影音娱乐").performScrollTo().assertIsDisplayed()
        val lastChipLeft = compose.onNodeWithTag("perk_category_影音娱乐").fetchSemanticsNode().boundsInRoot.left
        assertTrue("Scrolled chip left $lastChipLeft breached 16dp margin $expectedMargin", lastChipLeft >= expectedMargin - 1f)
    }

    @Test fun eligibilityLabelsKeepOriginalFilters() {
        val model = StudentPerksViewModel(FakeStudentPerkRepository())
        compose.setContent { AppTheme(darkTheme = true) { StudentPerksScreen(model) } }
        compose.onNodeWithTag("perk_status_待补材料").performScrollTo().performClick()
        compose.runOnIdle { assertEquals(EligibilityStatus.ONE_STEP_AWAY, model.uiState.value.selectedStatus) }
        compose.onNodeWithTag("perk_status_暂不符合").performScrollTo().performClick()
        compose.runOnIdle { assertEquals(EligibilityStatus.NOT_ELIGIBLE, model.uiState.value.selectedStatus) }
    }

    @Test fun homeTileSurfacesMaintainWcagContrastInBothThemes() {
        val dark = mutableStateOf(false)
        val verifiedThemes = mutableSetOf<Boolean>()
        compose.setContent {
            AppTheme(darkTheme = dark.value) {
                val scheme = MaterialTheme.colorScheme
                val expectedBg = if (dark.value) Color(0xFF0B0D11) else Color(0xFFF8F9FA)
                val expectedTile = if (dark.value) Color(0xFF161A22) else Color(0xFFFFFFFF)
                assertEquals(expectedBg, scheme.background)
                assertEquals(expectedTile, scheme.surfaceContainerLowest)
                assertEquals(1f, scheme.surfaceContainerLowest.alpha, 0.001f)
                val bgLum = scheme.surfaceContainerLowest.luminance()
                val primaryContrast = (maxOf(bgLum, scheme.onSurface.luminance()) + 0.05f) /
                    (minOf(bgLum, scheme.onSurface.luminance()) + 0.05f)
                val secondaryContrast = (maxOf(bgLum, scheme.onSurfaceVariant.luminance()) + 0.05f) /
                    (minOf(bgLum, scheme.onSurfaceVariant.luminance()) + 0.05f)
                assertTrue("Tile primary contrast $primaryContrast < 4.5 (dark=${dark.value})", primaryContrast >= 4.5f)
                assertTrue("Tile secondary contrast $secondaryContrast < 4.5 (dark=${dark.value})", secondaryContrast >= 4.5f)
                verifiedThemes.add(dark.value)
            }
        }
        compose.waitForIdle()
        dark.value = true
        compose.waitForIdle()
        assertEquals(setOf(false, true), verifiedThemes)
    }

    @Test fun floatingGlassDockRendersAndClicksWithNullAndLiveHazeState() {
        val dark = mutableStateOf(false)
        val useHaze = mutableStateOf(false)
        val selectedRoute = mutableStateOf("tab_home")
        val tabs = listOf(
            BottomNavTab("tab_home", "主页", Icons.Rounded.Home, "dock_home", Accent.BLUE, isFixed = true),
            BottomNavTab("tab_compare", "比价", Icons.Rounded.CompareArrows, "dock_compare", Accent.RED, isFixed = true),
            BottomNavTab("tab_profile", "我的", Icons.Rounded.Person, "dock_profile", Accent.GREEN, isFixed = true),
        )
        compose.setContent {
            AppTheme(darkTheme = dark.value) {
                val hazeState = remember { HazeState() }
                Box(modifier = Modifier.fillMaxSize()) {
                    AmbientBackground("tab_home", Accent.BLUE)
                    Box(
                        modifier = Modifier
                            .fillMaxSize()
                            .hazeSource(state = hazeState),
                    ) {
                        Text("底层文字内容", modifier = Modifier.align(Alignment.BottomCenter))
                    }
                    FloatingGlassDock(
                        allCandidateTabs = tabs,
                        enabledRoutes = setOf("tab_home", "tab_compare", "tab_profile"),
                        currentRoute = selectedRoute.value,
                        onSelectTab = { selectedRoute.value = it.route },
                        hazeState = if (useHaze.value) hazeState else null,
                        modifier = Modifier.align(Alignment.BottomCenter),
                    )
                }
            }
        }
        compose.onNodeWithTag("dock_compare").assertIsDisplayed().performClick()
        compose.runOnIdle { assertEquals("tab_compare", selectedRoute.value) }

        useHaze.value = true
        compose.onNodeWithTag("dock_profile").assertIsDisplayed().performClick()
        compose.runOnIdle { assertEquals("tab_profile", selectedRoute.value) }

        dark.value = true
        compose.onNodeWithTag("dock_home").assertIsDisplayed().performClick()
        compose.runOnIdle { assertEquals("tab_home", selectedRoute.value) }
    }

    @Test fun ambientBackgroundUsesRestrainedOrbsAndDropsWarmColorsInDarkMode() {
        val lightSpecs = ambientOrbSpecs(isDark = false)
        assertEquals(4, lightSpecs.size)
        assertEquals(setOf(GoogleBlue, GoogleGreen, GoogleRed, GoogleYellow), lightSpecs.map { it.color }.toSet())
        assertEquals(0.13f, lightSpecs.first { it.color == GoogleBlue }.alpha, 0.001f)
        assertEquals(0.13f, lightSpecs.first { it.color == GoogleGreen }.alpha, 0.001f)
        assertEquals(0.10f, lightSpecs.first { it.color == GoogleRed }.alpha, 0.001f)
        assertEquals(0.09f, lightSpecs.first { it.color == GoogleYellow }.alpha, 0.001f)

        val darkSpecs = ambientOrbSpecs(isDark = true)
        assertEquals(2, darkSpecs.size)
        assertEquals(setOf(GoogleBlue, GoogleGreen), darkSpecs.map { it.color }.toSet())
        assertTrue(darkSpecs.none { it.color == GoogleYellow || it.color == GoogleRed })
        assertEquals(0.11f, darkSpecs.first { it.color == GoogleBlue }.alpha, 0.001f)
        assertEquals(0.08f, darkSpecs.first { it.color == GoogleGreen }.alpha, 0.001f)

        val dark = mutableStateOf(false)
        compose.setContent {
            AppTheme(darkTheme = dark.value) {
                AmbientBackground("tab_home", Accent.BLUE)
            }
        }
        compose.waitForIdle()
        dark.value = true
        compose.waitForIdle()
    }

    @Test fun cardAndLowPriceSelectionShareFivePercentCutoff() {
        val repo = FakePriceRepository()
        val base = runBlocking { repo.observeOffers("", OfferFilterState()).first().first() }
        val offers = MutableStateFlow(listOf(base.copy(history30dLowPrice = 100.0, lowestInStockPrice = 105.0)))
        val model = QuickTabViewModel(object : PriceRepository by repo {
            override fun observeOffers(query: String, filter: OfferFilterState) = offers
        })
        compose.setContent {
            AppTheme(darkTheme = false) {
                model.uiState.collectAsState().value.membershipOffers.firstOrNull()?.let {
                    PriceCardItem(it, {}, {})
                }
            }
        }
        compose.onNodeWithText("接近30天低价").assertIsDisplayed()
        compose.runOnIdle { assertEquals(offers.value, model.uiState.value.lowPriceOffers) }
        offers.value = listOf(offers.value.single().copy(lowestInStockPrice = 105.01))
        compose.waitForIdle()
        compose.onNodeWithText("接近30天低价").assertDoesNotExist()
        compose.runOnIdle { assertTrue(model.uiState.value.lowPriceOffers.isEmpty()) }
    }

    @Test fun historyMatchesEveryAvailableOffer() = runBlocking {
        val repo = FakePriceRepository()
        val offers = repo.observeOffers("", OfferFilterState(onlyInStock = true)).first()
        assertTrue(offers.isNotEmpty())
        for (offer in offers) {
            val history = requireNotNull(repo.observePriceHistory(offer.spuId).first())
            assertEquals(history, repo.observePriceHistory(offer.spuId).first())
            assertEquals(90, history.points90d.distinctBy { it.dateLabel }.size)
            assertEquals(history.points90d, history.slice(null, false))
            assertEquals(7, history.slice(7, true).size)
            assertEquals(requireNotNull(offer.history30dLowPrice), history.slice(30, false).minOf { it.minPrice }, 0.001)
            assertEquals(offer.lowestInStockPrice, history.points90d.last().minPrice, 0.001)
            assertEquals(offer.dailyEquivalentPrice, history.slice(7, true).last().minPrice, 0.001)
            assertEquals(history.points90d.last().avgPrice * requireNotNull(history.dailyRatio),
                history.slice(30, true).last().avgPrice, 0.001)
        }
        assertEquals(null, repo.observePriceHistory("missing").first())
    }

    @Test fun atlasSwitchesRangeUnitsAndInspectsPoints() {
        val history = runBlocking {
            requireNotNull(FakePriceRepository().observePriceHistory("spu-chatgpt-plus-1m").first())
        }
        compose.setContent { AppTheme(darkTheme = false) { PriceAtlasChart(history, 2) } }
        compose.onAllNodesWithText("30天史低")[0].assertIsDisplayed()
        compose.onNodeWithText("¥146.00").assertIsDisplayed()
        compose.onNodeWithText("7天").performClick()
        compose.onAllNodesWithText("7天史低")[0].assertIsDisplayed()
        compose.onNodeWithText("折合日均").performClick()
        compose.onNodeWithText("¥4.87").assertIsDisplayed()
        val plot = compose.onNodeWithTag("atlas_plot")
        plot.performTouchInput { click(center) }
        compose.onNodeWithText("12-10 ", substring = true).assertIsDisplayed()
        plot.performTouchInput { swipeLeft() }
        compose.onNodeWithText("12-07 ", substring = true).assertIsDisplayed()
        compose.onNodeWithText("90天").performClick()
        compose.onAllNodesWithText("90天史低")[0].assertIsDisplayed()
        compose.onNodeWithText("全部").performClick()
        compose.onAllNodesWithText("90天史低")[0].assertIsDisplayed()
    }

    @Test fun lowPriceScreenChangesProductInDarkMode() {
        val model = QuickTabViewModel(FakePriceRepository())
        compose.setContent { AppTheme(darkTheme = true) { LowPriceQuickScreen(model, {}) } }
        compose.onNodeWithTag("atlas_product_spu-claude-pro-1m").performScrollTo().performClick()
        compose.onNodeWithText("¥155.00").assertIsDisplayed()
        compose.onNodeWithTag("atlas_plot").assertIsDisplayed()
    }

    @Test fun detailChartAllowsVerticalListScrolling() {
        val model = OfferDetailViewModel("spu-chatgpt-plus-1m", FakePriceRepository())
        compose.setContent { AppTheme(darkTheme = false) { OfferDetailScreen(model, onBack = {}) } }
        val list = compose.onNode(hasScrollToIndexAction())
        list.performScrollToNode(hasTestTag("atlas_plot"))
        val plot = compose.onNodeWithTag("atlas_plot")
        val before = plot.fetchSemanticsNode().boundsInRoot.top
        plot.performTouchInput { swipeUp(durationMillis = 600) }
        compose.waitForIdle()
        assertTrue(plot.fetchSemanticsNode().boundsInRoot.top < before)
        compose.onNodeWithTag("atlas_tooltip").assertDoesNotExist()
    }
}
