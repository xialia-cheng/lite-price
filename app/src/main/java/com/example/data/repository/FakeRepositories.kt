package com.example.data.repository

import android.content.Context
import com.example.data.model.AppFontMode
import com.example.data.model.AppThemeMode
import com.example.data.model.AppUpdateInfo
import com.example.data.model.EligibilityStatus
import com.example.data.model.FavoriteOfferItem
import com.example.data.model.LatencyCheckResult
import com.example.data.model.LocalRelayKey
import com.example.data.model.OfferDetail
import com.example.data.model.OfferFilterState
import com.example.data.model.OfferSortMode
import com.example.data.model.OfferSummary
import com.example.data.model.OfficialPriceBenchmark
import com.example.data.model.PriceHistoryPoint
import com.example.data.model.PriceHistorySeries
import com.example.data.model.PurchasedOrderItem
import com.example.data.model.QuickTabId
import com.example.data.model.QuoteItem
import com.example.data.model.RelaySite
import com.example.data.model.RiskLevel
import com.example.data.model.SourceLatencyItem
import com.example.data.model.StockStatus
import com.example.data.model.StudentPerk
import com.example.data.model.UserAccount
import com.example.data.security.LocalRelayKeyStore
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.round
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.withContext

class FakeAuthRepository : AuthRepository {

    private val _currentUser = MutableStateFlow<UserAccount?>(
        UserAccount(
            email = "lin@example.com",
            role = "user",
            sessionDaysRemaining = 29,
            tokenIssuedAt = "2026-12-12 21:15",
        ),
    )
    override val currentUser: StateFlow<UserAccount?> = _currentUser.asStateFlow()

    private var storedPassword: String = "Pass1234"
    private val validInviteCodes = mutableSetOf("INV-2026-ALPHA", "PRIVATE-V1-88", "LIN-FRIEND-01")

    override suspend fun login(email: String, password: String): Result<UserAccount> = runCatching {
        delay(350)
        val trimmedEmail = email.trim()
        require(trimmedEmail.contains("@") && trimmedEmail.contains(".")) { "请输入有效的邮箱地址" }
        require(password.length >= 6) { "密码长度至少为 6 位" }
        val role = if (trimmedEmail.startsWith("admin", ignoreCase = true)) "admin" else "user"
        val account = UserAccount(
            email = trimmedEmail,
            role = role,
            sessionDaysRemaining = 30,
            tokenIssuedAt = "2026-12-13 08:40",
        )
        _currentUser.value = account
        account
    }

    override suspend fun registerWithInviteCode(
        email: String,
        password: String,
        inviteCode: String,
    ): Result<UserAccount> = runCatching {
        delay(450)
        val trimmedEmail = email.trim()
        val trimmedCode = inviteCode.trim().uppercase()
        require(trimmedEmail.contains("@") && trimmedEmail.contains(".")) { "请输入有效的邮箱地址" }
        require(password.length >= 8) { "注册密码需不少于 8 位字符" }
        require(trimmedCode.isNotEmpty()) { "私人内测制必须填写邀请码" }
        if (trimmedCode.length < 6) {
            throw IllegalArgumentException("邀请码格式无效或已达到原子扣减上限")
        }
        validInviteCodes.remove(trimmedCode)
        storedPassword = password
        val account = UserAccount(
            email = trimmedEmail,
            role = "user",
            sessionDaysRemaining = 30,
            tokenIssuedAt = "2026-12-13 08:45",
        )
        _currentUser.value = account
        account
    }

    override suspend fun sendResetCode(email: String): Result<String> = runCatching {
        delay(350)
        val trimmedEmail = email.trim()
        require(trimmedEmail.contains("@") && trimmedEmail.contains(".")) { "请输入有效的邮箱地址" }
        ANTI_ENUMERATION_RESET_NOTICE
    }

    override suspend fun confirmResetPassword(
        email: String,
        code: String,
        newPassword: String,
    ): Result<Unit> = runCatching {
        delay(400)
        require(email.trim().contains("@")) { "请输入有效的邮箱地址" }
        require(code.trim().length == 6 && code.trim().all { it.isDigit() }) { "请输入 6 位数字验证码" }
        require(newPassword.length >= 8) { "新密码长度不能少于 8 位" }
        storedPassword = newPassword
    }

    override suspend fun changePassword(oldPassword: String, newPassword: String): Result<Unit> =
        runCatching {
            delay(350)
            require(oldPassword.isNotEmpty()) { "请输入当前密码" }
            require(newPassword.length >= 8) { "新密码长度不能少于 8 位" }
            require(oldPassword != newPassword) { "新密码不能与旧密码相同" }
            storedPassword = newPassword
        }

    override suspend fun deleteAccount(): Result<Unit> = runCatching {
        delay(450)
        _currentUser.value = null
    }

    override suspend fun logout(): Result<Unit> = runCatching {
        delay(200)
        _currentUser.value = null
    }

    override fun debugSkipLogin() {
        _currentUser.value = UserAccount(
            email = "lin@example.com",
            role = "user",
            sessionDaysRemaining = 29,
            tokenIssuedAt = "2026-12-12 21:15",
        )
    }

    companion object {
        const val ANTI_ENUMERATION_RESET_NOTICE =
            "若该邮箱已注册，6 位验证码已发送至您的邮箱，10 分钟内有效，每日限 5 次，输错 5 次作废"
    }
}

internal fun OfferDetail.filteredSummary(filter: OfferFilterState): OfferSummary? {
    val delivery = when (filter.deliveryType) {
        null, "全部" -> null
        "官方直充" -> "直充"
        "官方卡密" -> "卡密"
        "独享代充" -> "代充"
        else -> filter.deliveryType
    }
    val matches = quotes.filter { quote ->
        !quote.sponsored && !quote.selfOperated &&
            (delivery == null || quote.deliveryType == delivery) &&
            (!filter.onlyInStock || quote.stockStatus == StockStatus.IN_STOCK) &&
            quote.warrantyDays >= filter.minWarrantyDays &&
            (filter.maxBudget == null || quote.totalPrice <= filter.maxBudget)
    }
    if (matches.isEmpty()) return null

    val stocked = matches.filter { it.stockStatus == StockStatus.IN_STOCK }
    // With onlyInStock enabled, matches can never contain an unavailable quote.
    val prices = stocked.ifEmpty { matches }.map { it.totalPrice }.sorted()
    val middle = prices.size / 2
    val median = if (prices.size % 2 == 1) prices[middle] else (prices[middle - 1] + prices[middle]) / 2
    val lowest = prices.first()
    val daily = when {
        summary.lowestInStockPrice <= 0.0 -> 0.0
        lowest == summary.lowestInStockPrice -> summary.dailyEquivalentPrice
        else -> lowest * (summary.dailyEquivalentPrice / summary.lowestInStockPrice)
    }
    return summary.copy(
        lowestInStockPrice = lowest,
        dailyEquivalentPrice = daily,
        inStockChannelCount = stocked.size,
        medianPrice = median,
    )
}

