package com.example.data.repository

import com.example.data.model.EligibilityStatus
import com.example.data.model.LifeDeal
import com.example.data.model.OfficialPriceBenchmark
import com.example.data.model.OfferDetail
import com.example.data.model.OfferFilterState
import com.example.data.model.OfferSummary
import com.example.data.model.PriceHistoryPoint
import com.example.data.model.PriceHistorySeries
import com.example.data.model.PurchasedOrderItem
import com.example.data.model.QuoteItem
import com.example.data.model.RelaySite
import com.example.data.model.RiskLevel
import com.example.data.model.SourceLatencyItem
import com.example.data.model.StockStatus
import com.example.data.model.StudentPerk
import java.net.URI
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

internal fun Long.yuan(): Double = this / 100.0
internal fun money(value: Double): String = String.format(Locale.ROOT, "¥%.2f", value)

private val china = ZoneId.of("Asia/Shanghai")
private fun Long.date(pattern: String = "MM-dd HH:mm"): String =
    Instant.ofEpochSecond(this).atZone(china).format(DateTimeFormatter.ofPattern(pattern))

private fun validLink(text: String?): String? = text?.takeIf {
    runCatching {
        val uri = URI(it)
        uri.scheme == "https" && !uri.host.isNullOrBlank() && uri.rawUserInfo == null
    }.getOrDefault(false)
}

@Serializable
internal class PageDto<T>(val items: List<T>, @SerialName("next_cursor") val cursor: String? = null)

private fun String.deliveryName(): String = when (this) {
    "direct" -> "直充"
    "cdk" -> "卡密"
    "gpu_hour" -> "算力卡时"
    "steam_cn" -> "Steam 国区"
    "steam_us" -> "Steam 美区"
    "domain_registration" -> "域名首年注册"
    "domain_renewal" -> "域名续费"
    "unknown" -> "待核验"
    else -> this
}

private fun minutesSince(now: Long, verified: Long): Int =
    ((now - verified).coerceAtLeast(0) / 60).coerceAtMost(Int.MAX_VALUE.toLong()).toInt()

@Serializable
internal data class DealDto(
    val id: Long,
    val name: String,
    @SerialName("category_key") val category: String,
    @SerialName("risk_level") val risk: String,
    @SerialName("lowest_cents") val lowest: Long? = null,
    @SerialName("median_cents") val median: Long? = null,
    @SerialName("low_30d_cents") val low30: Long? = null,
    val attribution: String? = null,
    val currency: String = "CNY",
    @SerialName("channel_count") val channelCount: Int = 0,
    @SerialName("verified_at") val verifiedAt: Long? = null,
    @SerialName("warranty_days") val warrantyDays: Int? = null,
    @SerialName("delivery_type") val deliveryType: String? = null,
    @SerialName("quote_label") val quoteLabel: String? = null,
    @SerialName("reference_only") val referenceOnly: Boolean = false,
    @SerialName("contains_observation") val containsObservation: Boolean = false,
    @SerialName("daily_ratio") val dailyRatio: Double? = null,
    // null means a legacy server; false is an explicit decision, not a cache miss.
    @SerialName("has_link_offer") val hasLinkOffer: Boolean? = null,
) {
    val categoryName get() = when (category) {
        "subscription" -> "AI订阅"
        "storage" -> "网盘"
        "media" -> "影音"
        "office" -> "办公"
        "member" -> "会员订阅"
        "vps" -> "VPS"
        "compute" -> "云算力"
        "games" -> "游戏"
        "domains" -> "域名"
        else -> category
    }

    fun toOfferSummary(now: Long, favorite: Boolean): OfferSummary {
        val restricted = risk != "normal"
        val current = lowest?.takeIf { !restricted && hasLinkOffer == true && currency == "CNY" && it >= 0 }?.yuan()
        val hasCurrent = current != null
        val ratio = dailyRatio?.takeIf { hasCurrent && !referenceOnly && it.isFinite() && it > 0 }
        return OfferSummary(
            spuId = id.toString(),
            title = name,
            category = categoryName,
            specBadge = when {
                restricted -> "仅作风险观察"
                !hasCurrent -> "暂无可比报价"
                referenceOnly -> "公开参考 · 待核验"
                else -> categoryName
            },
            isNonStandard = restricted,
            riskLevel = if (restricted) RiskLevel.HIGH else RiskLevel.LOW,
            lowestInStockPrice = current ?: 0.0,
            dailyEquivalentPrice = if (current != null && ratio != null) current * ratio else 0.0,
            inStockChannelCount = if (hasCurrent) channelCount else 0,
            medianPrice = if (hasCurrent) median?.yuan() ?: 0.0 else 0.0,
            history30dLowPrice = low30?.takeUnless {
                restricted || containsObservation || referenceOnly || currency != "CNY"
            }?.yuan(),
            warrantyDays = warrantyDays.takeIf { hasCurrent },
            verifiedMinutesAgo = verifiedAt?.takeIf { hasCurrent }?.let { minutesSince(now, it) } ?: 0,
            quoteLabel = quoteLabel.takeIf { hasCurrent },
            deliveryType = deliveryType?.takeIf { hasCurrent }?.deliveryName(),
            isFavorite = favorite,
            hasCurrentPrice = hasCurrent,
            hasDailyPrice = ratio != null,
            referenceOnly = hasCurrent && referenceOnly,
            attribution = attribution,
        )
    }
}

