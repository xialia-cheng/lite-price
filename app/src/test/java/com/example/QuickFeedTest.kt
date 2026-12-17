package com.example

import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import com.example.data.model.OfferFilterState
import com.example.data.model.PriceHistorySeries
import com.example.data.model.RelaySite
import com.example.data.repository.FakePriceRepository
import com.example.data.repository.PriceRepository
import com.example.ui.screens.quick.LowPriceQuickScreen
import com.example.ui.screens.quick.RelayQuickScreen
import com.example.ui.screens.quick.WatchlistQuickScreen
import com.example.ui.theme.AppTheme
import com.example.viewmodel.CompareViewModel
import com.example.viewmodel.QuickFeed
import com.example.viewmodel.QuickTabViewModel
import com.example.viewmodel.RelayQuickFilter
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.emitAll
import kotlinx.coroutines.flow.flow
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], qualifiers = "w360dp-h800dp")
class QuickFeedTest {
    @get:Rule val compose = createComposeRule()

    @Test fun retriesAffectOnlyTheFailedFeedAndKeepOtherErrorsVisible() {
        val demo = FakePriceRepository()
        val calls = QuickFeed.entries.associateWith { 0 }.toMutableMap()
        fun <T> firstFailure(feed: QuickFeed, values: Flow<T>) = flow {
            val attempt = calls.getValue(feed) + 1
            calls[feed] = attempt
            if (attempt == 1) error(feed.name)
            emitAll(values)
        }
        val repo = object : PriceRepository by demo {
            override fun observeFavoritesWithPriceDelta() =
                firstFailure(QuickFeed.WATCHLIST, demo.observeFavoritesWithPriceDelta())
            override fun observeOffers(query: String, filter: OfferFilterState) =
                firstFailure(QuickFeed.OFFERS, demo.observeOffers(query, filter))
            override fun observePriceHistory(spuId: String) =
                firstFailure(QuickFeed.HISTORY, demo.observePriceHistory(spuId))
            override fun observeOfficialPriceBenchmarks() =
                firstFailure(QuickFeed.BENCHMARKS, demo.observeOfficialPriceBenchmarks())
            override fun observePurchasedOrders() =
                firstFailure(QuickFeed.ORDERS, demo.observePurchasedOrders())
            override fun observeSourceLatencies() =
                firstFailure(QuickFeed.SOURCES, demo.observeSourceLatencies())
        }
        val model = QuickTabViewModel(repo)
        model.loadBenchmarks()
        model.loadOrders()
        model.loadSources()
        compose.setContent { AppTheme(darkTheme = false) { WatchlistQuickScreen(model, {}) } }
        compose.onNodeWithText("WATCHLIST").assertIsDisplayed()
        compose.onNodeWithText("暂未关注商品").assertDoesNotExist()
        compose.onNodeWithText("重试").performClick()
        compose.runOnIdle {
            val state = model.uiState.value
            assertNull(state.watchlistError)
            assertEquals("OFFERS", state.offersError)
            assertEquals("BENCHMARKS", state.benchmarksError)
            assertEquals("ORDERS", state.ordersError)
            assertEquals("SOURCES", state.sourcesError)
            assertEquals(1, calls.getValue(QuickFeed.OFFERS))
            assertEquals(0, calls.getValue(QuickFeed.HISTORY))
            model.retry(QuickFeed.OFFERS)
        }
        compose.runOnIdle {
            assertNull(model.uiState.value.offersError)
            assertEquals("HISTORY", model.uiState.value.historyError)
            assertEquals(2, calls.getValue(QuickFeed.WATCHLIST))
        }
        listOf(QuickFeed.HISTORY, QuickFeed.ORDERS, QuickFeed.BENCHMARKS, QuickFeed.SOURCES).forEach { feed ->
            val before = calls.toMap()
            compose.runOnIdle { model.retry(feed) }
            compose.runOnIdle { assertEquals(before + (feed to 2), calls) }
        }
        compose.runOnIdle {
            val state = model.uiState.value
            assertNull(state.historyError)
            assertNull(state.benchmarksError)
            assertNull(state.ordersError)
            assertNull(state.sourcesError)
        }
    }