class FakePriceRepository : PriceRepository {
    // Anchor the demo series to the fixture date, independent of device time and locale.
    private val sampleEnd = LocalDate.of(2026, 12, 13)
    private val dayFormat = DateTimeFormatter.ofPattern("MM-dd", Locale.ROOT)

    override fun observePriceHistory(spuId: String): Flow<PriceHistorySeries?> =
        _detailsMap.map { it[spuId]?.summary }
            .distinctUntilChanged()
            .map { offer ->
                if (offer == null || offer.lowestInStockPrice <= 0) return@map null
                val current = offer.lowestInStockPrice
                val low = minOf(current, offer.history30dLowPrice)
                val phase = spuId.hashCode().mod(31)
                val points = List(90) { index ->
                    val ago = 89 - index
                    val wave = 0.5 + 0.3 * sin((index + phase) * 0.31) + 0.2 * sin(index * 0.87 + phase)
                    val price = when (ago) {
                        0 -> current
                        10 + phase % 17 -> low
                        else -> round(low * (1 + wave * 0.105 - if (ago >= 30) 0.035 else 0.0) * 100) / 100
                    }
                    val mean = round(price * (1.04 + 0.02 * wave) * 100) / 100
                    PriceHistoryPoint(sampleEnd.minusDays(ago.toLong()).format(dayFormat), price, mean)
                }
                PriceHistorySeries(spuId, offer.dailyEquivalentPrice / current, points)
            }


    private val _detailsMap = MutableStateFlow(seedOfferDetails())
    private val _favoriteBaselines = MutableStateFlow(
        mapOf(
            "spu-chatgpt-plus-1m" to 154.00, // current 146.00 -> -8.00 (降价绿)
            "spu-claude-pro-1m" to 150.50,   // current 155.00 -> +4.50 (涨价红)
            "spu-baidu-svip-12m" to 188.00,  // current 176.00 -> -12.00 (降价绿)
        ),
    )
    private val _relaySites = MutableStateFlow(seedRelaySites())
    private val _officialBenchmarks = MutableStateFlow(seedOfficialBenchmarks())
    private val _purchasedOrders = MutableStateFlow(seedPurchasedOrders())
    private val _sourceLatencies = MutableStateFlow(seedSourceLatencies())

    override fun observeOffers(query: String, filter: OfferFilterState): Flow<List<OfferSummary>> {
        return _detailsMap.map { map ->
            val q = query.trim().lowercase()
            val filtered = map.values.mapNotNull { detail ->
                val offer = detail.summary
                val matchesQuery = q.isEmpty() ||
                    offer.title.lowercase().contains(q) ||
                    offer.category.lowercase().contains(q) ||
                    offer.specBadge.lowercase().contains(q)
                val matchesCategory = when (filter.category) {
                    "全部" -> true
                    "★ 收藏" -> offer.isFavorite
                    "网盘" -> offer.category.startsWith("网盘")
                    else -> offer.category == filter.category
                }
                if (!matchesQuery || !matchesCategory ||
                    (filter.hideNonStandard && offer.isNonStandard) ||
                    (filter.onlyVerified24h && offer.verifiedMinutesAgo > 24 * 60)
                ) return@mapNotNull null
                detail.filteredSummary(filter)
            }

            when (filter.sortMode) {
                OfferSortMode.TRUSTED_DEFAULT -> filtered.sortedWith(
                    compareBy<OfferSummary> { it.isNonStandard }
                        .thenBy { it.verifiedMinutesAgo }
                        .thenBy { it.lowestInStockPrice },
                )

                OfferSortMode.LOWEST_TOTAL_PRICE -> filtered.sortedBy { it.lowestInStockPrice }
                OfferSortMode.LOWEST_DAILY_PRICE -> filtered.sortedBy { it.dailyEquivalentPrice }
            }
        }
    }

    override fun observeOfferDetail(spuId: String): Flow<OfferDetail?> {
        return _detailsMap.map { it[spuId] }
    }

    override suspend fun toggleFavorite(spuId: String): Result<Boolean> = runCatching {
        var newFavoriteState = false
        _detailsMap.update { map ->
            val detail = map[spuId] ?: return@update map
            newFavoriteState = !detail.summary.isFavorite
            val updated = detail.copy(
                summary = detail.summary.copy(isFavorite = newFavoriteState),
            )
            map + (spuId to updated)
        }
        _favoriteBaselines.update { baselines ->
            val currentPrice = _detailsMap.value[spuId]?.summary?.lowestInStockPrice ?: 0.0
            if (newFavoriteState) {
                if (baselines.containsKey(spuId)) baselines else baselines + (spuId to currentPrice)
            } else {
                baselines - spuId
            }
        }
        newFavoriteState
    }

    override fun observeFavoritesWithPriceDelta(): Flow<List<FavoriteOfferItem>> {
        return combine(_detailsMap, _favoriteBaselines) { map, baselines ->
            map.values
                .map { it.summary }
                .filter { it.isFavorite }
                .map { summary ->
                    val baseline = baselines[summary.spuId] ?: summary.lowestInStockPrice
                    val delta = ((summary.lowestInStockPrice - baseline) * 100.0).roundToInt() / 100.0
                    FavoriteOfferItem(
                        summary = summary,
                        savedBaselinePrice = baseline,
                        priceDelta = delta,
                    )
                }
        }
    }

    override suspend fun refreshFavoritesSnapshot(): Result<Unit> = runCatching {
        delay(450)
        // Simulate subtle live market price update on refresh while keeping determinism
        _detailsMap.update { map ->
            val current = map["spu-chatgpt-plus-1m"] ?: return@update map
            val nextPrice = if (current.summary.lowestInStockPrice == 146.00) 144.80 else 146.00
            val nextDaily = ((nextPrice / 30.0) * 100.0).roundToInt() / 100.0
            val updatedQuotes = current.quotes.mapIndexed { idx, quote ->
                if (idx == 0) quote.copy(totalPrice = nextPrice, verifiedAt = "刚刚核验") else quote
            }
            map + (
                "spu-chatgpt-plus-1m" to current.copy(
                    summary = current.summary.copy(
                        lowestInStockPrice = nextPrice,
                        dailyEquivalentPrice = nextDaily,
                        verifiedMinutesAgo = 1,
                    ),
                    quotes = updatedQuotes,
                )
            )
        }
    }

