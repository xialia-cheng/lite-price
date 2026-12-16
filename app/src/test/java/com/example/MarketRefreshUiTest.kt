package com.example

import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.click
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipeDown
import androidx.compose.ui.unit.Density
import com.example.data.model.EligibilityStatus
import com.example.data.model.OfferFilterState
import com.example.data.model.OfferSummary
import com.example.data.model.PriceHistoryPoint
import com.example.data.model.PriceHistorySeries
import com.example.data.model.RelaySite
import com.example.data.model.StudentPerk
import com.example.data.repository.FakePriceRepository
import com.example.data.repository.FakeStudentPerkRepository
import com.example.data.repository.PriceRepository
import com.example.data.repository.StudentPerkRepository
import com.example.ui.components.PriceAtlasChart
import com.example.ui.screens.compare.CompareScreen
import com.example.ui.screens.home.HomeHubScreen
import com.example.ui.screens.perks.StudentPerksScreen
import com.example.ui.theme.AppTheme
import com.example.viewmodel.CompareViewModel
import com.example.viewmodel.QuickTabViewModel
import com.example.viewmodel.StudentPerksViewModel
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], qualifiers = "w320dp-h720dp")
class MarketRefreshUiTest {
    @get:Rule val compose = createComposeRule()

    @Test fun localSearchAndCategoryChangesReuseOneSubscription() {
        val demo = FakePriceRepository()
        val seed = runBlocking { demo.observeOffers("", OfferFilterState()).first().first() }
        val rows = listOf(
            seed.copy(spuId = "ai", title = "Chat GPT Pro", category = "AI订阅", deliveryType = "直充", quoteLabel = "AI 归并"),
            seed.copy(spuId = "media", title = "音乐月卡", category = "影音"),
            seed.copy(spuId = "office", title = "WPS 年卡", category = "办公"),
        )
        var calls = 0
        val prices = object : PriceRepository by demo {
            override fun observeOffers(query: String, filter: OfferFilterState): Flow<List<OfferSummary>> {
                calls++
                assertEquals("", query)
                return flowOf(rows)
            }
        }
        val model = CompareViewModel(prices)
        compose.setContent { AppTheme(darkTheme = false) { CompareScreen(model, {}) } }
        compose.onNodeWithText("AI 归并").assertIsDisplayed()
        compose.runOnIdle {
            model.updateSearchQuery("chatgpt")
            assertEquals("ai", model.uiState.value.offers.single().spuId)
            model.selectCategory("影音")
            assertTrue(model.uiState.value.offers.isEmpty())
            model.updateSearchQuery("")
            assertEquals("media", model.uiState.value.offers.single().spuId)
            model.selectCategory("办公")
            assertEquals("office", model.uiState.value.offers.single().spuId)
            model.selectCategory("影音办公")
            assertEquals(2, model.uiState.value.offers.size)
            model.resetAllFilters()
            assertEquals(3, model.uiState.value.offers.size)
        }
        compose.runOnIdle { assertEquals(1, calls) }
    }

    @Test fun pullOnEachScreenRestartsTheRightStreamAndKeepsFilters() {
        var marketPulls = 0
        var perkPulls = 0
        val prices = object : PriceRepository by FakePriceRepository() {
            override suspend fun refreshMarket(): Result<Unit> {
                marketPulls++
                return Result.success(Unit)
            }
        }
        val catalog = FakeStudentPerkRepository()
        val students = object : StudentPerkRepository by catalog {
            override suspend fun refreshStudentPerks(): Result<Unit> {
                perkPulls++
                return Result.success(Unit)
            }

            override fun observeStudentPerks(
                statusFilter: EligibilityStatus?,
                categoryFilter: String,
            ): Flow<List<StudentPerk>> = if (perkPulls == 1) flow { error("模拟离线") }
                else catalog.observeStudentPerks(statusFilter, categoryFilter)
        }
        val compare = CompareViewModel(prices)
        val perks = StudentPerksViewModel(students)
        val screen = mutableIntStateOf(0)
        compare.selectCategory("AI订阅")
        perks.selectCategory("开发工具")
        compose.setContent {
            AppTheme(darkTheme = false) {
                when (screen.intValue) {
                    0 -> HomeHubScreen(emptyList(), {}, { _, _ -> }, {}, {},
                        isRefreshing = compare.uiState.collectAsState().value.isRefreshing,
                        onRefresh = compare::refresh)
                    1 -> CompareScreen(compare, {})
                    else -> StudentPerksScreen(perks)
                }
            }
        }
        fun pull() {
            compose.onRoot().performTouchInput { swipeDown(durationMillis = 300) }
            compose.waitForIdle()
        }
        pull()
        assertEquals(1, marketPulls)
        screen.intValue = 1
        pull()
        assertEquals(2, marketPulls)
        assertFalse(compare.uiState.value.isRefreshing)
        assertEquals("AI订阅", compare.uiState.value.filter.category)
        screen.intValue = 2
        pull()
        assertEquals(1, perkPulls)
        assertEquals("模拟离线", perks.uiState.value.errorMessage)
        assertFalse(perks.uiState.value.isRefreshing)
        pull()
        assertEquals(2, perkPulls)
        assertEquals(2, marketPulls)
        assertFalse(perks.uiState.value.isRefreshing)
        assertEquals(null, perks.uiState.value.errorMessage)
        assertEquals("开发工具", perks.uiState.value.selectedCategory)
        assertTrue(perks.uiState.value.perks.isNotEmpty())
    }

