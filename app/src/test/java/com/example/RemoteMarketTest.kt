package com.example.data.repository

import com.example.data.model.EligibilityStatus
import com.example.data.model.OfferFilterState
import com.example.data.model.RiskLevel
import com.example.data.model.isNear30dLow
import java.util.Base64
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.withTimeout
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.async
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** In-process transport only. Every service response is a fixture, including the unsigned test JWT. */
class RemoteMarketTest {
    private val now = 1_800_000_000L
    private val root = "https://prices.example.org/tenant"
    private val deal = """{"id":7,"name":"月卡","category_key":"subscription","risk_level":"normal",
        "lowest_cents":987,"median_cents":987,"low_30d_cents":945,"currency":"CNY","other":1}"""
    private val history = """{"spu_id":7,"daily_ratio":0.03333333333,
        "points":[{"date_label":"12-13","min_cents":945,"avg_cents":1075}]}"""
    private val perks = """{"version":"1","perks":[{"key":"demo","name":"学生计划","category":"dev",
        "value_note":"一年","entry_url":"https://school.example.org","entry_hint":"在校生",
        "verify_method":"school_email","checked_at":0,"status":"unverified","note":"以官网为准"}]}"""

    private fun quote(
        cents: Long = 987,
        url: String = "\"https://shop.example.org/card\"",
        flags: String = "[]",
        extra: String = "",
    ) = """{"merchant_name":"示例","source_name":"公开源","source_url":$url,"risk_flags":$flags,
        "price_cents":${cents - 37},"fee_cents":12,"shipping_cents":25,"total_cents":$cents,
        "stock_status":"in_stock","spec_match":"exact","collected_at":$now,"verified_at":$now,
        "self_operated":false,"sponsored":false,"currency":"CNY","delivery":"直充","fresh":true,
        "degraded":false$extra}"""

    private fun detail(rows: String = quote(), product: String = deal) =
        """{"deal":$product,"quotes":[$rows],"history":$history}"""

    private fun token(issued: Long, signature: String = "local"): String {
        val claims = """{"iat":$issued,"exp":${issued + 30L * 86400},"sub":"tester"}"""
        return "mock." + Base64.getUrlEncoder().withoutPadding().encodeToString(claims.toByteArray()) + ".$signature"
    }

    private fun loginJson(jwt: String) =
        """{"token":"$jwt","user":{"email":"user@example.org","role":"user","id":"tester"}}"""

    @Test fun registrationSendsOnlyTheRequiredFieldsAndLoginRemainsUnchanged() = runBlocking {
        val requests = mutableListOf<ApiRequest>()
        val transport = ApiTransport { request ->
            requests += request
            if (request.url.endsWith("/register-code")) ApiResponse(200, """{"ok":true}""")
            else ApiResponse(200, loginJson(token(now)))
        }
        var stored: String? = null
        val auth = SessionRepository(root, { stored }, { stored = it }, transport) { now }
        val email = " user@example.org "
        auth.requestRegisterCode(email, " Ab-C123 ").getOrThrow()
        assertNull(stored)
        assertNull(auth.currentUser.value)
        auth.registerWithInviteCode(email, "password", " Ab-C123 ", " 001234 ").getOrThrow()
        assertEquals(email.trim(), auth.currentUser.value?.email)
        auth.login(email, "password").getOrThrow()

        assertEquals(
            listOf("/v1/auth/register-code", "/v1/auth/register", "/v1/auth/login"),
            requests.map { it.url.removePrefix(root) },
        )
        assertTrue(requests.all { it.method == "POST" && "Authorization" !in it.headers })
        val expected = listOf(
            """{"email":"user@example.org","invite_code":"Ab-C123"}""",
            """{"email":"user@example.org","password":"password","invite_code":"Ab-C123","verification_code":"001234"}""",
            """{"email":"user@example.org","password":"password"}""",
        )
        expected.zip(requests).forEach { (body, request) ->
            assertEquals(apiJson.parseToJsonElement(body), apiJson.parseToJsonElement(requireNotNull(request.body)))
        }
    }

    @Test fun registrationOtpErrorsAreActionableAndDoNotCreateSessions() = runBlocking {
        for ((code, message) in mapOf(
            "invalid_register_code" to "验证码无效，请核对后重试",
            "register_code_expired" to "验证码已过期，请重新获取",
        )) {
            val remote = ApiTransport { ApiResponse(400, """{"code":"$code"}""") }
            val auth = SessionRepository(root, { null }, { error("unexpected write") }, remote)
            val result = auth.registerWithInviteCode("user@example.org", "password", "Ab-C123", "123456")
            assertEquals(message, result.exceptionOrNull()?.message)
            assertNull(auth.currentUser.value)
        }
    }