    override fun observeRelaySites(onlyFeatured: Boolean): Flow<List<RelaySite>> {
        return _relaySites.map { list ->
            list.filter { site ->
                if (onlyFeatured) {
                    site.isAvailable && site.uptimePercent >= 99.0 && site.listedDays >= 30
                } else {
                    true
                }
            }.sortedBy { it.effectiveRatio }
        }
    }

    override fun observeOfficialPriceBenchmarks(): Flow<List<OfficialPriceBenchmark>> =
        _officialBenchmarks.asStateFlow()

    override fun observePurchasedOrders(): Flow<List<PurchasedOrderItem>> =
        _purchasedOrders.asStateFlow()

    override fun observeSourceLatencies(): Flow<List<SourceLatencyItem>> =
        _sourceLatencies.asStateFlow()

    override suspend fun pingAllSources(): Result<Unit> = runCatching {
        delay(280)
        _sourceLatencies.update { list ->
            list.mapIndexed { idx, item ->
                val jitter = when (idx) {
                    0 -> if (item.latencyMs == 38) 34 else 38
                    1 -> if (item.latencyMs == 52) 47 else 52
                    else -> if (item.latencyMs == 118) 96 else 118
                }
                item.copy(latencyMs = jitter, checkedAtLabel = "刚刚测速")
            }
        }
    }

