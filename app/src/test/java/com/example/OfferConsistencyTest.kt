package com.example

import com.example.data.model.OfferFilterState
import com.example.data.model.OfferSortMode
import com.example.data.model.RiskLevel
import com.example.data.model.isNear30dLow
import com.example.data.repository.FakePriceRepository
import com.example.data.repository.FakeStudentPerkRepository
import com.example.data.repository.filteredSummary
import com.example.viewmodel.matching
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test

class OfferConsistencyTest {
    private val repo = FakePriceRepository()
    private val id = "spu-chatgpt-plus-1m"

    private suspend fun offers(filter: OfferFilterState = OfferFilterState()) =
        repo.observeOffers("", filter).first()

    @Test fun agentPriceUsesOnlyMatchingInStockQuotes() = runBlocking {
        val filter = OfferFilterState(deliveryType = "独享代充")
        val result = offers(filter).single { it.spuId == id }
        assertEquals(149.90, result.lowestInStockPrice, 0.00001)
        assertEquals(149.90, result.medianPrice, 0.00001)
        assertEquals(4.87 * 149.90 / 146.00, result.dailyEquivalentPrice, 0.00001)
        assertEquals(1, result.inStockChannelCount)
        assertFalse(offers(filter.copy(maxBudget = 149.89)).any { it.spuId == id })
        assertTrue(offers(filter.copy(maxBudget = 149.90)).any { it.spuId == id })
        assertEquals(146.0, repo.observeOfferDetail(id).first()!!.summary.lowestInStockPrice, 0.0)
    }

    @Test fun outOfStockCardOnlyProvidesFallbackWhenAllowed() = runBlocking {
        val filter = OfferFilterState(deliveryType = "官方卡密")
        val result = offers(filter).single { it.spuId == id }
        assertEquals(0, result.inStockChannelCount)
        assertEquals(162.0, result.lowestInStockPrice, 0.0)
        assertEquals(162.0, result.medianPrice, 0.0)
        assertFalse(offers(filter.copy(onlyInStock = true)).any { it.spuId == id })
    }

    @Test fun warrantyAndDeliveryMustMatchOneQuote() = runBlocking {
        val detail = requireNotNull(repo.observeOfferDetail(id).first())
        val mixed = detail.copy(quotes = listOf(detail.quotes[0], detail.quotes[1].copy(warrantyDays = 7)))
        val filter = OfferFilterState(deliveryType = "代充", minWarrantyDays = 8)
        assertNull(mixed.filteredSummary(filter))
        assertNotNull(mixed.filteredSummary(filter.copy(minWarrantyDays = 7)))
        assertEquals("spu-chatgpt-carpool-7d", offers(OfferFilterState(deliveryType = "车位")).single().spuId)
    }

    @Test fun commercialQuotesRemainVisibleOnlyInDetail() = runBlocking {
        val direct = offers(OfferFilterState(deliveryType = "官方直充"))
        assertEquals(1, direct.single { it.spuId == id }.inStockChannelCount)
        assertFalse(direct.any { it.spuId == "spu-cursor-pro-1m" })
        val detail = requireNotNull(repo.observeOfferDetail(id).first())
        assertTrue(detail.quotes.any { it.selfOperated })
        val cheap = detail.quotes.first().copy(totalPrice = 1.0)
        val withAds = detail.copy(quotes = detail.quotes + cheap.copy(sponsored = true) + cheap.copy(selfOperated = true))
        val result = requireNotNull(withAds.filteredSummary(OfferFilterState()))
        assertEquals(2, result.inStockChannelCount)
        assertEquals(146.0, result.lowestInStockPrice, 0.0)
        assertEquals(4.87, result.dailyEquivalentPrice, 0.0)
        assertEquals(147.95, result.medianPrice, 0.00001)
    }

