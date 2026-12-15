package com.example.ui.navigation

import com.example.data.model.QuickTabId

object AppRoutes {
    const val AUTH_LOGIN = "auth_login"
    const val AUTH_REGISTER = "auth_register"
    const val AUTH_RESET_PASSWORD = "auth_reset_password"

    // Fixed Locked Tabs (3: 主页, 比价, 我的)
    const val TAB_HOME = "tab_home"
    const val TAB_COMPARE = "tab_compare"
    const val TAB_PROFILE = "tab_profile"

    // Optional Quick Tabs (9 candidates, user chooses 0~2)
    const val TAB_WATCHLIST = "tab_watchlist"
    const val TAB_LOW_PRICE = "tab_low_price"
    const val TAB_MEMBERSHIP = "tab_membership"
    const val TAB_RELAY = "tab_relay"
    const val TAB_OFFICIAL_PRICE = "tab_official_price"
    const val TAB_STUDENT_PERKS = "tab_student_perks"
    const val TAB_ORDERS = "tab_orders"
    const val TAB_LATENCY = "tab_latency"
    const val TAB_LIFE_DEALS = "tab_life_deals"

    // Secondary sub-page routes (keep bottom FloatingGlassDock visible)
    const val SUBPAGE_PATTERN = "subpage/{tabId}"
    const val ARG_TAB_ID = "tabId"

    const val OFFER_DETAIL_PATTERN = "offer_detail/{spuId}"
    const val ARG_SPU_ID = "spuId"

    val AUTH_ROUTES = setOf(
        AUTH_LOGIN,
        AUTH_REGISTER,
        AUTH_RESET_PASSWORD,
    )

    val ALL_TAB_ROUTES = setOf(
        TAB_HOME,
        TAB_COMPARE,
        TAB_WATCHLIST,
        TAB_LOW_PRICE,
        TAB_MEMBERSHIP,
        TAB_RELAY,
        TAB_OFFICIAL_PRICE,
        TAB_STUDENT_PERKS,
        TAB_ORDERS,
        TAB_LATENCY,
        TAB_LIFE_DEALS,
        TAB_PROFILE,
    )

    fun subPage(tabId: QuickTabId): String = "subpage/${tabId.name}"

    fun offerDetail(spuId: String): String = "offer_detail/$spuId"
}