    private fun seedOfferDetails(): Map<String, OfferDetail> {
        val list = listOf(
            OfferDetail(
                summary = OfferSummary(
                    spuId = "spu-chatgpt-plus-1m",
                    title = "ChatGPT Plus 月付会员",
                    category = "AI订阅",
                    specBadge = "独享·直充",
                    isNonStandard = false,
                    riskLevel = RiskLevel.LOW,
                    lowestInStockPrice = 146.00,
                    dailyEquivalentPrice = 4.87,
                    inStockChannelCount = 5,
                    medianPrice = 154.00,
                    history30dLowPrice = 142.50,
                    warrantyDays = 30,
                    verifiedMinutesAgo = 6,
                    isFavorite = true,
                ),
                quotes = listOf(
                    QuoteItem(
                        quoteId = "q-gpt-1",
                        channelName = "链动小铺官方直充",
                        totalPrice = 146.00,
                        basePrice = 141.80,
                        feeDescription = "含通道手续费 ¥4.20",
                        deliveryType = "直充",
                        warrantyDays = 30,
                        stockStatus = StockStatus.IN_STOCK,
                        sourcePlatform = "链动小铺",
                        collectedAt = "12-13 08:32",
                        verifiedAt = "12-13 08:39",
                        sponsored = false,
                        selfOperated = false,
                        sourceUrl = "https://example.com/channels/liandong-gpt",
                    ),
                    QuoteItem(
                        quoteId = "q-gpt-2",
                        channelName = "AI价网核验渠道",
                        totalPrice = 149.90,
                        basePrice = 149.90,
                        feeDescription = "免手续费 · 美区原生卡结算",
                        deliveryType = "代充",
                        warrantyDays = 30,
                        stockStatus = StockStatus.IN_STOCK,
                        sourcePlatform = "AI价网",
                        collectedAt = "12-13 08:20",
                        verifiedAt = "12-13 08:35",
                        sponsored = false,
                        selfOperated = false,
                        sourceUrl = "https://example.com/channels/aijia-gpt",
                    ),
                    QuoteItem(
                        quoteId = "q-gpt-3",
                        channelName = "星海严选直充（自营）",
                        totalPrice = 152.00,
                        basePrice = 148.50,
                        feeDescription = "含质保服务费 ¥3.50",
                        deliveryType = "直充",
                        warrantyDays = 30,
                        stockStatus = StockStatus.IN_STOCK,
                        sourcePlatform = "星海严选",
                        collectedAt = "12-13 07:55",
                        verifiedAt = "12-13 08:10",
                        sponsored = false,
                        selfOperated = true,
                        sourceUrl = "https://example.com/channels/xinghai-gpt",
                    ),
                    QuoteItem(
                        quoteId = "q-gpt-4",
                        channelName = "极客代充老店",
                        totalPrice = 158.00,
                        basePrice = 158.00,
                        feeDescription = "含汇损折算",
                        deliveryType = "代充",
                        warrantyDays = 30,
                        stockStatus = StockStatus.STALE_14D_DOWNGRADED,
                        sourcePlatform = "独立小店",
                        collectedAt = "11-26 14:10",
                        verifiedAt = "11-26 14:10",
                        sponsored = false,
                        selfOperated = false,
                        sourceUrl = "https://example.com/channels/geek-gpt",
                    ),
                    QuoteItem(
                        quoteId = "q-gpt-5",
                        channelName = "蓝鲸数字卡密",
                        totalPrice = 162.00,
                        basePrice = 162.00,
                        feeDescription = "无附加费",
                        deliveryType = "卡密",
                        warrantyDays = 30,
                        stockStatus = StockStatus.OUT_OF_STOCK,
                        sourcePlatform = "蓝鲸卡盟",
                        collectedAt = "12-13 06:00",
                        verifiedAt = "12-13 06:05",
                        sponsored = false,
                        selfOperated = false,
                        sourceUrl = "https://example.com/channels/whale-gpt",
                    ),
                ),
                highRiskCredentialRange = "¥68.00 ~ ¥95.00",
                highRiskCredentialNotice = "成品号、共享账号、临时邮箱或逆向令牌存在较高封号、掉订阅及隐私泄露风险，本系统仅作行情区间观察记录，不纳入推荐排序，亦不提供任何购买指引或外链跳转。",
            ),
            OfferDetail(
                summary = OfferSummary(
                    spuId = "spu-claude-pro-1m",
                    title = "Claude Pro 独享月度订阅",
                    category = "AI订阅",
                    specBadge = "独享·直充",
                    isNonStandard = false,
                    riskLevel = RiskLevel.LOW,
                    lowestInStockPrice = 155.00,
                    dailyEquivalentPrice = 5.17,
                    inStockChannelCount = 4,
                    medianPrice = 162.00,
                    history30dLowPrice = 149.00,
                    warrantyDays = 30,
                    verifiedMinutesAgo = 11,
                    isFavorite = true,
                ),
                quotes = listOf(
                    QuoteItem(
                        quoteId = "q-claude-1",
                        channelName = "AI价网核验渠道",
                        totalPrice = 155.00,
                        basePrice = 150.00,
                        feeDescription = "含 Apple Pay 通道费 ¥5.00",
                        deliveryType = "直充",
                        warrantyDays = 30,
                        stockStatus = StockStatus.IN_STOCK,
                        sourcePlatform = "AI价网",
                        collectedAt = "12-13 08:28",
                        verifiedAt = "12-13 08:34",
                        sponsored = false,
                        selfOperated = false,
                        sourceUrl = "https://example.com/channels/aijia-claude",
                    ),
                    QuoteItem(
                        quoteId = "q-claude-2",
                        channelName = "链动小铺官方直充",
                        totalPrice = 161.50,
                        basePrice = 157.50,
                        feeDescription = "含手续费 ¥4.00",
                        deliveryType = "代充",
                        warrantyDays = 30,
                        stockStatus = StockStatus.IN_STOCK,
                        sourcePlatform = "链动小铺",
                        collectedAt = "12-13 08:12",
                        verifiedAt = "12-13 08:25",
                        sponsored = false,
                        selfOperated = false,
                        sourceUrl = "https://example.com/channels/liandong-claude",
                    ),
                    QuoteItem(
                        quoteId = "q-claude-3",
                        channelName = "云端订阅站",
                        totalPrice = 168.00,
                        basePrice = 168.00,
                        feeDescription = "采集接口超时，价格待复核",
                        deliveryType = "代充",
                        warrantyDays = 30,
                        stockStatus = StockStatus.FETCH_FAILED,
                        sourcePlatform = "云端站",
                        collectedAt = "12-13 04:15",
                        verifiedAt = "12-12 22:00",
                        sponsored = false,
                        selfOperated = false,
                        sourceUrl = "https://example.com/channels/cloud-claude",
                    ),
                ),
                highRiskCredentialRange = "¥72.00 ~ ¥108.00",
                highRiskCredentialNotice = "成品号与共享池账号极易触发 Anthropic 风控封禁，且无法保障对话记录隐私。此区间仅供识别异常低价参考，严禁作为推荐渠道。",
            ),
            OfferDetail(
                summary = OfferSummary(
                    spuId = "spu-cursor-pro-1m",
                    title = "Cursor Pro 开发者月付",
                    category = "AI订阅",
                    specBadge = "独享·代充",
                    isNonStandard = false,
                    riskLevel = RiskLevel.LOW,
                    lowestInStockPrice = 142.00,
                    dailyEquivalentPrice = 4.73,
                    inStockChannelCount = 3,
                    medianPrice = 148.00,
                    history30dLowPrice = 139.00,
                    warrantyDays = 30,
                    verifiedMinutesAgo = 18,
                    isFavorite = false,
                ),
                quotes = listOf(
                    QuoteItem(
                        quoteId = "q-cursor-1",
                        channelName = "DevPay 合规代充",
                        totalPrice = 142.00,
                        basePrice = 138.00,
                        feeDescription = "含 Stripe 汇兑费 ¥4.00",
                        deliveryType = "代充",
                        warrantyDays = 30,
                        stockStatus = StockStatus.IN_STOCK,
                        sourcePlatform = "DevPay",
                        collectedAt = "12-13 08:18",
                        verifiedAt = "12-13 08:27",
                        sponsored = false,
                        selfOperated = false,
                        sourceUrl = "https://example.com/channels/devpay-cursor",
                    ),
                    QuoteItem(
                        quoteId = "q-cursor-2",
                        channelName = "链动小铺官方直充",
                        totalPrice = 148.00,
                        basePrice = 145.00,
                        feeDescription = "含手续费 ¥3.00",
                        deliveryType = "直充",
                        warrantyDays = 30,
                        stockStatus = StockStatus.IN_STOCK,
                        sourcePlatform = "链动小铺",
                        collectedAt = "12-13 08:05",
                        verifiedAt = "12-13 08:20",
                        sponsored = true,
                        selfOperated = false,
                        sourceUrl = "https://example.com/channels/liandong-cursor",
                    ),
                ),
                highRiskCredentialRange = "¥35.00 ~ ¥58.00",
                highRiskCredentialNotice = "低价 Cursor 成品试用号多为批量注册机器号，存在中途失效风险。仅作行情观察，不提供任何外链。",
            ),
            OfferDetail(
                summary = OfferSummary(
                    spuId = "spu-chatgpt-carpool-7d",
                    title = "ChatGPT Plus 5人拼车体验车位",
                    category = "AI订阅",
                    specBadge = "非标·车位·7天短质保",
                    isNonStandard = true,
                    riskLevel = RiskLevel.MEDIUM,
                    lowestInStockPrice = 19.80,
                    dailyEquivalentPrice = 2.83,
                    inStockChannelCount = 2,
                    medianPrice = 24.50,
                    history30dLowPrice = 18.00,
                    warrantyDays = 7,
                    verifiedMinutesAgo = 24,
                    isFavorite = false,
                ),
                quotes = listOf(
                    QuoteItem(
                        quoteId = "q-pool-1",
                        channelName = "蜜糖合租拼车",
                        totalPrice = 19.80,
                        basePrice = 19.80,
                        feeDescription = "7天周期 · 5人共享额度",
                        deliveryType = "车位",
                        warrantyDays = 7,
                        stockStatus = StockStatus.IN_STOCK,
                        sourcePlatform = "蜜糖合租",
                        collectedAt = "12-13 08:15",
                        verifiedAt = "12-13 08:21",
                        sponsored = false,
                        selfOperated = false,
                        sourceUrl = "https://example.com/channels/carpool-1",
                    ),
                    QuoteItem(
                        quoteId = "q-pool-2",
                        channelName = "银河合租车位",
                        totalPrice = 24.50,
                        basePrice = 23.00,
                        feeDescription = "含车位押金折算 ¥1.50",
                        deliveryType = "车位",
                        warrantyDays = 7,
                        stockStatus = StockStatus.IN_STOCK,
                        sourcePlatform = "银河合租",
                        collectedAt = "12-13 07:50",
                        verifiedAt = "12-13 08:05",
                        sponsored = false,
                        selfOperated = false,
                        sourceUrl = "https://example.com/channels/carpool-2",
                    ),
                ),
                highRiskCredentialRange = "¥9.90 ~ ¥15.00",
                highRiskCredentialNotice = "非标日抛/短效合租易出现并发限流与掉线，已自动标记为非标风险项，可在筛选面板中一键隐藏。",
            ),
            OfferDetail(
                summary = OfferSummary(
                    spuId = "spu-baidu-svip-12m",
                    title = "百度网盘 SVIP 超级会员年卡",
                    category = "网盘会员",
                    specBadge = "官方直充·365天",
                    isNonStandard = false,
                    riskLevel = RiskLevel.LOW,
                    lowestInStockPrice = 176.00,
                    dailyEquivalentPrice = 0.48,
                    inStockChannelCount = 6,
                    medianPrice = 186.00,
                    history30dLowPrice = 169.00,
                    warrantyDays = 365,
                    verifiedMinutesAgo = 9,
                    isFavorite = true,
                ),
                quotes = listOf(
                    QuoteItem(
                        quoteId = "q-bd-1",
                        channelName = "官方授权直充通道",
                        totalPrice = 176.00,
                        basePrice = 176.00,
                        feeDescription = "手机号直充 · 无额外手续费",
                        deliveryType = "直充",
                        warrantyDays = 365,
                        stockStatus = StockStatus.IN_STOCK,
                        sourcePlatform = "权益直供",
                        collectedAt = "12-13 08:30",
                        verifiedAt = "12-13 08:36",
                        sponsored = false,
                        selfOperated = false,
                        sourceUrl = "https://example.com/channels/baidu-svip",
                    ),
                    QuoteItem(
                        quoteId = "q-bd-2",
                        channelName = "极速卡密官方激活码",
                        totalPrice = 182.00,
                        basePrice = 182.00,
                        feeDescription = "官方兑换码 · 支持多端",
                        deliveryType = "卡密",
                        warrantyDays = 365,
                        stockStatus = StockStatus.IN_STOCK,
                        sourcePlatform = "数字权益仓",
                        collectedAt = "12-13 08:10",
                        verifiedAt = "12-13 08:20",
                        sponsored = false,
                        selfOperated = false,
                        sourceUrl = "https://example.com/channels/baidu-code",
                    ),
                ),
                highRiskCredentialRange = null,
                highRiskCredentialNotice = "网盘会员建议始终通过官方手机号直充或正规兑换码获取，切勿使用共享下载器或租号服务。",
            ),
            OfferDetail(
                summary = OfferSummary(
                    spuId = "spu-quark-svip-12m",
                    title = "夸克网盘 SVIP 年卡 6TB",
                    category = "网盘会员",
                    specBadge = "官方卡密·365天",
                    isNonStandard = false,
                    riskLevel = RiskLevel.LOW,
                    lowestInStockPrice = 118.00,
                    dailyEquivalentPrice = 0.32,
                    inStockChannelCount = 4,
                    medianPrice = 128.00,
                    history30dLowPrice = 109.00,
                    warrantyDays = 365,
                    verifiedMinutesAgo = 14,
                    isFavorite = false,
                ),
                quotes = listOf(
                    QuoteItem(
                        quoteId = "q-qk-1",
                        channelName = "阿里生态授权直充",
                        totalPrice = 118.00,
                        basePrice = 118.00,
                        feeDescription = "免手续费 · 秒到账",
                        deliveryType = "直充",
                        warrantyDays = 365,
                        stockStatus = StockStatus.IN_STOCK,
                        sourcePlatform = "权益直供",
                        collectedAt = "12-13 08:22",
                        verifiedAt = "12-13 08:31",
                        sponsored = false,
                        selfOperated = false,
                        sourceUrl = "https://example.com/channels/quark-direct",
                    ),
                    QuoteItem(
                        quoteId = "q-qk-2",
                        channelName = "云仓官方兑换卡密",
                        totalPrice = 124.50,
                        basePrice = 124.50,
                        feeDescription = "官方卡密 · 30天内兑换有效",
                        deliveryType = "卡密",
                        warrantyDays = 365,
                        stockStatus = StockStatus.IN_STOCK,
                        sourcePlatform = "云仓卡券",
                        collectedAt = "12-13 07:45",
                        verifiedAt = "12-13 08:15",
                        sponsored = false,
                        selfOperated = false,
                        sourceUrl = "https://example.com/channels/quark-card",
                    ),
                ),
                highRiskCredentialRange = null,
                highRiskCredentialNotice = "夸克网盘官方活动季常有联名立减，本页面仅采集合规可核验直充及卡密通道。",
            ),
            OfferDetail(
                summary = OfferSummary(
                    spuId = "spu-wps-pro-12m",
                    title = "WPS 超级会员 Pro 年卡",
                    category = "影音办公",
                    specBadge = "官方直充·365天",
                    isNonStandard = false,
                    riskLevel = RiskLevel.LOW,
                    lowestInStockPrice = 138.00,
                    dailyEquivalentPrice = 0.38,
                    inStockChannelCount = 5,
                    medianPrice = 149.00,
                    history30dLowPrice = 129.00,
                    warrantyDays = 365,
                    verifiedMinutesAgo = 20,
                    isFavorite = false,
                ),
                quotes = listOf(
                    QuoteItem(
                        quoteId = "q-wps-1",
                        channelName = "金山授权直充渠道",
                        totalPrice = 138.00,
                        basePrice = 138.00,
                        feeDescription = "手机号直充 · 含 365G 云空间",
                        deliveryType = "直充",
                        warrantyDays = 365,
                        stockStatus = StockStatus.IN_STOCK,
                        sourcePlatform = "WPS 授权商",
                        collectedAt = "12-13 08:08",
                        verifiedAt = "12-13 08:25",
                        sponsored = false,
                        selfOperated = false,
                        sourceUrl = "https://example.com/channels/wps-pro",
                    ),
                    QuoteItem(
                        quoteId = "q-wps-2",
                        channelName = "办公权益兑换码",
                        totalPrice = 145.00,
                        basePrice = 145.00,
                        feeDescription = "官方卡密 · 无附加费",
                        deliveryType = "卡密",
                        warrantyDays = 365,
                        stockStatus = StockStatus.IN_STOCK,
                        sourcePlatform = "数码权益社",
                        collectedAt = "12-13 07:30",
                        verifiedAt = "12-13 08:00",
                        sponsored = false,
                        selfOperated = false,
                        sourceUrl = "https://example.com/channels/wps-card",
                    ),
                ),
                highRiskCredentialRange = "¥48.00 ~ ¥66.00",
                highRiskCredentialNotice = "低价企业版子席位存在管理员随时踢出及云文档权限失控风险，仅作区间观察，不提供跳转。",
            ),
        )
        return list.associate { detail ->
            val count = detail.quotes.count {
                it.stockStatus == StockStatus.IN_STOCK && !it.sponsored && !it.selfOperated
            }
            detail.summary.spuId to detail.copy(summary = detail.summary.copy(inStockChannelCount = count))
        }
    }