@Serializable
internal class QuoteDto(
    @SerialName("merchant_name") val merchant: String,
    @SerialName("source_name") val source: String,
    @SerialName("source_url") val url: String? = null,
    @SerialName("risk_flags") val flags: List<String>,
    @SerialName("price_cents") val price: Long,
    @SerialName("total_cents") val total: Long,
    @SerialName("fee_cents") val fee: Long,
    @SerialName("shipping_cents") val shipping: Long,
    @SerialName("warranty_days") val warranty: Int? = null,
    @SerialName("stock_status") val stock: String,
    @SerialName("spec_match") val spec: String,
    @SerialName("collected_at") val collected: Long,
    @SerialName("verified_at") val verified: Long,
    @SerialName("self_operated") val selfOperated: Boolean,
    val sponsored: Boolean,
    val currency: String,
    val delivery: String,
    val fresh: Boolean,
    val degraded: Boolean,
    @SerialName("trust_tier") val trustTier: String? = null,
    @SerialName("price_type") val priceType: String? = null,
) {
    // Older servers omit provenance. Do not turn missing information into an official badge.
    private val referenceOnly get() = trustTier in setOf("T3", "T4", "T5") || priceType == "reference"
    private val label get() = when {
        referenceOnly || "reference" in flags -> null
        trustTier == "T2" && priceType == "guest_display" && "ai_reviewed" in flags -> "AI 归并"
        trustTier == "T2" && priceType == "guest_display" -> "游客参考"
        trustTier in setOf("T1", "T2") && priceType == "official" -> "官方基准"
        else -> null
    }

    private val blocked get() = flags.any {
        it.lowercase(Locale.ROOT) in setOf("high", "high_risk", "credential", "credentials", "shared", "account", "token")
    }

    val safeUrl get() = if (blocked || referenceOnly) null else validLink(url)

    fun display(index: Int, now: Long): QuoteItem {
        val status = when {
            !fresh -> StockStatus.EXPIRED
            stock == "in_stock" -> StockStatus.IN_STOCK
            stock == "out_of_stock" -> StockStatus.OUT_OF_STOCK
            else -> StockStatus.UNKNOWN
        }
        return QuoteItem(
            // UI identity inside this response only; not a merchant key or a server record id.
            quoteId = index.toString(),
            channelName = merchant,
            totalPrice = total.yuan(),
            basePrice = price.yuan(),
            feeDescription = "手续费 ${money(fee.yuan())} · 运费 ${money(shipping.yuan())}",
            deliveryType = delivery.deliveryName(),
            warrantyDays = warranty,
            stockStatus = status,
            sourcePlatform = source,
            collectedAt = collected.date(),
            verifiedAt = verified.date(),
            sponsored = sponsored,
            selfOperated = selfOperated,
            sourceUrl = checkNotNull(safeUrl),
            comparable = spec == "exact" && flags.none {
                it in setOf("bait", "outlier", "short_warranty", "nonstandard", "below_anchor", "below_median", "self_pay", "first_month", "reference")
            },
            degraded = degraded || (delivery == "unknown" && priceType != "official"),
            quoteLabel = label,
            verifiedMinutesAgo = minutesSince(now, verified),
        )
    }
}

