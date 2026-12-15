package com.example.data.repository

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ReferenceFeedsTest {
    private val origin = "https://prices.example.org"
    private fun repository(block: (String) -> ApiResponse): MarketRepository {
        val api = LiteApi(origin, ApiTransport { request ->
            assertEquals("GET", request.method)
            assertEquals("Bearer test", request.headers["Authorization"])
            block(request.url.removePrefix(origin))
        }, "test")
        return MarketRepository(MutableStateFlow(ServerScope(origin, RemoteMarket(api) { 1_800_000_000L })))
    }

    @Test fun lifeDealsOnlyLinkToDiscussionPagesAndOfflineDoesNotQuery() = runBlocking {
        fun entry(id: String, url: String) = """{"id":"$id","title":"公开活动","source":"社区",
            "source_url":"$url","published_at":null,"extra":true}"""
        val rows = listOf(
            entry("a", "https://www.v2ex.com/t/42"),
            entry("a", "https://www.v2ex.com/t/42"),
            entry("b", "https://new.xianbao.fun/haodan/12.html"),
            entry("c", "https://www.v2ex.com@wrong.example/t/42"),
            entry("d", "javascript:alert(0)"),
            entry("e", "https://www.v2ex.com/t/42?redirect=not-an-article"),
            entry("f", "https://www.v2ex.com/redirect"),
            entry("g", "https://www.v2ex.com.evil.example/t/1"),
        )
        val remote = repository { path ->
            assertEquals("/v1/life-deals", path)
            ApiResponse(200, """{"items":[${rows.joinToString()}]}""")
        }
        assertEquals(listOf("a", "b"), remote.observeLifeDeals().first().map { it.id })
        val demo = MarketRepository(MutableStateFlow(ServerScope("")))
        assertTrue(demo.observeLifeDeals().first().isEmpty())
        assertTrue(demo.observeOfficialPriceBenchmarks().first().isNotEmpty())
    }

    @Test fun subscriptionUsdDoesNotBecomeYuanAndLegacyServersRetainModelPrices() = runBlocking {
        val subscription = """{"key":"sample","name":"Sample","region":"US","currency":"USD","period":"month",
            "price_cents":1999,"source_url":"https://prices.example.org/plan","note":"每月",
            "checked_on":"2026-12-15"}"""
        val wrongPeriod = subscription.replace("month", "year").replace("sample", "other")
        val wrongCurrency = subscription.replace("USD", "CNY").replace("sample", "cny")
        fun market(legacy: Boolean) = repository { path ->
            when (path) {
                "/v1/life-deals" -> ApiResponse(404)
                "/v1/benchmarks" -> if (legacy) ApiResponse(404) else
                    ApiResponse(200, "[$subscription,$wrongPeriod,$wrongCurrency]")
                "/v1/search?q=&limit=50" ->
                    ApiResponse(200, """{"items":[{"key":"model1","name":"API","type":"model"}]}""")
                "/v1/relay/models/model1" -> ApiResponse(200, """{"official_input_cents":213}""")
                else -> error("Unexpected endpoint")
            }
        }
        val items = market(false).observeOfficialPriceBenchmarks().first()
        assertEquals(listOf("$19.99 / 月", "¥2.13"), items.map { it.officialPriceText })
        val old = market(true)
        assertEquals("¥2.13", old.observeOfficialPriceBenchmarks().first().single().officialPriceText)
        val error = runCatching { old.observeLifeDeals().first() }.exceptionOrNull()
        assertEquals(404, (error as ServiceError).status)
    }
}