    private fun seedRelaySites(): List<RelaySite> = listOf(
        RelaySite(
            siteId = "relay-stardust",
            name = "星尘中转站 (Stardust API)",
            isAvailable = true,
            uptimePercent = 99.8,
            listedDays = 186,
            rechargeRate = 1.85,
            minGroupRatio = 1.0,
            effectiveRatio = 1.85,
            isDefaultRateUnverified = false,
            hasInvalidModelRatio375 = false,
            supportedModelCount = 142,
            updatedMinutesAgo = 5,
            isSponsoredOrSelfOperated = false,
        ),
        RelaySite(
            siteId = "relay-aurora",
            name = "极光算力聚合 (Aurora Hub)",
            isAvailable = true,
            uptimePercent = 99.4,
            listedDays = 94,
            rechargeRate = 2.40,
            minGroupRatio = 0.80,
            effectiveRatio = 1.92,
            isDefaultRateUnverified = false,
            hasInvalidModelRatio375 = false,
            supportedModelCount = 118,
            updatedMinutesAgo = 9,
            isSponsoredOrSelfOperated = false,
        ),
        RelaySite(
            siteId = "relay-nebula-375",
            name = "星云直连网关 (Nebula Relay)",
            isAvailable = true,
            uptimePercent = 99.2,
            listedDays = 68,
            rechargeRate = 3.20,
            minGroupRatio = 1.0,
            effectiveRatio = 3.20,
            isDefaultRateUnverified = false,
            hasInvalidModelRatio375 = true,
            supportedModelCount = 86,
            updatedMinutesAgo = 12,
            isSponsoredOrSelfOperated = true,
        ),
        RelaySite(
            siteId = "relay-default-73",
            name = "微风开放中转 (Breeze OpenAPI)",
            isAvailable = true,
            uptimePercent = 97.6,
            listedDays = 21,
            rechargeRate = 7.30,
            minGroupRatio = 0.0, // 0 treated as 1.0 -> 7.30 * 1.0 = 7.30
            effectiveRatio = 7.30,
            isDefaultRateUnverified = true,
            hasInvalidModelRatio375 = false,
            supportedModelCount = 64,
            updatedMinutesAgo = 35,
            isSponsoredOrSelfOperated = false,
        ),
    )

