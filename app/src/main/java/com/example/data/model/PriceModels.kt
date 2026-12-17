package com.example.data.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class OfferFilterState(
    @SerialName("only_in_stock")
    val onlyInStock: Boolean = false,
    @SerialName("hide_non_standard")
    val hideNonStandard: Boolean = false,
    @SerialName("only_verified_24h")
    val onlyVerified24h: Boolean = false,
    @SerialName("delivery_type")
    val deliveryType: String? = null,
    @SerialName("sort_mode")
    val sortMode: OfferSortMode = OfferSortMode.TRUSTED_DEFAULT,
    @SerialName("min_warranty_days")
    val minWarrantyDays: Int = 0,
    @SerialName("max_budget")
    val maxBudget: Double? = null,
    @SerialName("category")
    val category: String = "全部",
) {
    // These filters can change the winning quote, so narrow the category before loading details.
    internal val requiresQuoteDetails: Boolean
        get() = (deliveryType != null && deliveryType != "全部") || onlyVerified24h ||
            minWarrantyDays != 0 || maxBudget != null

    val hasActiveDrawerFilters: Boolean
        get() = deliveryType != null ||
            sortMode != OfferSortMode.TRUSTED_DEFAULT ||
            hideNonStandard ||
            onlyVerified24h ||
            onlyInStock ||
            minWarrantyDays > 0 ||
            maxBudget != null

    val activeFilterCount: Int
        get() = listOf(
            onlyInStock,
            hideNonStandard,
            onlyVerified24h,
            deliveryType != null,
            sortMode != OfferSortMode.TRUSTED_DEFAULT,
            minWarrantyDays > 0,
            maxBudget != null,
            category != "全部",
        ).count { it }
}

internal fun String.offerCategoryKey(): String = when (this) {
    "会员订阅", "生活会员", "生活" -> "member"
    "网盘会员", "网盘" -> "storage"
    "AI订阅", "AI 订阅" -> "subscription"
    else -> this
}

@Serializable
data class OfferSummary(
    @SerialName("spu_id")
    val spuId: String,
    @SerialName("title")
    val title: String,
    @SerialName("category")
    val category: String,
    @SerialName("spec_badge")
    val specBadge: String,
    @SerialName("is_non_standard")
    val isNonStandard: Boolean,
    @SerialName("risk_level")
    val riskLevel: RiskLevel,
    @SerialName("lowest_in_stock_price")
    val lowestInStockPrice: Double,
    @SerialName("daily_equivalent_price")
    val dailyEquivalentPrice: Double,
    @SerialName("in_stock_channel_count")
    val inStockChannelCount: Int,
    @SerialName("median_price")
    val medianPrice: Double,
    @SerialName("history_30d_low_price")
    val history30dLowPrice: Double?,
    @SerialName("warranty_days")
    val warrantyDays: Int?,
    @SerialName("verified_minutes_ago")
    val verifiedMinutesAgo: Int,
    @SerialName("is_favorite")
    val isFavorite: Boolean,
    val hasCurrentPrice: Boolean = true,
    val hasDailyPrice: Boolean = true,
    val referenceOnly: Boolean = false,
    val attribution: String? = null,
    // Metadata is from the *same* eligible quote as the displayed price.
    val quoteLabel: String? = null,
    val deliveryType: String? = null,
)

val OfferSummary.isNonStandardOrRisky: Boolean
    get() = isNonStandard || specBadge.contains("拼车") ||
        specBadge.contains("短质保") || riskLevel != RiskLevel.LOW || referenceOnly

// Cards and the low-price shortcut require a real comparison, not a single-channel anchor.
val OfferSummary.isNear30dLow: Boolean
    get() = hasCurrentPrice && inStockChannelCount >= 2 && !isNonStandardOrRisky && history30dLowPrice != null &&
        lowestInStockPrice <= history30dLowPrice * 1.05

@Serializable
data class FavoriteOfferItem(
    @SerialName("summary")
    val summary: OfferSummary,
    @SerialName("saved_baseline_price")
    val savedBaselinePrice: Double?,
    val baselineLabel: String = "收藏基准",
    @SerialName("price_delta")
    val priceDelta: Double?,
)

@Serializable
data class QuoteItem(
    @SerialName("quote_id")
    val quoteId: String,
    @SerialName("channel_name")
    val channelName: String,
    @SerialName("total_price")
    val totalPrice: Double,
    @SerialName("base_price")
    val basePrice: Double,
    @SerialName("fee_description")
    val feeDescription: String,
    @SerialName("delivery_type")
    val deliveryType: String,
    @SerialName("warranty_days")
    val warrantyDays: Int?,
    @SerialName("stock_status")
    val stockStatus: StockStatus,
    @SerialName("source_platform")
    val sourcePlatform: String,
    @SerialName("collected_at")
    val collectedAt: String,
    @SerialName("verified_at")
    val verifiedAt: String,
    @SerialName("sponsored")
    val sponsored: Boolean,
    @SerialName("self_operated")
    val selfOperated: Boolean,
    @SerialName("source_url")
    val sourceUrl: String,
    val comparable: Boolean = true,
    val degraded: Boolean = false,
    val quoteLabel: String? = null,
    val verifiedMinutesAgo: Int? = null,
) {
    val canOpen: Boolean get() = stockStatus == StockStatus.IN_STOCK && sourceUrl.startsWith("https://")
    val canRecommend: Boolean get() = canOpen && comparable && !sponsored && !selfOperated
}