@Serializable
internal class PointDto(
    @SerialName("date_label") val label: String,
    @SerialName("min_cents") val min: Long,
    @SerialName("avg_cents") val avg: Long,
)

@Serializable
internal class HistoryDto(
    @SerialName("spu_id") val spuId: Long,
    @SerialName("daily_ratio") val ratio: Double? = null,
    val points: List<PointDto>,
) {
    fun display() = PriceHistorySeries(
        spuId = spuId.toString(),
        dailyRatio = ratio?.takeIf { it > 0 },
        points90d = points.map { PriceHistoryPoint(it.label, it.min.yuan(), it.avg.yuan()) },
        isDemo = false,
    )
}

@Serializable
internal class DetailDto(val deal: DealDto, val quotes: List<QuoteDto>, val history: HistoryDto) {
    private val restricted get() = deal.risk != "normal"
    val containsObservation get() = restricted || deal.containsObservation || quotes.any { it.safeUrl == null }

    fun display(now: Long, favorite: Boolean, filter: OfferFilterState = OfferFilterState()): OfferDetail {
        val relevant = quotes.filter { it.currency == "CNY" && it.total >= 0 && it.price >= 0 }
        val (hidden, visible) = relevant.partition { restricted || it.safeUrl == null }
        val rows = visible.mapIndexed { index, quote -> quote.display(index, now) }
        val method = when (filter.deliveryType) {
            "官方直充" -> "直充"
            "官方卡密" -> "卡密"
            "独享代充" -> "代充"
            "全部" -> null
            else -> filter.deliveryType
        }
        // Legacy aggregates can include null URLs. Apply every filter to the same link-bearing quote.
        val eligible = rows.indices.filter { index ->
            val row = rows[index]
            deal.lowest != null && deal.currency == "CNY" && row.canRecommend &&
                (method == null || row.deliveryType == method) &&
                (!filter.onlyVerified24h || now - visible[index].verified <= 86400) &&
                (row.warrantyDays ?: 0) >= filter.minWarrantyDays &&
                (filter.maxBudget == null || row.totalPrice <= filter.maxBudget)
        }.sortedBy { rows[it].totalPrice }
        val best = eligible.firstOrNull()
        val selected = best?.let { visible[it] }
        val median = if (eligible.isEmpty()) null else {
            val high = eligible.size / 2
            val low = (eligible.size - 1) / 2
            val cents = visible[eligible[low]].total / 2.0 + visible[eligible[high]].total / 2.0
            kotlin.math.floor(cents + 0.5).toLong()
        }
        // Share card formatting, but derive its values from the actual filtered detail rows.
        val summary = deal.copy(
            risk = if (hidden.isNotEmpty() && visible.isEmpty()) "high" else deal.risk,
            lowest = selected?.total,
            median = median,
            channelCount = eligible.size,
            verifiedAt = selected?.verified,
            warrantyDays = selected?.warranty,
            deliveryType = selected?.delivery,
            quoteLabel = best?.let { rows[it].quoteLabel },
            referenceOnly = best != null && rows[best].degraded,
            containsObservation = containsObservation,
            dailyRatio = history.ratio,
            hasLinkOffer = selected != null,
        ).toOfferSummary(now, favorite)
        val range = if (hidden.isEmpty()) null else {
            val min = hidden.minOf { it.total }.yuan()
            val max = hidden.maxOf { it.total }.yuan()
            if (min == max) money(min) else "${money(min)} – ${money(max)}"
        }
        return OfferDetail(
            summary = summary,
            quotes = rows,
            highRiskCredentialRange = range,
            highRiskCredentialNotice = "高风险或缺少原站链接的记录仅展示观察范围，不参与比价，不提供跳转。",
        )
    }
}