    private fun seedOfficialBenchmarks(): List<OfficialPriceBenchmark> = listOf(
        OfficialPriceBenchmark(
            id = "msrp-openai-plus",
            serviceName = "OpenAI ChatGPT Plus / GPT-4o API",
            regionLabel = "美区官网直订 · USD",
            officialPriceText = "$20.00 / 月",
            rmbReferenceText = "按 7.25 汇率折合 ¥145.00 · API $2.5/$10 百万Token",
            billingNote = "支持美区 Apple Pay / 境外 Visa，不含州税约 0%~8.8%",
            tagText = "官方原价基准",
        ),
        OfficialPriceBenchmark(
            id = "msrp-claude-pro",
            serviceName = "Anthropic Claude Pro / Sonnet API",
            regionLabel = "美区官网 / App Store · USD",
            officialPriceText = "$20.00 / 月",
            rmbReferenceText = "折合 ¥145.00 · Sonnet 官价 $3.00/$15.00 百万Token",
            billingNote = "官网直订风控严格，App Store 订阅渠道更稳定",
            tagText = "AI 订阅对照",
        ),
        OfficialPriceBenchmark(
            id = "msrp-baidu-wps",
            serviceName = "百度网盘 SVIP / WPS Pro 连续包年",
            regionLabel = "中国大陆官方刊例价 · CNY",
            officialPriceText = "¥298 / ¥248 年",
            rmbReferenceText = "大促渠道合规直充常落于 ¥138 ~ ¥176 区间",
            billingNote = "用于识别非标低价与引流报价（低于 0.1x 基准价自动剔除）",
            tagText = "国内会员刊例",
        ),
    )

    private fun seedPurchasedOrders(): List<PurchasedOrderItem> = listOf(
        PurchasedOrderItem(
            orderId = "ord-20261201",
            productTitle = "ChatGPT Plus 月付会员（独享·直充）",
            paidPrice = 146.00,
            channelName = "链动小铺官方直充",
            remainingDays = 18,
            statusLabel = "质保生效中",
        ),
        PurchasedOrderItem(
            orderId = "ord-20261115",
            productTitle = "百度网盘 SVIP 超级会员年卡",
            paidPrice = 176.00,
            channelName = "官方授权直充通道",
            remainingDays = 337,
            statusLabel = "官方年卡保障",
        ),
        PurchasedOrderItem(
            orderId = "ord-20261205",
            productTitle = "Cursor Pro 开发者月付（独享·代充）",
            paidPrice = 142.00,
            channelName = "DevPay 合规代充",
            remainingDays = 22,
            statusLabel = "即将进入续费观察期",
        ),
    )

    private fun seedSourceLatencies(): List<SourceLatencyItem> = listOf(
        SourceLatencyItem(
            sourceId = "src-stardust",
            sourceName = "星尘中转站 (Stardust API)",
            categoryLabel = "精选 API 中转 · 可用率 99.8%",
            isOnline = true,
            latencyMs = 38,
            uptimeText = "近 30 天在线 99.8%",
            checkedAtLabel = "2 分钟前探测",
        ),
        SourceLatencyItem(
            sourceId = "src-liandong",
            sourceName = "链动小铺 & AI价网核验源",
            categoryLabel = "合规订阅报价数据源",
            isOnline = true,
            latencyMs = 52,
            uptimeText = "近 30 天在线 99.5%",
            checkedAtLabel = "3 分钟前探测",
        ),
        SourceLatencyItem(
            sourceId = "src-aurora",
            sourceName = "极光算力聚合 (Aurora Hub)",
            categoryLabel = "海外多节点中转站",
            isOnline = true,
            latencyMs = 118,
            uptimeText = "近 30 天在线 99.4%",
            checkedAtLabel = "5 分钟前探测",
        ),
    )
}