@Serializable
data class OfferDetail(
    @SerialName("summary")
    val summary: OfferSummary,
    @SerialName("quotes")
    val quotes: List<QuoteItem>,
    @SerialName("high_risk_credential_range")
    val highRiskCredentialRange: String?,
    @SerialName("high_risk_credential_notice")
    val highRiskCredentialNotice: String,
)

@Serializable
data class RelaySite(
    @SerialName("site_id")
    val siteId: String,
    @SerialName("name")
    val name: String,
    @SerialName("is_available")
    val isAvailable: Boolean,
    @SerialName("uptime_percent")
    val uptimePercent: Double?,
    @SerialName("listed_days")
    val listedDays: Int?,
    @SerialName("recharge_rate")
    val rechargeRate: Double?,
    @SerialName("min_group_ratio")
    val minGroupRatio: Double?,
    @SerialName("effective_ratio")
    val effectiveRatio: Double,
    @SerialName("is_default_rate_unverified")
    val isDefaultRateUnverified: Boolean,
    @SerialName("has_invalid_model_ratio_375")
    val hasInvalidModelRatio375: Boolean,
    @SerialName("supported_model_count")
    val supportedModelCount: Int?,
    @SerialName("updated_minutes_ago")
    val updatedMinutesAgo: Int?,
    @SerialName("is_sponsored_or_self_operated")
    val isSponsoredOrSelfOperated: Boolean,
)

@Serializable
data class StudentPerk(
    @SerialName("perk_id")
    val perkId: String,
    @SerialName("title")
    val title: String,
    @SerialName("category")
    val category: String,
    @SerialName("highlight_benefit")
    val highlightBenefit: String,
    @SerialName("eligibility_status")
    val eligibilityStatus: EligibilityStatus,
    @SerialName("missing_condition")
    val missingCondition: String?,
    @SerialName("requirement_desc")
    val requirementDesc: String,
    @SerialName("verification_method")
    val verificationMethod: String,
    @SerialName("verified_date")
    val verifiedDate: String,
    @SerialName("expiry_remind_label")
    val expiryRemindLabel: String,
    @SerialName("official_url")
    val officialUrl: String,
    val stale: Boolean = false,
)

@Serializable
data class UserAccount(
    @SerialName("email")
    val email: String,
    @SerialName("role")
    val role: String,
    @SerialName("session_days_remaining")
    val sessionDaysRemaining: Int,
    @SerialName("token_issued_at")
    val tokenIssuedAt: String,
)

@Serializable
data class LocalRelayKey(
    @SerialName("id")
    val id: String,
    @SerialName("site_name")
    val siteName: String,
    @SerialName("masked_key")
    val maskedKey: String,
    @SerialName("created_at")
    val createdAt: String,
)

@Serializable
data class LatencyCheckResult(
    @SerialName("is_reachable")
    val isReachable: Boolean,
    @SerialName("latency_ms")
    val latencyMs: Int,
    @SerialName("server_version")
    val serverVersion: String,
)

@Serializable
data class AppUpdateInfo(
    @SerialName("current_version")
    val currentVersion: String,
    @SerialName("latest_version")
    val latestVersion: String,
    @SerialName("has_update")
    val hasUpdate: Boolean,
    @SerialName("release_notes")
    val releaseNotes: String,
    @SerialName("download_url")
    val downloadUrl: String,
    val mirror: String = "",
    val versionCode: Long? = null,
    val publishedAt: String = "",
)

@Serializable
data class OfficialPriceBenchmark(
    @SerialName("id")
    val id: String,
    @SerialName("service_name")
    val serviceName: String,
    @SerialName("region_label")
    val regionLabel: String,
    @SerialName("official_price_text")
    val officialPriceText: String,
    @SerialName("rmb_reference_text")
    val rmbReferenceText: String,
    @SerialName("billing_note")
    val billingNote: String,
    @SerialName("tag_text")
    val tagText: String,
    @SerialName("source_url")
    val sourceUrl: String? = null,
)

data class LifeDeal(
    val id: String,
    val title: String,
    val source: String,
    val sourceUrl: String,
    val publishedAt: String?,
)

@Serializable
data class PurchasedOrderItem(
    @SerialName("order_id")
    val orderId: String,
    @SerialName("product_title")
    val productTitle: String,
    @SerialName("paid_price")
    val paidPrice: Double,
    @SerialName("channel_name")
    val channelName: String,
    @SerialName("remaining_days")
    val remainingDays: Int?,
    @SerialName("status_label")
    val statusLabel: String,
)

@Serializable
data class SourceLatencyItem(
    @SerialName("source_id")
    val sourceId: String,
    @SerialName("source_name")
    val sourceName: String,
    @SerialName("category_label")
    val categoryLabel: String,
    @SerialName("is_online")
    val isOnline: Boolean,
    @SerialName("latency_ms")
    val latencyMs: Int?,
    @SerialName("uptime_text")
    val uptimeText: String,
    @SerialName("checked_at_label")
    val checkedAtLabel: String,
)

data class PriceHistoryPoint(val dateLabel: String, val minPrice: Double, val avgPrice: Double)

data class PriceHistorySeries(
    val spuId: String,
    val dailyRatio: Double?,
    val points90d: List<PriceHistoryPoint>,
    val isDemo: Boolean = true,
) {
    fun slice(days: Int?, daily: Boolean): List<PriceHistoryPoint> {
        val window = days?.let { points90d.takeLast(it) } ?: points90d
        return if (!daily || dailyRatio == null) window else window.map {
            it.copy(minPrice = it.minPrice * dailyRatio, avgPrice = it.avgPrice * dailyRatio)
        }
    }
}