    @Test fun centsBecomeYuanWithoutFabricatingMissingPricesOrVerifiedPerks() {
        val summary = apiJson.decodeFromString<DetailDto>(detail()).display(now, false)
        assertEquals(9.87, summary.summary.lowestInStockPrice, 0.000001)
        assertEquals(9.45, requireNotNull(summary.summary.history30dLowPrice), 0.000001)
        assertEquals(9.50, summary.quotes.single().basePrice, 0.000001)
        assertTrue(summary.quotes.single().feeDescription.contains("¥0.12"))
        assertTrue(summary.quotes.single().feeDescription.contains("¥0.25"))
        assertNull(summary.summary.warrantyDays)
        val series = apiJson.decodeFromString<HistoryDto>(history).display()
        assertEquals(9.45, series.points90d.single().minPrice, 0.0)
        assertEquals(10.75, series.points90d.single().avgPrice, 0.0)
        assertFalse(series.isDemo)
        val ledger = apiJson.decodeFromString<LedgerDto>(
            """{"id":1,"title":"月卡","merchant":"示例","paid_cents":12345,"status":"active"}""",
        ).display(now)
        assertEquals(123.45, ledger.paidPrice, 0.000001)
        assertNull(ledger.remainingDays)
        val perk = apiJson.decodeFromString<LibraryDto>(perks).perks.single()
        assertFalse(perk.stale)
        assertEquals(EligibilityStatus.UNVERIFIED, perk.display(now).eligibilityStatus)
        val stale = perks.replace("\"checked_at\":0", "\"checked_at\":0,\"stale\":true")
        assertTrue(apiJson.decodeFromString<LibraryDto>(stale).perks.single().display(now).stale)
    }

    @Test fun newCategoriesDeliveryLabelsAndNonComparableFlagsMatchService() {
        for ((delivery, expected) in mapOf("direct" to "直充", "cdk" to "卡密",
            "gpu_hour" to "算力卡时", "steam_cn" to "Steam 国区", "steam_us" to "Steam 美区",
            "domain_registration" to "域名首年注册", "domain_renewal" to "域名续费",
            "unknown" to "待核验")) {
            val row = quote().replace("\"delivery\":\"直充\"", "\"delivery\":\"$delivery\"")
            val dto = apiJson.decodeFromString<DetailDto>(detail(row))
            assertEquals(expected, dto.display(now, false).quotes.single().deliveryType)
        }
        for ((key, name) in mapOf("compute" to "云算力", "games" to "游戏", "domains" to "域名")) {
            assertEquals(name, apiJson.decodeFromString<DealDto>(deal.replace("subscription", key)).categoryName)
        }
        for (flag in listOf("below_anchor", "below_median", "self_pay", "first_month", "reference")) {
            val dto = apiJson.decodeFromString<DetailDto>(detail(quote(100, flags = """["$flag"]""")))
            assertFalse(dto.display(now, false).quotes.single().comparable)
        }
    }

    @Test fun sourceAndDeliveryFollowTheSameEligibleQuoteAndNeverGuessOfficialStatus() {
        val guest = """, "trust_tier":"T2","price_type":"guest_display" """
        val official = """, "trust_tier":"T1","price_type":"official" """
        val ai = quote(800, flags = """["ai_reviewed"]""", extra = guest)
            .replace("直充", "cdk").replace(""""verified_at":$now""", """"verified_at":${now - 7300}""")
        val observed = quote(110, extra = """, "trust_tier":"T4","price_type":"reference" """)
        val dto = apiJson.decodeFromString<DetailDto>(
            detail(listOf(observed, quote(1200, extra = official), quote(900, extra = guest), ai).joinToString(",")),
        )
        val displayed = dto.display(now, false)
        assertEquals(listOf("官方基准", "游客参考", "AI 归并"), displayed.quotes.map { it.quoteLabel })
        assertTrue(displayed.quotes.last().canRecommend)
        assertEquals("AI 归并", displayed.summary.quoteLabel)
        assertEquals("卡密", displayed.summary.deliveryType)
        assertEquals(121, displayed.summary.verifiedMinutesAgo)
        assertEquals(8.0, displayed.summary.lowestInStockPrice, 0.0)
        val direct = dto.display(now, false, OfferFilterState(deliveryType = "直充")).summary
        assertEquals("游客参考", direct.quoteLabel)
        assertEquals(9.0, direct.lowestInStockPrice, 0.0)
        assertEquals("直充", direct.deliveryType)
        assertNull(apiJson.decodeFromString<DetailDto>(detail()).display(now, false).summary.quoteLabel)
        for ((key, name) in mapOf(
            "subscription" to "AI订阅", "media" to "影音", "office" to "办公", "storage" to "网盘",
            "member" to "会员订阅", "vps" to "VPS",
        )) {
            assertEquals(name, apiJson.decodeFromString<DealDto>(deal.replace("subscription", key)).categoryName)
        }
    }