class FakeStudentPerkRepository : StudentPerkRepository {

    private val _perks = MutableStateFlow(seedStudentPerks())
    override val totalCatalogCount: Int get() = _perks.value.size

    override fun observeStudentPerks(
        statusFilter: EligibilityStatus?,
        categoryFilter: String,
    ): Flow<List<StudentPerk>> {
        return _perks.map { list ->
            list.filter { perk ->
                val matchesStatus = statusFilter == null || perk.eligibilityStatus == statusFilter
                val matchesCategory = categoryFilter == "全部" || perk.category == categoryFilter
                matchesStatus && matchesCategory
            }
        }
    }

    private fun seedStudentPerks(): List<StudentPerk> = listOf(
        StudentPerk(
            perkId = "perk-github-pack",
            title = "GitHub Student Developer Pack",
            category = "开发工具",
            highlightBenefit = "Copilot Pro 免费 + 价值 $200+ 云与域名权益",
            eligibilityStatus = EligibilityStatus.ELIGIBLE,
            missingCondition = null,
            requirementDesc = "全日制在校本硕博学生，具备有效学籍证明与校园邮箱",
            verificationMethod = ".edu.cn 邮箱 + 学信网英文在线验证报告",
            verifiedDate = "2026-12-08",
            expiryRemindLabel = "每年需重新认证",
            officialUrl = "https://education.github.com/pack",
        ),
        StudentPerk(
            perkId = "perk-jetbrains-all",
            title = "JetBrains 全家桶教育免费授权",
            category = "开发工具",
            highlightBenefit = "IntelliJ IDEA / PyCharm / WebStorm 全线免费",
            eligibilityStatus = EligibilityStatus.ELIGIBLE,
            missingCondition = null,
            requirementDesc = "高校在校师生，使用官方高校域名邮箱或学信网验证即可秒过",
            verificationMethod = ".edu.cn 邮箱 / 学信网验证码",
            verifiedDate = "2026-12-10",
            expiryRemindLabel = "到期前 30 天可续期",
            officialUrl = "https://www.jetbrains.com/community/education/",
        ),
        StudentPerk(
            perkId = "perk-notion-plus",
            title = "Notion Plus 教育免费计划",
            category = "办公效率",
            highlightBenefit = "无限块与文件上传 · 省 $96/年",
            eligibilityStatus = EligibilityStatus.ELIGIBLE,
            missingCondition = null,
            requirementDesc = "绑定高校官方 .edu / .edu.cn 邮箱即可自动升级个人教育版",
            verificationMethod = ".edu.cn 邮箱验证",
            verifiedDate = "2026-12-05",
            expiryRemindLabel = "在读期间持续有效",
            officialUrl = "https://www.notion.so/product/notion-for-education",
        ),
        StudentPerk(
            perkId = "perk-azure-student",
            title = "Microsoft Azure for Students",
            category = "云服务",
            highlightBenefit = "免信用卡立享 $100 算力额度 / 12 个月",
            eligibilityStatus = EligibilityStatus.ONE_STEP_AWAY,
            missingCondition = "差一个条件：需补验证境外/校园手机号接收短信",
            requirementDesc = "18 岁以上高校全日制学生，免绑信用卡，需校园邮箱 + 手机号验证",
            verificationMethod = ".edu.cn 邮箱 + 手机短信核验",
            verifiedDate = "2026-12-01",
            expiryRemindLabel = "额度 12 个月有效",
            officialUrl = "https://azure.microsoft.com/free/students/",
        ),
        StudentPerk(
            perkId = "perk-cursor-edu",
            title = "Cursor / AI 编程工具校园补贴",
            category = "AI 算力",
            highlightBenefit = "首年 Pro 免费 / 立省 $200",
            eligibilityStatus = EligibilityStatus.ONE_STEP_AWAY,
            missingCondition = "差一个条件：需补充 SheerID 英文在读证明上传",
            requirementDesc = "支持全球高校名单内全日制学生，通过 SheerID 完成学籍审核",
            verificationMethod = "SheerID + .edu.cn 邮箱 + 学生证",
            verifiedDate = "2026-12-11",
            expiryRemindLabel = "限时开放 · 建议 14 天内核验",
            officialUrl = "https://www.cursor.com/students",
        ),
        StudentPerk(
            perkId = "perk-apple-music-edu",
            title = "Apple Music 高校学生优惠订阅",
            category = "影音娱乐",
            highlightBenefit = "¥6/月 · 附赠 Apple TV+（海外区）",
            eligibilityStatus = EligibilityStatus.NOT_ELIGIBLE,
            missingCondition = "当前高校暂未接入 UNiDAYS 自动核验通道",
            requirementDesc = "需通过 UNiDAYS 验证在读高校资格，最多连续享受 48 个月",
            verificationMethod = "UNiDAYS 校园账号直连",
            verifiedDate = "2026-11-29",
            expiryRemindLabel = "每 12 个月复核学籍",
            officialUrl = "https://music.apple.com/subscribe/student",
        ),
        StudentPerk(
            perkId = "perk-figma-edu",
            title = "Figma Education 专业版免费",
            category = "办公效率",
            highlightBenefit = "Pro 全功能免费 · 无限项目与组件库",
            eligibilityStatus = EligibilityStatus.ELIGIBLE,
            missingCondition = null,
            requirementDesc = "在校学生与教师均可申请，填写专业与毕业年份并上传学籍证明",
            verificationMethod = ".edu.cn 邮箱 + 毕业年份证明",
            verifiedDate = "2026-12-06",
            expiryRemindLabel = "每 2 年复核一次",
            officialUrl = "https://www.figma.com/education/",
        ),
        StudentPerk(
            perkId = "perk-aliyun-student",
            title = "阿里云高校计划 · 300 元无门槛券",
            category = "云服务",
            highlightBenefit = "¥300 无门槛云产品抵扣券（可抵轻量服务器）",
            eligibilityStatus = EligibilityStatus.NOT_ELIGIBLE,
            missingCondition = "已领取过本年度高校实名学生权益，需待下学年刷新",
            requirementDesc = "通过支付宝/学信网实名认证的中国大陆高校在读生",
            verificationMethod = "支付宝学信网授权认证",
            verifiedDate = "2026-12-09",
            expiryRemindLabel = "券有效期 1 年",
            officialUrl = "https://university.aliyun.com/",
        ),
    )
}

