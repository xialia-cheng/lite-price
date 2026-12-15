package com.example.data.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

enum class AppThemeMode { SYSTEM, LIGHT, DARK }

@Serializable
enum class AppFontMode {
    @SerialName("system_default")
    SYSTEM_DEFAULT,

    @SerialName("finance_refined")
    FINANCE_REFINED,
}

@Serializable
enum class RiskLevel {
    @SerialName("low")
    LOW,

    @SerialName("medium")
    MEDIUM,

    @SerialName("high")
    HIGH,
}

@Serializable
enum class StockStatus {
    @SerialName("in_stock")
    IN_STOCK,

    @SerialName("out_of_stock")
    OUT_OF_STOCK,

    @SerialName("stale_14d_downgraded")
    STALE_14D_DOWNGRADED,

    @SerialName("fetch_failed")
    FETCH_FAILED,

    @SerialName("unknown")
    UNKNOWN,

    @SerialName("expired")
    EXPIRED,
}

@Serializable
enum class EligibilityStatus {
    @SerialName("eligible")
    ELIGIBLE,

    @SerialName("one_step_away")
    ONE_STEP_AWAY,

    @SerialName("not_eligible")
    NOT_ELIGIBLE,

    @SerialName("unverified")
    UNVERIFIED,
}

@Serializable
enum class OfferSortMode(val label: String) {
    @SerialName("trusted_default")
    TRUSTED_DEFAULT("综合可信"),

    @SerialName("lowest_total_price")
    LOWEST_TOTAL_PRICE("总价最低"),

    @SerialName("lowest_daily_price")
    LOWEST_DAILY_PRICE("日均最低"),
}

@Serializable
enum class QuickTabId(val label: String, val route: String) {
    @SerialName("watchlist")
    WATCHLIST("关注", "tab_watchlist"),

    @SerialName("low_price")
    LOW_PRICE("低价", "tab_low_price"),

    @SerialName("membership")
    MEMBERSHIP("会员", "tab_membership"),

    @SerialName("relay")
    RELAY("中转", "tab_relay"),

    @SerialName("official_price")
    OFFICIAL_PRICE("定价", "tab_official_price"),

    @SerialName("student")
    STUDENT("学生", "tab_student_perks"),

    @SerialName("orders")
    ORDERS("订单", "tab_orders"),

    @SerialName("latency")
    LATENCY("测速", "tab_latency"),

    @SerialName("life_deals")
    LIFE_DEALS("生活", "tab_life_deals"),
}