    @Test fun repeatedPullWaitsForSlowRelayAndRecoversACompletedHomeStream() {
        val demo = FakePriceRepository()
        val relay = CompletableDeferred<Unit>()
        var pulls = 0
        var offline = true
        val prices = object : PriceRepository by demo {
            override suspend fun refreshMarket(): Result<Unit> {
                pulls++
                return Result.success(Unit)
            }

            override fun observeOffers(query: String, filter: OfferFilterState): Flow<List<OfferSummary>> =
                if (offline) flow { error("模拟离线") } else demo.observeOffers(query, filter)

            override fun observeRelaySites(onlyFeatured: Boolean): Flow<List<RelaySite>> = flow {
                if (pulls > 0) {
                    relay.await()
                    error("中转暂不可用")
                }
                emit(emptyList())
            }
        }
        val quick = QuickTabViewModel(prices)
        val compare = CompareViewModel(prices)
        compose.runOnIdle {
            assertTrue(quick.uiState.value.membershipOffers.isEmpty())
            assertEquals("模拟离线", compare.uiState.value.errorMessage)
            offline = false
            compare.refresh()
            compare.refresh()
            quick.ensureOffersObserved()
        }
        compose.runOnIdle {
            assertEquals(1, pulls)
            assertTrue(quick.uiState.value.membershipOffers.isNotEmpty())
            assertTrue(compare.uiState.value.offers.isNotEmpty())
            assertTrue(compare.uiState.value.isRefreshing)
            relay.complete(Unit)
        }
        compose.runOnIdle {
            assertFalse(compare.uiState.value.isRefreshing)
            assertEquals("中转暂不可用", compare.uiState.value.relayError)
        }
    }

    @Test fun flatDayAndTwoDaysKeepLabelsOutOfPlotAtLargeFontScale() {
        val days = mutableIntStateOf(1)
        val points = listOf(PriceHistoryPoint("12-14", 23.99, 23.99), PriceHistoryPoint("12-15", 24.0, 25.0))
        compose.setContent {
            CompositionLocalProvider(LocalDensity provides Density(LocalDensity.current.density, 1.5f)) {
                AppTheme(darkTheme = false) {
                    PriceAtlasChart(PriceHistorySeries("1", 1.0 / 30, points.take(days.intValue), false), 1)
                }
            }
        }
        for (count in 1..2) {
            days.intValue = count
            val plot = compose.onNodeWithTag("atlas_plot").assertIsDisplayed()
            val bounds = plot.fetchSemanticsNode().boundsInRoot
            val legend = compose.onNodeWithText("${count}天均价 ", substring = true)
                .assertIsDisplayed().fetchSemanticsNode().boundsInRoot
            assertTrue(legend.bottom <= bounds.top)
            val ticks = (0..3).map { compose.onNodeWithTag("atlas_tick_$it").assertIsDisplayed().fetchSemanticsNode().boundsInRoot }
            assertTrue(ticks.all { it.left > bounds.right && it.width > 0 })
            assertTrue(ticks.zipWithNext().all { (top, bottom) -> top.bottom < bottom.top })
            val first = compose.onNodeWithText("12-14").assertIsDisplayed().fetchSemanticsNode().boundsInRoot
            if (count == 1) assertEquals(bounds.center.x, first.center.x, 1f)
            else assertTrue(first.right < compose.onNodeWithText("12-15").fetchSemanticsNode().boundsInRoot.left)
            plot.performTouchInput { click(center) }
            val tooltip = compose.onNodeWithTag("atlas_tooltip").assertIsDisplayed().fetchSemanticsNode().boundsInRoot
            assertTrue(tooltip.left >= bounds.left && tooltip.right <= bounds.right)
            assertTrue(tooltip.top >= bounds.top && tooltip.bottom <= bounds.bottom)
        }
    }
}