    @Test fun officialUnknownDeliveryDoesNotDegradeWhileGuestUnknownDegrades() {
        val officialUnknown = quote(
            14500,
            extra = """, "trust_tier":"T1","price_type":"official" """,
        ).replace(""""delivery":"直充"""", """"delivery":"unknown"""")
        val officialDisplay = apiJson.decodeFromString<DetailDto>(
            detail(officialUnknown, deal.replace("987", "14500")),
        ).display(now, false)
        assertFalse(officialDisplay.quotes.single().degraded)
        assertFalse(officialDisplay.summary.referenceOnly)
        assertEquals("AI订阅", officialDisplay.summary.specBadge)
        assertTrue(officialDisplay.summary.hasDailyPrice)
        assertEquals(9.45, requireNotNull(officialDisplay.summary.history30dLowPrice), 0.0001)
        assertEquals("官方基准", officialDisplay.summary.quoteLabel)
        assertEquals("待核验", officialDisplay.summary.deliveryType)

        val guestUnknown = quote(
            14500,
            extra = """, "trust_tier":"T2","price_type":"guest_display" """,
        ).replace(""""delivery":"直充"""", """"delivery":"unknown"""")
        val guestDisplay = apiJson.decodeFromString<DetailDto>(
            detail(guestUnknown, deal.replace("987", "14500")),
        ).display(now, false)
        assertTrue(guestDisplay.quotes.single().degraded)
        assertTrue(guestDisplay.summary.referenceOnly)
        assertEquals("公开参考 · 待核验", guestDisplay.summary.specBadge)
        assertFalse(guestDisplay.summary.hasDailyPrice)
        assertNull(guestDisplay.summary.history30dLowPrice)
        assertEquals("游客参考", guestDisplay.summary.quoteLabel)
        assertEquals("待核验", guestDisplay.summary.deliveryType)
    }

    @Test fun detailSortPrioritizesRecommendableInStockAndBreaksPriceTies() {
        val row = apiJson.decodeFromString<DetailDto>(detail()).display(now, false).quotes.single()
        val normal = row.copy(totalPrice = 9.0)
        val cheap = row.copy(totalPrice = 1.0, comparable = false)
        val out = row.copy(totalPrice = 1.0, stockStatus = com.example.data.model.StockStatus.OUT_OF_STOCK)
        val degraded = normal.copy(degraded = true)
        assertEquals(listOf(normal, degraded, cheap, out),
            listOf(out, degraded, cheap, normal).sortedWith(com.example.ui.screens.detail.DetailQuoteOrder))
    }

    @Test fun credentialAndNullLinkRowsAreTextOnlyEvenWhenAggregateIsCheaper() {
        val hidden = listOf(
            quote(100, url = "null"),
            quote(115, flags = """["credential"]"""),
            quote(150, flags = """["high_risk"]"""),
            quote(195, url = "\"http://shop.example.org\""),
        )
        val item = apiJson.decodeFromString<DetailDto>(
            detail((hidden + quote()).joinToString(","), deal.replace("987", "100")),
        ).display(now, true)
        assertEquals(1, item.quotes.size)
        assertTrue(item.quotes.single().canRecommend)
        assertEquals(9.87, item.summary.lowestInStockPrice, 0.0)
        assertEquals(9.87, item.summary.medianPrice, 0.0)
        assertEquals("¥1.00 – ¥1.95", item.highRiskCredentialRange)
        assertNull(item.summary.history30dLowPrice)
        assertFalse(item.summary.isNear30dLow)
        val observed = apiJson.decodeFromString<DetailDto>(
            detail(quote(), deal.replace("normal", "high")),
        ).display(now, false)
        assertTrue(observed.quotes.isEmpty())
        assertFalse(observed.summary.hasCurrentPrice)
        assertEquals(0, observed.summary.inStockChannelCount)
        assertEquals(RiskLevel.HIGH, observed.summary.riskLevel)
        assertEquals("¥9.87", observed.highRiskCredentialRange)
    }

    @Test fun response304ReusesOnlyDecodedMatchingPathAndEtagIgnoringHeaderCase() {
        val bodies = mapOf(
            "/v1/deals" to """{"items":[$deal],"next_cursor":null}""",
            "/v1/spu/7/history" to history,
            "/v1/student-perks" to perks,
            "/v1/spu/7/history?days=7" to history,
        )
        val calls = mutableMapOf<String, Int>()
        val api = LiteApi(root, ApiTransport { req ->
            val path = req.url.removePrefix(root)
            val tag = "W/\"${path.length}\""
            val count = calls.getOrDefault(path, 0)
            calls[path] = count + 1
            if (count == 0) {
                assertNull(req.headers["If-None-Match"])
                ApiResponse(200, bodies.getValue(path), mapOf("eTaG" to tag))
            } else {
                assertEquals(tag, req.headers["If-None-Match"])
                ApiResponse(304)
            }
        }, token(now))
        repeat(2) {
            assertEquals(7L, api.get<PageDto<DealDto>>("/v1/deals").items.single().id)
            assertEquals(945L, api.get<HistoryDto>("/v1/spu/7/history").points.single().min)
            assertEquals("demo", api.get<LibraryDto>("/v1/student-perks").perks.single().key)
            assertEquals(7L, api.get<HistoryDto>("/v1/spu/7/history?days=7").spuId)
        }
        assertEquals(setOf(2), calls.values.toSet())
        assertEquals(bodies.keys, calls.keys)
    }

    @Test fun invalidResponseCannotPoisonCacheAndUnknown304IsNotSuccess() {
        var i = 0
        val api = LiteApi(root, ApiTransport { req ->
            val sent = req.headers["If-None-Match"]
            when (i++) {
                0 -> ApiResponse(304)
                1 -> { assertNull(sent); ApiResponse(200, history, mapOf("ETag" to "\"good\"")) }
                2 -> { assertEquals("\"good\"", sent); ApiResponse(200, "{", mapOf("ETag" to "\"bad\"")) }
                else -> { assertEquals("\"good\"", sent); ApiResponse(304) }
            }
        })
        fun read() = api.get<HistoryDto>("/v1/spu/7/history").spuId
        assertTrue(runCatching { read() }.isFailure)
        assertEquals(7L, read())
        assertTrue(runCatching { read() }.isFailure)
        assertEquals(7L, read())
    }

    @Test fun offersAndWatchlistReflectTapWhileFirstFavoritesGetIsStillPending() = runBlocking {
        val entered = CountDownLatch(1)
        val finish = CountDownLatch(1)
        val market = RemoteMarket(LiteApi(root, ApiTransport { req ->
            when (req.url.removePrefix(root)) {
                "/v1/deals" -> ApiResponse(200, """{"items":[$deal]}""")
                "/v1/spu/7" -> ApiResponse(200, detail())
                "/v1/favorites" -> if (req.method == "GET") {
                    entered.countDown()
                    check(finish.await(5, TimeUnit.SECONDS))
                    ApiResponse(200, """{"items":[]}""")
                } else ApiResponse(200, """{"id":42,"target_type":"spu","target_id":"7"}""")
                else -> error("Unexpected request while favorites are loading")
            }
        })) { now }
        val repository = MarketRepository(MutableStateFlow(ServerScope(root, market)))
        val tap = async(Dispatchers.IO) { repository.toggleFavorite("7") }
        try {
            assertTrue(entered.await(5, TimeUnit.SECONDS))
            withTimeout(2_000) {
                assertTrue(repository.observeOffers("", OfferFilterState()).first().single().isFavorite)
                assertTrue(repository.observeFavoritesWithPriceDelta().first().single().summary.isFavorite)
            }
        } finally {
            finish.countDown()
        }
        assertTrue(tap.await().getOrThrow())
    }

    @Test fun secondTapStaysVisibleWhileFirstWriteCompletes() = rapidTaps()

    @Test fun cancellingQueuedTapRestoresFirstPendingState() = rapidTaps(cancelSecond = true)

    @Test fun failedFirstWriteDoesNotTurnSecondTapIntoAnotherAdd() = rapidTaps(failFirst = true)

    private fun rapidTaps(cancelSecond: Boolean = false, failFirst: Boolean = false) = runBlocking {
        val posted = CountDownLatch(1)
        val finishPost = CountDownLatch(1)
        val deleted = CountDownLatch(1)
        val finishDelete = CountDownLatch(1)
        val market = RemoteMarket(LiteApi(root, ApiTransport { req ->
            when (req.url.removePrefix(root)) {
                "/v1/deals" -> ApiResponse(200, """{"items":[$deal]}""")
                "/v1/spu/7" -> ApiResponse(200, detail())
                "/v1/favorites" -> if (req.method == "GET") ApiResponse(200, """{"items":[]}""")
                else {
                    posted.countDown()
                    check(finishPost.await(5, TimeUnit.SECONDS))
                    if (failFirst) ApiResponse(500)
                    else ApiResponse(200, """{"id":42,"target_type":"spu","target_id":"7"}""")
                }
                "/v1/favorites?id=42" -> {
                    assertEquals("DELETE", req.method)
                    deleted.countDown()
                    check(finishDelete.await(5, TimeUnit.SECONDS))
                    ApiResponse(200, """{"ok":true}""")
                }
                else -> error("Unexpected request")
            }
        })) { now }
        val repository = MarketRepository(MutableStateFlow(ServerScope(root, market)))
        val offers = repository.observeOffers("", OfferFilterState())
        assertFalse(offers.first().single().isFavorite)
        val add = async(Dispatchers.IO) { repository.toggleFavorite("7") }
        try {
            assertTrue(posted.await(5, TimeUnit.SECONDS))
            assertTrue(offers.first().single().isFavorite)
            val remove = async(Dispatchers.IO) { repository.toggleFavorite("7") }
            withTimeout(2_000) { offers.first { !it.single().isFavorite } }
            if (cancelSecond) {
                remove.cancelAndJoin()
                assertTrue(offers.first().single().isFavorite)
            }
            finishPost.countDown()
            if (failFirst) assertTrue(add.await().isFailure) else assertTrue(add.await().getOrThrow())
            if (!cancelSecond) {
                if (!failFirst) assertTrue(deleted.await(5, TimeUnit.SECONDS))
                assertFalse(offers.first().single().isFavorite)
                finishDelete.countDown()
                assertFalse(remove.await().getOrThrow())
            }
        } finally {
            finishPost.countDown()
            finishDelete.countDown()
        }
        assertEquals(cancelSecond, offers.first().single().isFavorite)
    }

    @Test fun optimisticFavoriteIsObservableAndRollsBackOnFailure() = runBlocking {
        val entered = java.util.concurrent.CountDownLatch(1)
        val finish = java.util.concurrent.CountDownLatch(1)
        val market = RemoteMarket(LiteApi(root, ApiTransport { req ->
            when (req.url.removePrefix(root)) {
                "/v1/spu/7" -> ApiResponse(200, detail())
                "/v1/favorites" -> if (req.method == "GET") ApiResponse(200, """{"items":[]}""")
                else {
                    entered.countDown()
                    check(finish.await(5, java.util.concurrent.TimeUnit.SECONDS))
                    ApiResponse(500)
                }
                else -> error("Unexpected path")
            }
        })) { now }
        assertFalse(market.detail("7").summary.isFavorite)
        val mutation = async(kotlinx.coroutines.Dispatchers.IO) { runCatching { market.toggle("7") } }
        try {
            assertTrue(entered.await(5, java.util.concurrent.TimeUnit.SECONDS))
            assertTrue(market.detail("7").summary.isFavorite)
        } finally {
            finish.countDown()
        }
        assertTrue(mutation.await().isFailure)
        assertFalse(market.detail("7").summary.isFavorite)
    }

    @Test fun invalidCredentialsRetainsAuthenticatedSession() {
        var notifications = 0
        val api = LiteApi("https://test.example", ApiTransport {
            ApiResponse(401, """{"code":"invalid_credentials"}""")
        }, "token") { notifications++ }
        val error = runCatching { api.request("/v1/me", method = "POST") { it } }.exceptionOrNull()
        assertEquals("邮箱或密码错误", error?.message)
        assertEquals(0, notifications)
    }

    @Test fun sessionRestore401AndServerSwitchNeverReattachOldTokenOrCache() = runBlocking {
        var stored: String? = null
        var requestCount = 0
        val other = "https://second.example.org"
        val transport = ApiTransport { req ->
            val auth = req.headers["Authorization"]
            when {
                req.url.endsWith("/v1/auth/login") -> {
                    assertNull(auth)
                    assertEquals("POST", req.method)
                    ApiResponse(200, loginJson(token(now, if (req.url.startsWith(other)) "other" else "first")))
                }
                req.url.endsWith("/v1/student-perks") -> {
                    requestCount++
                    assertNull(req.headers["If-None-Match"])
                    if (req.url.startsWith(other)) {
                        assertEquals("Bearer ${token(now, "other")}", auth)
                        ApiResponse(401)
                    } else {
                        assertEquals("Bearer ${token(now, "first")}", auth)
                        ApiResponse(200, perks, mapOf("ETag" to "\"one\""))
                    }
                }
                else -> error("Unexpected URL")
            }
        }
        fun open(origin: String) = SessionRepository(origin, { stored }, { stored = it }, transport) { now }
        val first = open("")
        val markets = MarketRepository(first.scope)
        assertTrue(first.isDemo)
        assertTrue(markets.observeOffers("", OfferFilterState()).first().isNotEmpty())
        first.switchServer(root)
        assertNull(first.currentUser.value)
        assertTrue(markets.observeOffers("", OfferFilterState()).first().isEmpty())
        first.login("user@example.org", "not-a-real-password").getOrThrow()
        assertFalse(requireNotNull(stored).contains("not-a-real-password"))
        val session = open(root)
        session.restore()
        assertEquals(30, session.currentUser.value?.sessionDaysRemaining)
        val market = MarketRepository(session.scope)
        assertEquals(1, market.observeStudentPerks(null, "全部").first().size)
        session.switchServer(other)
        assertNull(stored)
        assertNull(session.currentUser.value)
        session.login("user@example.org", "local-test").getOrThrow()
        assertTrue(runCatching { market.observeStudentPerks(null, "全部").first() }.isFailure)
        assertNull(stored)
        assertNull(session.currentUser.value)
        assertFalse(session.isDemo)
        assertNull(session.scope.value.market)
        session.switchServer("")
        assertTrue(market.observeStudentPerks(null, "全部").first().size > 1)
        assertEquals(2, requestCount)
    }

    @Test fun expiredOrDamagedSessionFailsClosedWithoutUsingDemoOrMakingRequests() = runBlocking {
        var encrypted: String? = null
        var clock = now
        val transport = ApiTransport { ApiResponse(200, loginJson(token(now))) }
        fun open(origin: String = root) = SessionRepository(origin, { encrypted }, { encrypted = it }, transport) { clock }
        open().login("user@example.org", "sample").getOrThrow()
        val valid = encrypted
        clock += 30 * 86400
        for (value in listOf(valid, "not a session", null)) {
            encrypted = value
            val session = open()
            session.restore()
            assertFalse(session.isDemo)
            assertFalse(session.scope.value.restoring)
            assertNull(session.currentUser.value)
            assertNull(encrypted)
        }
        encrypted = valid
        clock = now
        val other = open("https://different.example.org")
        other.restore()
        assertNull(other.currentUser.value)
        assertNull(encrypted)
    }

    @Test fun persistedRevocationSurvivesAnUndeletableVaultOn401() = runBlocking {
        var staleCiphertext: String? = null
        var allowed = false
        val store = RevocableSessionStore(
            { staleCiphertext },
            { value -> if (value == null) error("simulated storage failure") else staleCiphertext = value },
            { allowed },
            { flag -> allowed = flag; true },
        )
        val transport = ApiTransport { req ->
            if (req.url.endsWith("/auth/login")) ApiResponse(200, loginJson(token(now)))
            else ApiResponse(401)
        }
        fun open() = SessionRepository(root, store::read, store::write, transport) { now }
        val user = open()
        user.login("user@example.org", "fixture").getOrThrow()
        assertTrue(allowed)
        val market = MarketRepository(user.scope)
        assertTrue(runCatching { market.observeStudentPerks(null, "全部").first() }.isFailure)
        assertNull(user.currentUser.value)
        assertFalse(allowed)
        assertTrue(staleCiphertext != null)
        assertNull(store.read())
        val restarted = open()
        restarted.restore()
        assertNull(restarted.currentUser.value)
        assertNull(restarted.scope.value.market)
    }

    @Test fun healthProbeIsUnauthenticatedAndHttpsOnly() {
        val probe = probeHealth("  HTTPS://Prices.Example.org/tenant///  ", ApiTransport { req ->
            assertEquals("$root/health", req.url)
            assertEquals("GET", req.method)
            assertNull(req.headers["Authorization"])
            assertNull(req.headers["If-None-Match"])
            ApiResponse(200, """{"version":"1.2","db":true,"sources":{}}""")
        })
        assertTrue(probe.isReachable)
        assertTrue(probe.latencyMs >= 0)
        assertEquals("1.2", probe.serverVersion)
        for (bad in listOf("http://example.org", "https://bad@example.org", "$root?key=1", "$root#x")) {
            assertTrue(runCatching { serverAddress(bad) }.isFailure)
        }
    }

    @Test fun pullsDropRecentSnapshotsButKeepHttpValidatorsAndSeparatePerks() = runBlocking {
        val counts = ConcurrentHashMap<String, Int>()
        val api = LiteApi(root, ApiTransport { req ->
            val path = req.url.removePrefix(root)
            val count = counts.merge(path, 1, Int::plus)
            when (path) {
                "/v1/student-perks" -> if (count == 1) {
                    ApiResponse(200, perks, mapOf("ETag" to "catalog"))
                } else {
                    assertEquals("catalog", req.headers["If-None-Match"])
                    ApiResponse(304)
                }
                "/v1/favorites", "/v1/deals?section=high_risk" -> ApiResponse(200, """{"items":[]}""")
                "/v1/deals" -> ApiResponse(200, """{"items":[$deal]}""")
                "/v1/spu/7" -> ApiResponse(200, detail(quote(if (count == 1) 987 else 1499)))
                else -> error("Unexpected path: $path")
            }
        })
        val remote = RemoteMarket(api) { now }
        val repo = MarketRepository(MutableStateFlow(ServerScope(root, remote)))
        assertEquals(1, repo.observeStudentPerks(null, "全部").first().size)
        repo.refreshStudentPerks().getOrThrow()
        assertEquals(1, repo.observeStudentPerks(null, "开发工具").first().size)
        assertEquals(mapOf("/v1/student-perks" to 2), counts)
        assertEquals(0L, remote.revision.value)

        suspend fun price() = repo.observeOffers("", OfferFilterState()).first().single().lowestInStockPrice
        suspend fun risks() = repo.observeOffers("", OfferFilterState(category = "风险观察")).first()
        assertEquals(9.87, price(), 0.0)
        risks()
        repo.refreshMarket().getOrThrow()
        assertEquals(14.99, price(), 0.0)
        risks()
        assertEquals(1L, remote.revision.value)
        for (path in listOf("/v1/favorites", "/v1/deals", "/v1/deals?section=high_risk", "/v1/spu/7")) {
            assertEquals(2, counts[path])
        }
    }

    private val card = deal.dropLast(1) + ""","has_link_offer":true,"channel_count":1,
        "verified_at":${now - 7300},"warranty_days":7,"delivery_type":"direct","quote_label":"AI 归并",
        "reference_only":false,"contains_observation":false,"daily_ratio":0.03333333333,"attribution":"示例"}"""

    @Test fun fullCatalogListsCardsWithoutFetchingDetailsAndOpensMatchingDetailOnDemand() = runTest {
        val paths = mutableListOf<String>()
        // Exercise the actual default page size, including a partial final page.
        val pages = (1..547).chunked(50)
        val feeds = pages.indices.associate { index ->
            val path = if (index == 0) "/v1/deals" else "/v1/deals?cursor=page$index"
            val next = if (index == pages.lastIndex) "null" else "\"page${index + 1}\""
            val items = pages[index].joinToString(",") { card.replace("\"id\":7", "\"id\":$it") }
            path to ApiResponse(200, """{"items":[$items],"next_cursor":$next}""")
        }
        val ai = quote(flags = """["ai_reviewed"]""",
            extra = ""","trust_tier":"T2","price_type":"guest_display","warranty_days":7""")
            .replace("直充", "direct").replace("\"verified_at\":$now", "\"verified_at\":${now - 7300}")
        val market = RemoteMarket(LiteApi(root, ApiTransport { request ->
            val path = request.url.removePrefix(root)
            paths += path
            when (path) {
                "/v1/favorites" -> ApiResponse(200, """{"items":[{"id":1,"target_type":"spu","target_id":"7"}]}""")
                "/v1/spu/7" -> ApiResponse(200, detail(ai, card))
                else -> feeds[path] ?: error("Unexpected path: $path")
            }
        })) { now }
        val cards = market.offers("", OfferFilterState())
        assertEquals(547, cards.size)
        val favorite = cards.single { it.isFavorite }
        assertEquals("7", favorite.spuId)
        assertEquals("直充", favorite.deliveryType)
        assertEquals("AI 归并", favorite.quoteLabel)
        assertEquals(121, favorite.verifiedMinutesAgo)
        assertEquals(7, favorite.warrantyDays)
        assertEquals(1, favorite.inStockChannelCount)
        assertEquals(9.87 / 30, favorite.dailyEquivalentPrice, 0.00001)
        assertEquals(9.45, requireNotNull(favorite.history30dLowPrice), 0.00001)
        assertEquals(favorite, market.offers("月卡", OfferFilterState(
            category = "★ 收藏", deliveryType = "全部", onlyInStock = true, hideNonStandard = true,
        )).single())
        assertTrue(market.offers("未命中", OfferFilterState()).isEmpty())
        assertEquals(listOf("/v1/favorites") + feeds.keys, paths)
        assertEquals(0, paths.count { it.startsWith("/v1/spu/") })
        assertEquals(favorite, market.detail("7").summary)
        assertEquals(1, paths.count { it == "/v1/spu/7" })
        market.invalidateDetail("7")
        assertEquals(1, market.history("7")?.points90d?.size)
        assertEquals(2, paths.count { it == "/v1/spu/7" })
    }

    @Test fun explicitNoLinkAndRiskNeverTrustAnAggregateOrTriggerDetailFanout() = runTest {
        val missing = card.replace("\"has_link_offer\":true", "\"has_link_offer\":false")
        val restricted = card.replace("normal", "high")
        val reference = card.replace("\"reference_only\":false", "\"reference_only\":true")
        val observed = card.replace("\"contains_observation\":false", "\"contains_observation\":true")
        fun summary(json: String) = apiJson.decodeFromString<DealDto>(json).toOfferSummary(now, false)
        assertEquals("仅作风险观察", summary(restricted).specBadge)
        assertEquals("暂无可比报价", summary(missing).specBadge)
        assertEquals("公开参考 · 待核验", summary(reference).specBadge)
        assertFalse(summary(reference).hasDailyPrice)
        assertNull(summary(reference).history30dLowPrice)
        assertNull(summary(observed).history30dLowPrice)
        assertTrue(summary(observed).hasCurrentPrice)
        for (items in listOf("", missing, restricted, card.replace("CNY", "USD"), reference)) {
            val market = RemoteMarket(LiteApi(root, ApiTransport { request ->
                when (val path = request.url.removePrefix(root)) {
                    "/v1/favorites" -> ApiResponse(200, """{"items":[]}""")
                    "/v1/deals" -> ApiResponse(200, """{"items":[$items]}""")
                    else -> error("Unexpected request: $path")
                }
            })) { now }
            assertEquals(items == reference, market.offers("", OfferFilterState()).isNotEmpty())
            assertTrue(market.offers("", OfferFilterState(hideNonStandard = true)).isEmpty())
        }
    }

    @Test fun categoryAliasesNarrowTheDetailRequestsBeforeResolving() = runTest {
        val categories = listOf("subscription", "member", "storage", "office", "games")
        val products = categories.mapIndexed { index, category ->
            card.replace("\"id\":7", "\"id\":${index + 1}").replace("subscription", category)
        }
        val aliases = mapOf(
            "AI 订阅" to 1, "AI订阅" to 1,
            "生活会员" to 2, "生活" to 2, "会员订阅" to 2,
            "网盘会员" to 3, "网盘" to 3,
        )
        aliases.forEach { (name, target) ->
            val requested = mutableListOf<Int>()
            val market = RemoteMarket(LiteApi(root, ApiTransport { request ->
                when (val path = request.url.removePrefix(root)) {
                    "/v1/favorites" -> ApiResponse(200, """{"items":[]}""")
                    "/v1/deals" -> ApiResponse(200, """{"items":[${products.joinToString()}]}""")
                    else -> {
                        val id = path.removePrefix("/v1/spu/").toInt()
                        requested.add(id)
                        ApiResponse(200, detail(product = products[id - 1]).replace("\"spu_id\":7", "\"spu_id\":$id"))
                    }
                }
            })) { now }
            val filter = OfferFilterState(category = name)
            assertEquals(name, target.toString(), market.offers("", filter).single().spuId)
            assertTrue(requested.isEmpty())
            assertEquals(name, target.toString(), market.offers("", filter.copy(maxBudget = 12.0)).single().spuId)
            assertEquals(name, listOf(target), requested)
        }
    }

    @Test fun missingFieldOnALaterPageAlsoRequiresDetailsForTheFirstPage() = runTest {
        val later = deal.replace("\"id\":7", "\"id\":8")
        assertFalse(later.contains("has_link_offer"))
        assertMixedPageFallback(later)
    }

    @Test fun legacyMarkerOnALaterPageFallsBackForTheWholeResult() = runTest {
        assertMixedPageFallback(card.replace("\"id\":7", "\"id\":8")
            .replace("\"has_link_offer\":true", "\"has_link_offer\":null"))
    }

    private suspend fun assertMixedPageFallback(later: String) {
        val requested = mutableSetOf<Int>()
        val market = RemoteMarket(LiteApi(root, ApiTransport { request ->
            when (val path = request.url.removePrefix(root)) {
                "/v1/favorites" -> ApiResponse(200, """{"items":[]}""")
                "/v1/deals" -> ApiResponse(200, """{"items":[$card],"next_cursor":"next"}""")
                "/v1/deals?cursor=next" -> ApiResponse(200, """{"items":[$later]}""")
                else -> {
                    val id = path.removePrefix("/v1/spu/").toInt()
                    requested.add(id)
                    detailResponse(id)
                }
            }
        })) { now }
        assertEquals(2, market.offers("", OfferFilterState()).size)
        assertEquals(setOf(7, 8), requested)
    }

    @Test fun quoteFiltersRiskAndLegacyCardsStillResolveRealDetails() = runTest {
        for (filter in listOf(
            OfferFilterState(deliveryType = "卡密"),
            OfferFilterState(onlyVerified24h = true),
            OfferFilterState(minWarrantyDays = 14),
            OfferFilterState(maxBudget = 12.0),
            OfferFilterState(category = "风险观察"),
            OfferFilterState(),
        )) {
            val standard = if (filter == OfferFilterState()) deal else card
            val paths = mutableListOf<String>()
            val market = RemoteMarket(LiteApi(root, ApiTransport { request ->
                val path = request.url.removePrefix(root)
                paths += path
                when (path) {
                    "/v1/favorites", "/v1/deals?section=high_risk" -> ApiResponse(200, """{"items":[]}""")
                    "/v1/deals" -> ApiResponse(200, """{"items":[$standard]}""")
                    "/v1/spu/7" -> ApiResponse(200, detail(
                        quote(1100, extra = ""","warranty_days":14""").replace("直充", "cdk"),
                    ))
                    else -> error("Unexpected request: $path")
                }
            })) { now }
            val offers = market.offers("", filter)
            assertEquals(1, paths.count { it == "/v1/spu/7" })
            if (filter.category == "风险观察") assertTrue(offers.isEmpty())
            else assertEquals(11.0, offers.single().lowestInStockPrice, 0.0)
        }
    }

    private fun detailMarket(ids: IntRange, respond: (id: Int) -> ApiResponse): RemoteMarket {
        val items = ids.joinToString(",") { deal.replace("\"id\":7", "\"id\":$it") }
        return RemoteMarket(LiteApi(root, ApiTransport { req ->
            when (val path = req.url.removePrefix(root)) {
                "/v1/favorites" -> ApiResponse(200, """{"items":[]}""")
                "/v1/deals" -> ApiResponse(200, """{"items":[$items]}""")
                else -> respond(path.removePrefix("/v1/spu/").toInt())
            }
        })) { now }
    }

    private fun detailResponse(id: Int) = ApiResponse(200, detail()
        .replace("\"id\":7", "\"id\":$id")
        .replace("\"spu_id\":7", "\"spu_id\":$id"))

    @Test fun partialThrottlingKeepsSuccessfulAndRecoveredDetails() = runTest {
        val calls = mutableMapOf<Int, Int>()
        val market = detailMarket(1..5) { id ->
            val attempt = calls.merge(id, 1, Int::plus)
            when (id) {
                1 -> detailResponse(id)
                2 -> if (attempt == 1) ApiResponse(429) else detailResponse(id)
                3 -> ApiResponse(429)
                4 -> ApiResponse(404)
                else -> if (attempt == 1) ApiResponse(429) else ApiResponse(404)
            }
        }
        assertEquals(listOf("1", "2"), market.offers("", OfferFilterState()).map { it.spuId })
        assertEquals(mapOf(1 to 1, 2 to 2, 3 to 2, 4 to 1, 5 to 2), calls)
    }

    @Test fun entirelyThrottledPageReportsOriginalErrorRatherThanEmptyResults() = runTest {
        val calls = mutableMapOf<Int, Int>()
        val market = detailMarket(3..5) { id ->
            val attempt = calls.merge(id, 1, Int::plus)
            // ID 5 retries first (400 ms). A different mapped message on other
            // responses catches both losing the retry error and overwriting it later.
            if (id == 5 && attempt == 2) ApiResponse(429)
            else ApiResponse(429, """{"code":"invalid_invite"}""")
        }
        val error = runCatching { market.offers("", OfferFilterState()) }.exceptionOrNull()
        assertTrue(error is ServiceError)
        assertEquals(429, (error as ServiceError).status)
        assertEquals("请求过于频繁，请稍后重试", error.message)
        assertEquals(mapOf(3 to 2, 4 to 2, 5 to 2), calls)
    }

    @Test fun detailGoneOnRetryIsSkippedButOtherRetryErrorsPropagate() = runTest {
        var attempts = 0
        val gone = detailMarket(1..1) {
            ApiResponse(if (++attempts == 1) 429 else 404)
        }
        assertTrue(gone.offers("", OfferFilterState()).isEmpty())
        assertEquals(2, attempts)
        attempts = 0
        val unavailable = detailMarket(1..1) {
            ApiResponse(if (++attempts == 1) 429 else 503)
        }
        val error = runCatching { unavailable.offers("", OfferFilterState()) }.exceptionOrNull()
        assertEquals(503, (error as ServiceError).status)
        assertEquals(2, attempts)
    }

    @Test fun cancellingDuringThrottlingDelayDoesNotSendARetry() = runTest {
        val started = kotlinx.coroutines.CompletableDeferred<Unit>()
        var calls = 0
        val market = detailMarket(1..1) {
            calls++
            started.complete(Unit)
            ApiResponse(429)
        }
        val page = async { market.offers("", OfferFilterState()) }
        started.await()
        page.cancelAndJoin()
        assertTrue(page.isCancelled)
        assertEquals(1, calls)
    }

    @Test fun largeCatalogReusesDetailsUntilTargetedOrExplicitRefresh() = runTest {
        val calls = mutableMapOf<Int, Int>()
        val market = detailMarket(1..435) { id ->
            calls.merge(id, 1, Int::plus)
            detailResponse(id)
        }
        repeat(2) { assertEquals(435, market.offers("", OfferFilterState()).size) }
        assertEquals(setOf(1), calls.values.toSet())
        market.invalidateDetail("42")
        market.offers("", OfferFilterState())
        assertEquals(2, calls[42])
        assertEquals(436, calls.values.sum())
        market.refresh(RemoteMarket.RefreshTarget.MARKET)
        market.offers("", OfferFilterState())
        assertEquals(871, calls.values.sum())
    }

    @Test fun repositoryUsesRequestScopedPaginationAndOnlyFetchesMatchingDetails() = runBlocking {
        val counts = ConcurrentHashMap<String, Int>()
        val api = LiteApi(root, ApiTransport { req ->
            val path = req.url.removePrefix(root)
            counts.merge(path, 1, Int::plus)
            when (path) {
                "/v1/favorites" -> ApiResponse(200, """{"items":[]}""")
                "/v1/deals" -> ApiResponse(200, """{"items":[],"next_cursor":"page + two"}""")
                "/v1/deals?cursor=page%20%2B%20two" -> ApiResponse(200, """{"items":[$deal]}""")
                "/v1/spu/7" -> ApiResponse(200, detail())
                "/v1/spu/7/history" -> ApiResponse(200, history)
                else -> error("Unexpected path")
            }
        }, token(now))
        val market = RemoteMarket(api) { now }
        assertTrue(market.offers("无此名称", OfferFilterState()).isEmpty())
        assertNull(counts["/v1/spu/7"])
        val found = market.offers("月卡", OfferFilterState()).single()
        assertEquals(9.87, found.lowestInStockPrice, 0.0001)
        assertEquals(9.45, market.history("7")!!.points90d.single().minPrice, 0.0001)
        assertEquals(1, counts["/v1/spu/7"])
        assertEquals(1, counts["/v1/deals"])
        assertNull(counts["/v1/spu/7/history"])
    }
}