    @Test fun atlasRetriesJustHistoryAndDoesNotShowAFalseEmptyState() {
        var history = 0
        var offers = 0
        val demo = FakePriceRepository()
        val repo = object : PriceRepository by demo {
            override fun observeOffers(query: String, filter: OfferFilterState) = flow {
                offers++
                emitAll(demo.observeOffers(query, filter))
            }
            override fun observePriceHistory(spuId: String): Flow<PriceHistorySeries?> = flow {
                if (++history == 1) error("图谱离线")
                emitAll(demo.observePriceHistory(spuId))
            }
        }
        val model = QuickTabViewModel(repo)
        compose.setContent { AppTheme(darkTheme = false) { LowPriceQuickScreen(model, {}) } }
        compose.onNodeWithText("图谱离线").assertIsDisplayed()
        compose.onNodeWithText("暂无数据").assertDoesNotExist()
        compose.onNodeWithText("重试").performClick()
        compose.runOnIdle {
            assertNull(model.uiState.value.historyError)
            assertEquals(2, history)
            assertEquals(1, offers)
        }
    }

    @Test fun relayErrorTakesPrecedenceOverEmptyStateAndCanRetry() {
        var attempts = 0
        val prices = object : PriceRepository by FakePriceRepository() {
            override suspend fun refreshMarket() = Result.success(Unit)
            override fun observeRelaySites(onlyFeatured: Boolean): Flow<List<RelaySite>> = flow {
                if (++attempts == 1) error("倍率榜离线")
                emit(emptyList())
            }
        }
        val model = CompareViewModel(prices)
        compose.setContent { AppTheme(darkTheme = false) { RelayQuickScreen(model) } }
        compose.onNodeWithText("倍率榜离线").assertIsDisplayed()
        compose.onNodeWithText("暂无符合条件的中转站").assertDoesNotExist()
        compose.onNodeWithText("重试").performClick()
        compose.onNodeWithText("倍率榜离线").assertDoesNotExist()
        compose.runOnIdle {
            assertEquals(2, attempts)
            assertNull(model.uiState.value.relayError)
        }
    }

    @Test fun categoryIsNarrowedOnlyForQuoteFiltersAndHomeResetsBothTabs() {
        val demo = FakePriceRepository()
        val filters = mutableListOf<OfferFilterState>()
        val prices = object : PriceRepository by demo {
            override fun observeOffers(query: String, filter: OfferFilterState) =
                demo.observeOffers(query, filter).also { filters.add(filter) }
        }
        val model = CompareViewModel(prices)
        compose.runOnIdle {
            model.selectCategory("网盘")
            model.updateSearchQuery("不会命中")
            model.toggleFavoritesOnly()
            model.toggleFilterDrawer()
        }
        compose.runOnIdle { assertEquals(listOf(OfferFilterState()), filters) }
        for (filter in listOf(
            OfferFilterState(category = "AI 订阅", deliveryType = "直充"),
            OfferFilterState(category = "网盘会员", onlyVerified24h = true),
            OfferFilterState(category = "办公", minWarrantyDays = 3),
            OfferFilterState(category = "生活", maxBudget = 100.0),
        )) {
            compose.runOnIdle { model.updateFilter(filter) }
            compose.runOnIdle { assertEquals(filter, filters.last()) }
        }
        compose.runOnIdle {
            model.updateRelaySearchQuery("不会命中")
            model.selectRelayQuickFilter(RelayQuickFilter.MOST_MODELS)
            model.openRelayTabFromHome()
            val relay = model.uiState.value
            assertEquals(1, relay.selectedTabIndex)
            assertEquals("", relay.relaySearchQuery)
            assertEquals(RelayQuickFilter.ALL, relay.relayQuickFilter)
            assertTrue(relay.relaySites.isNotEmpty())
            model.selectTab(0)
            model.toggleFilterDrawer()
            model.openCategoryFromHome("AI订阅")
        }
        compose.runOnIdle {
            val state = model.uiState.value
            assertEquals(0, state.selectedTabIndex)
            assertEquals("", state.searchQuery)
            assertFalse(state.favoritesOnly)
            assertFalse(state.isFilterDrawerExpanded)
            assertEquals(OfferFilterState(category = "AI订阅"), state.filter)
            assertEquals(OfferFilterState(), filters.last())
            assertTrue(state.offers.isNotEmpty() && state.offers.all { it.category == "AI订阅" })
        }
    }
}