@Serializable
internal class LibraryDto(val perks: List<PerkDto>)

@Serializable
internal class PerkDto(
    val key: String,
    val name: String,
    val category: String,
    @SerialName("value_note") val value: String,
    @SerialName("entry_url") val url: String,
    @SerialName("entry_hint") val hint: String,
    @SerialName("verify_method") val method: String,
    @SerialName("checked_at") val checked: Long,
    @SerialName("expires_at") val expires: Long? = null,
    val status: String,
    val note: String,
    val stale: Boolean = false,
) {
    fun display(now: Long): StudentPerk {
        val expired = status == "expired" || (expires != null && expires <= now)
        return StudentPerk(
            perkId = key,
            title = name,
            category = when (category) {
                "dev" -> "开发工具"
                "office" -> "办公效率"
                "cloud" -> "云服务"
                "music" -> "影音娱乐"
                "design" -> "设计创作"
                "hardware" -> "硬件"
                "campus" -> "校园生活"
                "ai" -> "AI 算力"
                else -> category
            },
            highlightBenefit = value,
            // An active entry in the library does not verify this person's eligibility.
            eligibilityStatus = if (expired) EligibilityStatus.NOT_ELIGIBLE else EligibilityStatus.UNVERIFIED,
            missingCondition = note.takeIf { it.isNotBlank() },
            requirementDesc = hint,
            verificationMethod = when (method) {
                "school_email" -> "学校邮箱"
                "student_id" -> "学生证"
                "alipay" -> "支付宝"
                "jd_campus" -> "京东校园"
                "taobao" -> "淘宝"
                else -> "以官方要求为准"
            },
            verifiedDate = if (checked > 0) checked.date("yyyy-MM-dd") else "暂无记录",
            expiryRemindLabel = when {
                expired -> "已过期"
                stale || status != "active" -> "信息待复核"
                expires != null -> "有效期至 ${expires.date("yyyy-MM-dd")}"
                else -> "资格以官方审核为准"
            },
            officialUrl = validLink(url).orEmpty(),
            stale = stale,
        )
    }
}

@Serializable
internal class FavoriteDto(
    val id: Long,
    @SerialName("target_type") val type: String,
    @SerialName("target_id") val target: String,
)

@Serializable
internal class ChangeDto(val id: Long, @SerialName("previous_cents") val previous: Long? = null)

@Serializable
internal class LedgerDto(
    val id: Long,
    val title: String,
    val merchant: String,
    val status: String,
    @SerialName("paid_cents") val paid: Long,
    @SerialName("expires_at") val expires: Long? = null,
    @SerialName("warranty_until") val warranty: Long? = null,
) {
    fun display(now: Long) = PurchasedOrderItem(
        id.toString(), title, paid.yuan(), merchant,
        (expires ?: warranty)?.let { ((it - now).coerceAtLeast(0) + 86399).div(86400L).toInt() },
        when (status) {
            "active" -> "有效"
            "expired" -> "已到期"
            "failed" -> "失败"
            "refunded" -> "已退款"
            else -> "状态未知"
        },
    )
}

@Serializable
internal class SiteDto(
    val id: Long,
    @SerialName("site_name") val name: String,
    @SerialName("recharge_verified") val verified: Boolean,
    @SerialName("effective_ratio") val ratio: Double,
    @SerialName("self_operated") val selfOperated: Boolean,
    val fresh: Boolean,
    val sponsored: Boolean,
) {
    fun display() = RelaySite(
        siteId = id.toString(), name = name, isAvailable = fresh,
        uptimePercent = null, listedDays = null, rechargeRate = null, minGroupRatio = null,
        effectiveRatio = ratio, isDefaultRateUnverified = !verified, hasInvalidModelRatio375 = false,
        supportedModelCount = null, updatedMinutesAgo = null, isSponsoredOrSelfOperated = sponsored || selfOperated,
    )
}

