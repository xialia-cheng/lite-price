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

    @Test fun articleAllowlistRequiresExactHostsPathsAndFeedSuffixes() {
        fun accepted(url: String) = LifeDealDto("id", "公开活动", "来源", url).display()?.sourceUrl
        val valid = listOf(
            "https://xianbaoju.com/p/123",
            "https://www.kejimiaozai.com/archives/42",
            "https://sspai.com/post/71",
            "https://www.appinn.com/free-app_2/",
            "https://www.iplaysoft.com/app-sale.html",
            "https://www.iplaysoft.com/news/1234",
            "https://www.ghxi.com/office.html",
            "https://www.ithome.com/0/123/456.htm",
            "https://www.ifanr.com/10",
            "https://www.ifanr.com/10?utm_source=rss&utm_medium=rss&utm_campaign",
            "https://www.v2ex.com/t/2#reply101",
        )
        valid.forEach { url ->
            assertEquals(url, url, accepted(url))
            assertEquals(null, accepted(url.replace("https:", "http:")))
            assertEquals(null, accepted(url.replace("https://", "https://evil.")))
            assertEquals(null, accepted(url.replace("https://", "https://user@")))
            assertEquals(null, accepted(url + "?next=redirect"))
        }
        listOf(
            "https://xianbaoju.com/p/0", "https://sspai.com:443/post/1",
            "https://sspai.com/post/12345678901234", "https://www.ghxi.com/redirect.html",
            "https://www.appinn.com/go/", "https://www.appinn.com/%6fo/",
            "https://www.iplaysoft.com/link.html", "https://www.iplaysoft.com/news/01",
            "https://www.ithome.com/0/12/456.htm", "https://www.ifanr.com/1#reply42",
            "https://www.ifanr.com/1?utm_source=rss&utm_medium=rss&utm_campaign=foo",
            "https://www.v2ex.com/t/10#reply", "https://www.v2ex.com/t/10#other",
        ).forEach { url -> assertEquals(url, null, accepted(url)) }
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