class FakeAppConfigRepository(
    private val localRelayKeyStore: LocalRelayKeyStore,
    private val context: Context,
) : AppConfigRepository {

    private val prefs = context.getSharedPreferences("liteprice_prefs", Context.MODE_PRIVATE)
    private val _themeMode = MutableStateFlow(
        AppThemeMode.entries.find { it.name == prefs.getString("themeMode", null) } ?: AppThemeMode.SYSTEM,
    )
    private val _fontMode = MutableStateFlow(
        AppFontMode.entries.find { it.name == prefs.getString("fontMode", null) } ?: AppFontMode.SYSTEM_DEFAULT,
    )
    private val _enabledQuickTabs = MutableStateFlow(
        prefs.getStringSet("enabledQuickTabs", null)?.let { names ->
            QuickTabId.entries.filter { it.name in names }.take(MAX_OPTIONAL_QUICK_TABS)
        } ?: DEFAULT_QUICK_TABS,
    )
    private val _remoteBaseUrl = MutableStateFlow(prefs.getString("remoteBaseUrl", null) ?: DEFAULT_BASE_URL)

    override fun observeThemeMode() = _themeMode.asStateFlow()

    override suspend fun setThemeMode(mode: AppThemeMode) {
        prefs.edit().putString("themeMode", mode.name).apply()
        _themeMode.value = mode
    }

    override fun observeFontMode() = _fontMode.asStateFlow()

    override suspend fun setFontMode(mode: AppFontMode) {
        prefs.edit().putString("fontMode", mode.name).apply()
        _fontMode.value = mode
    }

    override fun observeEnabledQuickTabs() = _enabledQuickTabs.asStateFlow()

    // Publish a single snapshot in the same order used by the Dock.
    @Synchronized
    private fun changeTabs(transform: (List<QuickTabId>) -> List<QuickTabId>?): Boolean {
        val next = transform(_enabledQuickTabs.value)?.sortedBy { it.ordinal } ?: return false
        if (next.size > MAX_OPTIONAL_QUICK_TABS) return false
        prefs.edit().putStringSet("enabledQuickTabs", next.map { it.name }.toSet()).apply()
        _enabledQuickTabs.value = next
        return true
    }

    override suspend fun toggleQuickTab(tabId: QuickTabId) = changeTabs { current ->
        if (tabId in current) current - tabId else current + tabId
    }

    override suspend fun replaceQuickTab(oldTab: QuickTabId, newTab: QuickTabId) = changeTabs { current ->
        if (oldTab !in current || newTab in current) null else current - oldTab + newTab
    }

    override suspend fun resetQuickTabs() {
        changeTabs { DEFAULT_QUICK_TABS }
    }

    override fun observeRemoteBaseUrl(): StateFlow<String> = _remoteBaseUrl.asStateFlow()

    override fun getRemoteBaseUrl(): String = _remoteBaseUrl.value

    override suspend fun saveRemoteBaseUrl(url: String): Result<String> = runCatching {
        delay(220)
        val trimmed = url.trim().trimEnd('/')
        require(trimmed.startsWith("https://") || trimmed.startsWith("http://")) {
            "地址须以 https:// 或 http:// 开头"
        }
        prefs.edit().putString("remoteBaseUrl", trimmed).apply()
        _remoteBaseUrl.value = trimmed
        trimmed
    }

    override suspend fun resetDefaultBaseUrl(): Result<String> = runCatching {
        prefs.edit().putString("remoteBaseUrl", DEFAULT_BASE_URL).apply()
        _remoteBaseUrl.value = DEFAULT_BASE_URL
        DEFAULT_BASE_URL
    }

    override suspend fun testBaseUrlLatency(url: String): Result<LatencyCheckResult> = runCatching {
        delay(380)
        val trimmed = url.trim()
        if (!trimmed.startsWith("https://") && !trimmed.startsWith("http://")) {
            throw IllegalArgumentException("无效的服务地址格式")
        }
        if (trimmed.contains("invalid", ignoreCase = true) || trimmed.contains("error", ignoreCase = true)) {
            LatencyCheckResult(
                isReachable = false,
                latencyMs = -1,
                serverVersion = "不可达",
            )
        } else {
            val simulatedMs = if (trimmed.contains("127.0.0.1") || trimmed.contains("localhost")) 12 else 46
            LatencyCheckResult(
                isReachable = true,
                latencyMs = simulatedMs,
                serverVersion = "FastAPI v1.4.2-selfhost",
            )
        }
    }

    private val preferences = context.getSharedPreferences("updates", Context.MODE_PRIVATE)

    override fun updateSettings() = UpdateSettings(
        automatic = preferences.getBoolean("automatic", true),
        mirror = preferences.getString("mirror", "").orEmpty(),
        skipped = preferences.getString("skipped", null),
    )

    override fun saveUpdateSettings(settings: UpdateSettings) {
        preferences.edit()
            .putBoolean("automatic", settings.automatic)
            .putString("mirror", settings.mirror)
            .putString("skipped", settings.skipped)
            .apply()
    }

    override suspend fun checkAppUpdate(): Result<AppUpdateInfo> =
        withContext(Dispatchers.IO) {
            runCatching { checkRelease(updateSettings().mirror) }
        }

    override suspend fun downloadUpdate(info: AppUpdateInfo, progress: (Float) -> Unit) =
        withContext(Dispatchers.IO) {
            downloadApk(context, info, progress)
        }

    override fun observeLocalRelayKeys(): Flow<List<LocalRelayKey>> = localRelayKeyStore.observeKeys()

    override suspend fun addLocalRelayKey(name: String, rawKey: String): Result<LocalRelayKey> =
        localRelayKeyStore.addKey(name, rawKey)

    override suspend fun updateLocalRelayKey(
        id: String,
        name: String,
        newRawKey: String?,
    ): Result<Unit> = localRelayKeyStore.updateKey(id, name, newRawKey)

    override suspend fun deleteLocalRelayKey(id: String): Result<Unit> =
        localRelayKeyStore.deleteKey(id)

    companion object {
        const val DEFAULT_BASE_URL = "https://price-api.local.example.com"
        val DEFAULT_QUICK_TABS = listOf(QuickTabId.STUDENT)
    }
}