    @Test fun oddMedianAndZeroBaselineAreSafe() = runBlocking {
        val detail = requireNotNull(repo.observeOfferDetail(id).first())
        val synthetic = detail.copy(
            summary = detail.summary.copy(lowestInStockPrice = 0.0),
            quotes = listOf(130.0, 99.0, 110.0).map { detail.quotes.first().copy(totalPrice = it) },
        )
        val result = requireNotNull(synthetic.filteredSummary(OfferFilterState()))
        assertEquals(110.0, result.medianPrice, 0.0)
        assertEquals(0.0, result.dailyEquivalentPrice, 0.0)
    }

    @Test fun sortUsesFilteredPricesAndRefreshKeepsFilterIsolated() = runBlocking {
        val filter = OfferFilterState(deliveryType = "官方卡密", sortMode = OfferSortMode.LOWEST_TOTAL_PRICE)
        assertEquals(listOf(124.5, 145.0, 162.0, 182.0), offers(filter).map { it.lowestInStockPrice })
        val daily = offers(filter.copy(sortMode = OfferSortMode.LOWEST_DAILY_PRICE))
        assertEquals(listOf(124.5, 145.0, 182.0, 162.0), daily.map { it.lowestInStockPrice })
        repo.refreshFavoritesSnapshot().getOrThrow()
        assertEquals(144.80, offers().single { it.spuId == id }.lowestInStockPrice, 0.00001)
        assertEquals(162.0, offers(filter).single { it.spuId == id }.lowestInStockPrice, 0.0)
    }

    @Test fun nearLowIncludesBoundaryAndExcludesRiskyOffers() = runBlocking {
        val base = offers().single { it.spuId == id }.copy(history30dLowPrice = 100.0, lowestInStockPrice = 105.0)
        assertTrue(base.isNear30dLow)
        assertFalse(base.copy(inStockChannelCount = 1).isNear30dLow)
        assertFalse(base.copy(inStockChannelCount = 0).isNear30dLow)
        assertFalse(base.copy(lowestInStockPrice = 105.01).isNear30dLow)
        assertFalse(base.copy(isNonStandard = true).isNear30dLow)
        assertFalse(base.copy(specBadge = "拼车体验").isNear30dLow)
        assertFalse(base.copy(specBadge = "短质保").isNear30dLow)
        assertFalse(base.copy(riskLevel = RiskLevel.MEDIUM).isNear30dLow)
    }

    @Test fun defaultFeedPrioritizesCoreCategoriesWithoutOverridingAnExplicitSort() = runBlocking {
        val seed = offers().first()
        val categories = listOf("域名", "影音", "游戏", "网盘会员", "AI订阅", "云算力", "办公", "会员订阅", "网盘", "影音")
        val rows = categories.mapIndexed { index, category ->
            seed.copy(spuId = "$index", category = category, lowestInStockPrice = index.toDouble())
        }
        assertEquals(
            listOf("1", "3", "4", "6", "7", "8", "9", "0", "2", "5"),
            rows.matching(OfferFilterState(), "").map { it.spuId },
        )
        for (mode in listOf(OfferSortMode.LOWEST_TOTAL_PRICE, OfferSortMode.LOWEST_DAILY_PRICE)) {
            assertEquals(rows, rows.matching(OfferFilterState(sortMode = mode), ""))
        }
        assertEquals(listOf(rows[1], rows[6], rows[9]), rows.matching(OfferFilterState(category = "影音办公"), ""))
        assertEquals(listOf(rows[3], rows[8]), rows.matching(OfferFilterState(category = "网盘"), ""))
    }

    @Test fun catalogCountTracksWholeDataset() = runBlocking {
        val perks = FakeStudentPerkRepository()
        val all = perks.observeStudentPerks(null, "全部").first()
        assertEquals(8, all.size)
        assertEquals(all.size, perks.totalCatalogCount)
        assertTrue(perks.observeStudentPerks(null, "开发工具").first().size < perks.totalCatalogCount)
        assertEquals(8, perks.totalCatalogCount)
    }
}