@Serializable
internal class SourceDto(
    val id: Long,
    val name: String,
    val health: String,
    @SerialName("last_ok_at") val lastOk: Long? = null,
    val attribution: String? = null,
) {
    fun display() = SourceLatencyItem(
        id.toString(), name, attribution ?: "数据源", health == "healthy", null,
        when (health) {
            "healthy" -> "正常"
            "degraded" -> "服务降级"
            "down" -> "不可用"
            else -> "未启用"
        },
        lastOk?.let { "上次成功 ${it.date()}" } ?: "暂无成功记录",
    )
}

// Match the full HTTPS article URL, including only the two narrowly allowed feed suffixes.
// Do not normalize escaped paths, authorities, explicit ports or redirect slugs into valid links.
private const val LIFE_SLUG = """(?!(?:ad|ads|go|jump|out|redirect|url|link)(?:/|\.))[a-z0-9][a-z0-9_-]{0,119}"""
private val lifeArticles = listOf(
    Regex("""https://www\.v2ex\.com/t/[1-9][0-9]{0,17}(?:#reply[0-9]+)?"""),
    Regex("""https://new\.xianbao\.fun/[a-zA-Z0-9_-]{1,50}/[1-9][0-9]{0,17}\.html"""),
    Regex("""https://xianbaoju\.com/p/[1-9][0-9]{0,15}"""),
    Regex("""https://www\.kejimiaozai\.com/archives/[1-9][0-9]{0,12}"""),
    Regex("""https://sspai\.com/post/[1-9][0-9]{0,12}"""),
    Regex("""https://www\.appinn\.com/$LIFE_SLUG/"""),
    Regex("""https://www\.iplaysoft\.com/(?:$LIFE_SLUG\.html|news/[1-9][0-9]{0,12})"""),
    Regex("""https://www\.ghxi\.com/$LIFE_SLUG\.html"""),
    Regex("""https://www\.ithome\.com/[0-9]{1,3}/[0-9]{3}/[0-9]{3}\.htm"""),
    Regex("""https://www\.ifanr\.com/[1-9][0-9]{0,12}(?:\?utm_source=rss&utm_medium=rss&utm_campaign)?"""),
)

@Serializable
internal class LifeDealDto(
    val id: String,
    val title: String,
    val source: String,
    @SerialName("source_url") val url: String? = null,
    @SerialName("published_at") val published: Long? = null,
) {
    fun display(): LifeDeal? {
        val link = validLink(url) ?: return null
        if (id.isBlank() || title.isBlank() || source.isBlank()) return null
        if (lifeArticles.none { it.matches(link) }) return null
        return LifeDeal(id, title, source, link, published?.takeIf { it in 1..253402300799L }?.date())
    }
}

@Serializable
internal class SubscriptionDto(
    val key: String,
    val name: String,
    val region: String,
    val currency: String,
    val period: String,
    @SerialName("price_cents") val cents: Long,
    @SerialName("source_url") val url: String,
    @SerialName("checked_on") val checkedOn: String,
    val note: String,
) {
    fun display(): OfficialPriceBenchmark? {
        if (key.isBlank() || name.isBlank() || cents <= 0 || region != "US" ||
            currency != "USD" || period != "month"
        ) return null
        return OfficialPriceBenchmark(
            id = "subscription:$key",
            serviceName = name,
            regionLabel = "美区 · USD",
            officialPriceText = String.format(Locale.ROOT, "$%.2f / 月", cents / 100.0),
            rmbReferenceText = "静态参考 · $checkedOn 核对",
            billingNote = note,
            tagText = "订阅月付",
            sourceUrl = validLink(url) ?: return null,
        )
    }
}
