package com.example

import android.content.ClipboardManager
import android.content.Context
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CompareArrows
import androidx.compose.material.icons.rounded.Home
import androidx.compose.material.icons.rounded.Person
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.click
import androidx.compose.ui.test.hasAnyAncestor
import androidx.compose.ui.test.hasScrollToIndexAction
import androidx.compose.ui.test.hasTestTag
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isPopup
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performScrollToNode
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipeLeft
import androidx.compose.ui.test.swipeRight
import androidx.compose.ui.test.swipeUp
import androidx.compose.ui.unit.dp
import androidx.test.core.app.ApplicationProvider
import com.example.data.model.EligibilityStatus
import com.example.data.model.OfferFilterState
import com.example.data.model.RelaySite
import com.example.data.model.RiskLevel
import com.example.data.repository.FakePriceRepository
import com.example.data.repository.FakeStudentPerkRepository
import com.example.data.repository.PriceRepository
import com.example.data.repository.StudentPerkRepository
import com.example.ui.components.AmbientBackground
import com.example.ui.components.BottomNavTab
import com.example.ui.components.BrandBadge
import com.example.ui.components.FloatingGlassDock
import com.example.ui.components.GoogleBlue
import com.example.ui.components.GoogleGreen
import com.example.ui.components.GoogleRed
import com.example.ui.components.GoogleYellow
import com.example.ui.components.PriceAtlasChart
import com.example.ui.components.ambientOrbSpecs
import com.example.ui.components.categoryBadge
import com.example.ui.screens.compare.CompareScreen
import com.example.ui.screens.compare.PriceCardItem
import com.example.ui.screens.compare.compactAttribution
import com.example.ui.screens.detail.OfferDetailScreen
import com.example.ui.screens.detail.filterDetailQuotes
import com.example.ui.screens.detail.formatQuoteCopyText
import com.example.ui.screens.home.HomeHubScreen
import com.example.ui.screens.perks.StudentPerksScreen
import com.example.ui.screens.quick.LowPriceQuickScreen
import com.example.ui.theme.Accent
import com.example.ui.theme.AppTheme
import com.example.viewmodel.CompareViewModel
import com.example.viewmodel.OfferDetailViewModel
import com.example.viewmodel.QuickTabViewModel
import com.example.viewmodel.RelayQuickFilter
import com.example.viewmodel.StudentPerksViewModel
import com.example.viewmodel.matchingRelays
import dev.chrisbanes.haze.HazeState
import dev.chrisbanes.haze.hazeSource
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], qualifiers = "w320dp-h720dp")
class ExpressiveUiTest {
    @get:Rule val compose = createComposeRule()

    @Test fun compactTwoColumnTilesAndLastCategoryAreReachable() {
        val dark = mutableStateOf(false)
        compose.setContent {
            AppTheme(darkTheme = dark.value) {
                HomeHubScreen(emptyList(), {}, { _, _ -> }, {}, {})
            }
        }
        fun checkRow(first: String, second: String, min: Int, max: Int): Float {
            val left = compose.onNodeWithTag("home_feature_$first").fetchSemanticsNode().boundsInRoot
            val right = compose.onNodeWithTag("home_feature_$second").fetchSemanticsNode().boundsInRoot
            assertEquals(left.width, right.width, 1f)
            assertEquals(left.height, right.height, 1f)
            assertEquals(left.top, right.top, 1f)
            assertTrue(right.left > left.right)
            with(compose.density) {
                assertTrue(left.height in min.dp.toPx()..max.dp.toPx())
            }
            return left.height
        }
        val hero = checkRow("MEMBERSHIP", "LOW_PRICE", 136, 168)
        val compact = checkRow("WATCHLIST", "RELAY", 86, 120)
        assertTrue(hero > compact)
        compose.onNodeWithTag("home_feature_ORDERS").assertIsDisplayed()
        compose.onNodeWithTag("home_feature_LATENCY").assertIsDisplayed()

        dark.value = true
        val last = "home_category_OFFICIAL_MSRP"
        compose.onNode(hasScrollToIndexAction()).performScrollToNode(hasTestTag(last))
        compose.onNodeWithTag(last).assertIsDisplayed()
    }

    @Test fun badgesLoadWithReadableMonochromeContrastInBothThemes() {
        val dark = mutableStateOf(false)
        val allBrandDrawables = listOf(
            R.drawable.ic_brand_alibabacloud,
            R.drawable.ic_brand_anthropic,
            R.drawable.ic_brand_applemusic,
            R.drawable.ic_brand_azure_color,
            R.drawable.ic_brand_baidu,
            R.drawable.ic_brand_claude_color,
            R.drawable.ic_brand_cursor,
            R.drawable.ic_brand_deepseek_color,
            R.drawable.ic_brand_figma,
            R.drawable.ic_brand_gemini_color,
            R.drawable.ic_brand_github,
            R.drawable.ic_brand_githubcopilot,
            R.drawable.ic_brand_google,
            R.drawable.ic_brand_jetbrains,
            R.drawable.ic_brand_netflix,
            R.drawable.ic_brand_notion,
            R.drawable.ic_brand_openai,
            R.drawable.ic_brand_wps,
            R.drawable.ic_brand_youtube,
        )
        compose.setContent {
            AppTheme(darkTheme = dark.value) {
                val scheme = MaterialTheme.colorScheme
                val a = scheme.onSurface.luminance()
                val b = scheme.surfaceContainerHigh.luminance()
                assertTrue((maxOf(a, b) + 0.05f) / (minOf(a, b) + 0.05f) >= 4.5f)
                Column {
                    listOf(
                        "ChatGPT Plus", "Claude Pro", "Cursor Pro", "百度网盘", "GitHub",
                        "JetBrains", "Notion Plus", "Microsoft Azure", "Apple Music",
                        "Figma", "阿里云", "WPS 超级会员 Pro", "夸克网盘",
                    ).forEach { BrandBadge(it) }
                    allBrandDrawables.forEach { resId ->
                        Icon(painterResource(resId), contentDescription = null, tint = Color.Unspecified)
                    }
                }
            }
        }
        compose.waitForIdle()
        dark.value = true
        compose.waitForIdle()
    }

    @Test fun studentFilterRowsAlignAndClipAtHorizontalPadding() {
        val model = StudentPerksViewModel(FakeStudentPerkRepository())
        compose.setContent { AppTheme(darkTheme = false) { StudentPerksScreen(model) } }
        val expectedMargin = with(compose.density) { 16.dp.toPx() }
        val menu = compose.onNodeWithTag("perk_status_menu").fetchSemanticsNode().boundsInRoot
        val first = compose.onNodeWithTag("perk_category_全部品类").fetchSemanticsNode().boundsInRoot
        val cardLeft = compose.onNodeWithTag("perk_card_perk-github-pack").fetchSemanticsNode().boundsInRoot.left
        assertEquals(expectedMargin, menu.left, 2f)
        assertEquals(menu.center.y, first.center.y, 2f)
        assertTrue(first.left > menu.right)
        assertEquals(expectedMargin, cardLeft, 2f)

        val last = "perk_category_校园生活"
        compose.onNodeWithTag("perk_categories").performScrollToNode(hasTestTag(last))
        val chip = compose.onNodeWithTag(last).assertIsDisplayed().fetchSemanticsNode().boundsInRoot
        assertTrue(chip.left > menu.right)
        assertEquals(menu, compose.onNodeWithTag("perk_status_menu").fetchSemanticsNode().boundsInRoot)
    }

    @Test fun eligibilityLabelsKeepOriginalFilters() {
        val model = StudentPerksViewModel(FakeStudentPerkRepository())
        compose.setContent { AppTheme(darkTheme = true) { StudentPerksScreen(model) } }
        compose.onNodeWithText("条件 ▾").assertIsDisplayed()
        compose.onNodeWithText("全部条件").assertDoesNotExist()
        val statuses = listOf(
            "待补材料" to EligibilityStatus.ONE_STEP_AWAY,
            "暂不符合" to EligibilityStatus.NOT_ELIGIBLE,
            "可直接领" to EligibilityStatus.ELIGIBLE,
            "待核验" to EligibilityStatus.UNVERIFIED,
            "全部条件" to null,
        )
        for ((label, status) in statuses) {
            compose.onNodeWithTag("perk_status_menu").performClick()
            compose.onNode(hasText(label) and hasAnyAncestor(isPopup())).performClick()
            compose.runOnIdle { assertEquals(status, model.uiState.value.selectedStatus) }
            compose.onNodeWithText(if (status == null) "条件 ▾" else "$label ▾").assertIsDisplayed()
            if (status == EligibilityStatus.ONE_STEP_AWAY) {
                compose.onNodeWithText("需补验证境外/校园手机号接收短信").assertIsDisplayed()
            }
        }
    }

    @Test fun studentCardsShareCatalogNoticeAndKeepOneHintPerCard() {
        val fake = FakeStudentPerkRepository()
        val samples = runBlocking { fake.observeStudentPerks(null, "全部").first().take(2) }
        val notice = "待官方复核，实际资格和有效期以官方为准"
        val perks = samples.mapIndexed { index, perk ->
            perk.copy(
                eligibilityStatus = EligibilityStatus.UNVERIFIED,
                highlightBenefit = "核对在读证明和学校邮箱$index",
                requirementDesc = "核对在读证明和学校邮箱$index",
                verificationMethod = "学校邮箱",
                missingCondition = if (index == 0) "日期沿用客户端样本，$notice" else notice,
                stale = true,
                expiryRemindLabel = "信息待复核",
            )
        }
        val repo = object : StudentPerkRepository by fake {
            override fun observeStudentPerks(statusFilter: EligibilityStatus?, categoryFilter: String) =
                MutableStateFlow(perks)
        }
        val model = StudentPerksViewModel(repo)
        compose.setContent { AppTheme(darkTheme = false) { StudentPerksScreen(model) } }
        compose.onNodeWithText("日期沿用客户端样本", substring = true).assertIsDisplayed()
        compose.onNodeWithText(notice, substring = true).assertDoesNotExist()
        perks.forEach { compose.onNodeWithText(it.requirementDesc, substring = true).assertIsDisplayed() }
        compose.onNodeWithText("核验方式：", substring = true).assertDoesNotExist()
    }

    @Test fun homeTileSurfacesMaintainWcagContrastInBothThemes() {
        val dark = mutableStateOf(false)
        val verifiedThemes = mutableSetOf<Boolean>()
        compose.setContent {
            AppTheme(darkTheme = dark.value) {
                val scheme = MaterialTheme.colorScheme
                val expectedBg = if (dark.value) Color(0xFF0B0D11) else Color(0xFFF8F9FA)
                val expectedTile = if (dark.value) Color(0xFF161A22) else Color(0xFFFFFFFF)
                assertEquals(expectedBg, scheme.background)
                assertEquals(expectedTile, scheme.surfaceContainerLowest)
                assertEquals(1f, scheme.surfaceContainerLowest.alpha, 0.001f)
                val bgLum = scheme.surfaceContainerLowest.luminance()
                val primaryContrast = (maxOf(bgLum, scheme.onSurface.luminance()) + 0.05f) /
                    (minOf(bgLum, scheme.onSurface.luminance()) + 0.05f)
                val secondaryContrast = (maxOf(bgLum, scheme.onSurfaceVariant.luminance()) + 0.05f) /
                    (minOf(bgLum, scheme.onSurfaceVariant.luminance()) + 0.05f)
                assertTrue("Tile primary contrast $primaryContrast < 4.5 (dark=${dark.value})", primaryContrast >= 4.5f)
                assertTrue("Tile secondary contrast $secondaryContrast < 4.5 (dark=${dark.value})", secondaryContrast >= 4.5f)
                verifiedThemes.add(dark.value)
            }
        }
        compose.waitForIdle()
        dark.value = true
        compose.waitForIdle()
        assertEquals(setOf(false, true), verifiedThemes)
    }

    @Test fun floatingGlassDockRendersAndClicksWithNullAndLiveHazeState() {
        val dark = mutableStateOf(false)
        val useHaze = mutableStateOf(false)
        val selectedRoute = mutableStateOf("tab_home")
        val tabs = listOf(
            BottomNavTab("tab_home", "主页", Icons.Rounded.Home, "dock_home", Accent.BLUE, isFixed = true),
            BottomNavTab("tab_compare", "比价", Icons.Rounded.CompareArrows, "dock_compare", Accent.RED, isFixed = true),
            BottomNavTab("tab_profile", "我的", Icons.Rounded.Person, "dock_profile", Accent.GREEN, isFixed = true),
        )
        compose.setContent {
            AppTheme(darkTheme = dark.value) {
                val hazeState = remember { HazeState() }
                Box(modifier = Modifier.fillMaxSize()) {
                    AmbientBackground("tab_home", Accent.BLUE)
                    Box(
                        modifier = Modifier
                            .fillMaxSize()
                            .hazeSource(state = hazeState),
                    ) {
                        Text("底层文字内容", modifier = Modifier.align(Alignment.BottomCenter))
                    }
                    FloatingGlassDock(
                        allCandidateTabs = tabs,
                        enabledRoutes = setOf("tab_home", "tab_compare", "tab_profile"),
                        currentRoute = selectedRoute.value,
                        onSelectTab = { selectedRoute.value = it.route },
                        hazeState = if (useHaze.value) hazeState else null,
                        modifier = Modifier.align(Alignment.BottomCenter),
                    )
                }
            }
        }
        compose.onNodeWithTag("dock_compare").assertIsDisplayed().performClick()
        compose.runOnIdle { assertEquals("tab_compare", selectedRoute.value) }

        useHaze.value = true
        compose.onNodeWithTag("dock_profile").assertIsDisplayed().performClick()
        compose.runOnIdle { assertEquals("tab_profile", selectedRoute.value) }

        dark.value = true
        compose.onNodeWithTag("dock_home").assertIsDisplayed().performClick()
        compose.runOnIdle { assertEquals("tab_home", selectedRoute.value) }
    }

    @Test fun ambientBackgroundUsesRestrainedOrbsAndDropsWarmColorsInDarkMode() {
        val lightSpecs = ambientOrbSpecs(isDark = false)
        assertEquals(4, lightSpecs.size)
        assertEquals(setOf(GoogleBlue, GoogleGreen, GoogleRed, GoogleYellow), lightSpecs.map { it.color }.toSet())
        assertEquals(0.13f, lightSpecs.first { it.color == GoogleBlue }.alpha, 0.001f)
        assertEquals(0.13f, lightSpecs.first { it.color == GoogleGreen }.alpha, 0.001f)
        assertEquals(0.10f, lightSpecs.first { it.color == GoogleRed }.alpha, 0.001f)
        assertEquals(0.09f, lightSpecs.first { it.color == GoogleYellow }.alpha, 0.001f)

        val darkSpecs = ambientOrbSpecs(isDark = true)
        assertEquals(2, darkSpecs.size)
        assertEquals(setOf(GoogleBlue, GoogleGreen), darkSpecs.map { it.color }.toSet())
        assertTrue(darkSpecs.none { it.color == GoogleYellow || it.color == GoogleRed })
        assertEquals(0.11f, darkSpecs.first { it.color == GoogleBlue }.alpha, 0.001f)
        assertEquals(0.08f, darkSpecs.first { it.color == GoogleGreen }.alpha, 0.001f)

        val dark = mutableStateOf(false)
        compose.setContent {
            AppTheme(darkTheme = dark.value) {
                AmbientBackground("tab_home", Accent.BLUE)
            }
        }
        compose.waitForIdle()
        dark.value = true
        compose.waitForIdle()
    }

    @Test fun cardAndLowPriceSelectionShareFivePercentCutoff() {
        val repo = FakePriceRepository()
        val base = runBlocking { repo.observeOffers("", OfferFilterState()).first().first() }
        val atBoundary = base.copy(inStockChannelCount = 2, history30dLowPrice = 100.0, lowestInStockPrice = 105.0)
        val offers = MutableStateFlow(listOf(atBoundary))
        val model = QuickTabViewModel(object : PriceRepository by repo {
            override fun observeOffers(query: String, filter: OfferFilterState) = offers
        })
        compose.setContent {
            AppTheme(darkTheme = false) {
                model.uiState.collectAsState().value.membershipOffers.firstOrNull()?.let {
                    PriceCardItem(it, {}, {})
                }
            }
        }
        compose.onNodeWithText("接近30天低价").assertIsDisplayed()
        compose.runOnIdle { assertEquals(offers.value, model.uiState.value.lowPriceOffers) }
        compose.onNodeWithText("中位 ¥", substring = true).assertIsDisplayed()
        compose.onNodeWithText("30天低 ¥100.00").assertIsDisplayed()
        for (excluded in listOf(atBoundary.copy(lowestInStockPrice = 105.01), atBoundary.copy(inStockChannelCount = 1))) {
            offers.value = listOf(excluded)
            compose.waitForIdle()
            compose.onNodeWithText("接近30天低价").assertDoesNotExist()
            compose.runOnIdle { assertTrue(model.uiState.value.lowPriceOffers.isEmpty()) }
        }
    }

    @Test fun historyMatchesEveryAvailableOffer() = runBlocking {
        val repo = FakePriceRepository()
        val offers = repo.observeOffers("", OfferFilterState(onlyInStock = true)).first()
        assertTrue(offers.isNotEmpty())
        for (offer in offers) {
            val history = requireNotNull(repo.observePriceHistory(offer.spuId).first())
            assertEquals(history, repo.observePriceHistory(offer.spuId).first())
            assertEquals(90, history.points90d.distinctBy { it.dateLabel }.size)
            assertEquals(history.points90d, history.slice(null, false))
            assertEquals(7, history.slice(7, true).size)
            assertEquals(requireNotNull(offer.history30dLowPrice), history.slice(30, false).minOf { it.minPrice }, 0.001)
            assertEquals(offer.lowestInStockPrice, history.points90d.last().minPrice, 0.001)
            assertEquals(offer.dailyEquivalentPrice, history.slice(7, true).last().minPrice, 0.001)
            assertEquals(history.points90d.last().avgPrice * requireNotNull(history.dailyRatio),
                history.slice(30, true).last().avgPrice, 0.001)
        }
        assertEquals(null, repo.observePriceHistory("missing").first())
    }

    @Test fun atlasSwitchesRangeUnitsAndInspectsPoints() {
        val history = runBlocking {
            requireNotNull(FakePriceRepository().observePriceHistory("spu-chatgpt-plus-1m").first())
        }
        compose.setContent { AppTheme(darkTheme = false) { PriceAtlasChart(history, 2) } }
        compose.onAllNodesWithText("30天史低")[0].assertIsDisplayed()
        compose.onNodeWithText("¥146.00").assertIsDisplayed()
        compose.onNodeWithText("7天").performClick()
        compose.onAllNodesWithText("7天史低")[0].assertIsDisplayed()
        compose.onNodeWithText("折合日均").performClick()
        compose.onNodeWithText("¥4.87").assertIsDisplayed()
        val plot = compose.onNodeWithTag("atlas_plot")
        plot.performTouchInput { click(center) }
        compose.onNodeWithText("12-10 ", substring = true).assertIsDisplayed()
        plot.performTouchInput { swipeLeft() }
        compose.onNodeWithText("12-07 ", substring = true).assertIsDisplayed()
        compose.onNodeWithText("90天").performClick()
        compose.onAllNodesWithText("90天史低")[0].assertIsDisplayed()
        compose.onNodeWithText("全部").performClick()
        compose.onAllNodesWithText("90天史低")[0].assertIsDisplayed()
    }

    @Test fun lowPriceScreenChangesProductInDarkMode() {
        val model = QuickTabViewModel(FakePriceRepository())
        compose.setContent { AppTheme(darkTheme = true) { LowPriceQuickScreen(model, {}) } }
        compose.onNodeWithTag("atlas_product_spu-claude-pro-1m").performScrollTo().performClick()
        compose.onNodeWithText("¥155.00").assertIsDisplayed()
        compose.onNodeWithTag("atlas_plot").assertIsDisplayed()
    }

    @Test fun detailChartAllowsVerticalListScrolling() {
        val model = OfferDetailViewModel("spu-chatgpt-plus-1m", FakePriceRepository())
        compose.setContent { AppTheme(darkTheme = false) { OfferDetailScreen(model, onBack = {}) } }
        val list = compose.onNode(hasScrollToIndexAction())
        list.performScrollToNode(hasTestTag("atlas_plot"))
        val plot = compose.onNodeWithTag("atlas_plot")
        val before = plot.fetchSemanticsNode().boundsInRoot.top
        plot.performTouchInput { swipeUp(durationMillis = 600) }
        compose.waitForIdle()
        assertTrue(plot.fetchSemanticsNode().boundsInRoot.top < before)
        compose.onNodeWithTag("atlas_tooltip").assertDoesNotExist()
    }

    @Test fun compactAttributionStripsLicensesUrlsEmailsAndDuplicateHosts() {
        assertEquals(
            "AI价网 (aiprice.club)",
            compactAttribution("AI价网 · https://aiprice.club/ · CC BY 4.0（筛选与价格换算） (aiprice.club)"),
        )
        assertEquals(
            "Fei-Craft/real-api-pricing · 订阅真实单价参考",
            compactAttribution("Fei-Craft/real-api-pricing · MIT，含 CC BY 4.0 上游（mahonzhan@gmail.com）· 订阅真实单价参考 (raw.githubusercontent.com)"),
        )
        assertEquals(
            "vip.kkam.cn · 会员游客展示价",
            compactAttribution("vip.kkam.cn · 会员游客展示价 (vip.kkam.cn)"),
        )
        assertEquals(
            "Steam · 商店地区价",
            compactAttribution("Steam · 商店地区价 (store.steampowered.com)"),
        )
        assertEquals(
            "models.dev",
            compactAttribution("models.dev · MIT (models.dev)"),
        )
        assertEquals(
            "AI价网 · fk.ybkjs.top",
            compactAttribution("AI价网 · https://aiprice.club/ · CC BY 4.0（筛选与价格换算） (aiprice.club) · fk.ybkjs.top · AI 订阅游客展示价 (fk.ybkjs.top)"),
        )
        assertEquals(
            "AI价网 · vip.kkam.cn · Steam",
            compactAttribution("AI价网 · CC BY 4.0 (aiprice.club) · vip.kkam.cn · 会员游客展示价 (vip.kkam.cn) · Steam · 商店地区价 (store.steampowered.com)"),
        )
    }

    @Test fun priceCardDeduplicatesOfficialAndReferenceBadgesAndShowsCompactAttribution() {
        val base = runBlocking { FakePriceRepository().observeOffers("", OfferFilterState()).first().first() }
        val offer = mutableStateOf(
            base.copy(
                category = "AI订阅",
                specBadge = "AI订阅",
                quoteLabel = "官方基准",
                inStockChannelCount = 1,
                hasDailyPrice = false,
                verifiedMinutesAgo = 65,
                deliveryType = "待核验",
                referenceOnly = false,
                attribution = "AI价网 · https://aiprice.club/ · CC BY 4.0（筛选与价格换算） (aiprice.club)",
            ),
        )
        compose.setContent {
            AppTheme(darkTheme = false) {
                PriceCardItem(offer.value, {}, {})
            }
        }
        compose.onNodeWithText("AI订阅").assertDoesNotExist()
        compose.onNodeWithText("官方基准").assertIsDisplayed()
        compose.onNodeWithText("1小时前核验").assertIsDisplayed()
        compose.onNodeWithText("中位", substring = true).assertDoesNotExist()
        compose.onNodeWithText("日均", substring = true).assertDoesNotExist()
        compose.onNodeWithText("接近30天低价").assertDoesNotExist()
        compose.onNodeWithText("待核验").assertDoesNotExist()
        compose.onNodeWithText("参考报价").assertDoesNotExist()
        compose.onNodeWithText("AI价网 (aiprice.club)").assertIsDisplayed()

        offer.value = base.copy(
            specBadge = "公开参考 · 待核验",
            quoteLabel = "游客参考",
            deliveryType = "待核验",
            referenceOnly = true,
            history30dLowPrice = 100.0,
            lowestInStockPrice = 100.0,
            attribution = "vip.kkam.cn · 会员游客展示价 (vip.kkam.cn)",
        )
        compose.waitForIdle()
        compose.onNodeWithText("公开参考 · 待核验").assertIsDisplayed()
        compose.onNodeWithText("游客参考").assertIsDisplayed()
        compose.onNodeWithText("待核验").assertDoesNotExist()
        compose.onNodeWithText("参考报价").assertDoesNotExist()
        compose.onNodeWithText("接近30天低价").assertDoesNotExist()
        compose.onNodeWithText("vip.kkam.cn · 会员游客展示价").assertIsDisplayed()

        offer.value = base.copy(
            specBadge = "仅作风险观察",
            isNonStandard = true,
            riskLevel = RiskLevel.HIGH,
            hasCurrentPrice = false,
            quoteLabel = null,
            deliveryType = null,
            referenceOnly = false,
            attribution = null,
        )
        compose.waitForIdle()
        compose.onNodeWithText("仅作风险观察").assertIsDisplayed()
        compose.onNodeWithText("高风险").assertIsDisplayed()
    }

    @Test fun singleChannelCardRetainsSpecWarningsAndIndependentStar() {
        val seed = runBlocking { FakePriceRepository().observeOffers("", OfferFilterState()).first().first() }
        val offer = mutableStateOf(seed.copy(
            category = "影音", specBadge = "影音", deliveryType = "直充", quoteLabel = null,
            inStockChannelCount = 1, dailyEquivalentPrice = 0.85,
        ))
        var visits = 0
        var stars = 0
        compose.setContent {
            AppTheme(darkTheme = true) {
                PriceCardItem(offer.value, onClick = { visits++ }, onToggleFavorite = { stars++ })
            }
        }
        compose.onNodeWithText("1 渠道在售").assertIsDisplayed()
        compose.onNodeWithText("日均 ¥0.85").assertIsDisplayed()
        compose.onNodeWithText("直充").assertIsDisplayed()
        compose.onNodeWithText("影音").assertDoesNotExist()
        val star = compose.onNodeWithTag("offer_star_${seed.spuId}")
        val bounds = star.fetchSemanticsNode().boundsInRoot
        with(compose.density) { assertTrue(minOf(bounds.width, bounds.height) >= 44.dp.toPx() - 1f) }
        star.performClick()
        compose.runOnIdle {
            assertEquals(1, stars)
            assertEquals(0, visits)
        }
        compose.onNodeWithTag("offer_card_${seed.spuId}").performClick()
        compose.runOnIdle { assertEquals(1, visits) }
        offer.value = offer.value.copy(deliveryType = null)
        compose.onNodeWithText("影音").assertIsDisplayed()
        for (spec in listOf("短质保", "拼车", "待核验", "公开参考")) {
            offer.value = offer.value.copy(category = spec, specBadge = spec, quoteLabel = "游客参考")
            compose.onNodeWithText(spec).assertIsDisplayed()
        }
    }

    @Test fun categoryFallbacksUseDistinctRoundedIcons() {
        val categories = listOf("影音", "网盘", "办公", "生活", "游戏", "域名", "云算力", "订阅")
        val icons = categories.map { requireNotNull(categoryBadge("未知品牌", it)).first }
        assertEquals(categories.size, icons.distinct().size)
        assertEquals(categoryBadge("", "网盘会员"), categoryBadge("", "网盘"))
        assertEquals(categoryBadge("", "会员订阅"), categoryBadge("", "生活"))
        assertEquals(categoryBadge("", "AI订阅"), categoryBadge("", "订阅"))
    }

    @Test fun compareSingleFilterRowStacksWithFavoritesAndKeepsDrawerInSync() {
        val model = CompareViewModel(FakePriceRepository())
        compose.setContent { AppTheme(darkTheme = false) { CompareScreen(model, {}) } }
        val menu = compose.onNodeWithTag("compare_category_menu")
        val favorites = compose.onNodeWithTag("compare_cat_★ 收藏")
        val hide = compose.onNodeWithTag("compare_hide_non_standard")
        val center = menu.fetchSemanticsNode().boundsInRoot.center.y
        for (node in listOf(favorites, hide)) {
            assertEquals(center, node.assertIsDisplayed().fetchSemanticsNode().boundsInRoot.center.y, 2f)
        }
        compose.onNodeWithText("品类 ▾").assertIsDisplayed()
        val options = listOf("AI 订阅", "影音", "网盘", "办公", "生活会员", "游戏", "域名", "云算力", "全部")
        for (label in options) {
            menu.performClick()
            compose.onNode(hasText(label) and hasAnyAncestor(isPopup())).performClick()
            val expected = when (label) {
                "AI 订阅" -> "AI订阅"
                "生活会员" -> "会员订阅"
                else -> label
            }
            compose.runOnIdle { assertEquals(expected, model.uiState.value.filter.category) }
        }
        menu.performClick()
        compose.onNode(hasText("AI 订阅") and hasAnyAncestor(isPopup())).performClick()
        favorites.performClick()
        compose.runOnIdle {
            val rows = model.uiState.value.offers
            assertTrue(rows.isNotEmpty() && rows.all { it.isFavorite && it.category == "AI订阅" })
        }
        hide.performScrollTo().performClick()
        compose.runOnIdle { assertTrue(model.uiState.value.filter.hideNonStandard) }
        compose.onNodeWithTag("compare_filter_button").performClick()
        compose.onNodeWithTag("filter_drawer_panel").assertIsDisplayed()
        compose.onNodeWithTag("drawer_switch_hide_non_standard").performScrollTo().performClick()
        compose.runOnIdle {
            assertTrue(!model.uiState.value.filter.hideNonStandard)
            model.resetAllFilters()
            assertTrue(!model.uiState.value.favoritesOnly)
            assertEquals(OfferFilterState(), model.uiState.value.filter)
        }
    }

    @Test fun floatingGlassDockHorizontalDragSwitchesTabs() {
        val selectedRoute = mutableStateOf("tab_home")
        val tabs = listOf(
            BottomNavTab("tab_home", "主页", Icons.Rounded.Home, "dock_home", Accent.BLUE, isFixed = true),
            BottomNavTab("tab_compare", "比价", Icons.Rounded.CompareArrows, "dock_compare", Accent.RED, isFixed = true),
            BottomNavTab("tab_profile", "我的", Icons.Rounded.Person, "dock_profile", Accent.GREEN, isFixed = true),
        )
        compose.setContent {
            AppTheme(darkTheme = false) {
                Box(modifier = Modifier.fillMaxSize()) {
                    FloatingGlassDock(
                        allCandidateTabs = tabs,
                        enabledRoutes = setOf("tab_home", "tab_compare", "tab_profile"),
                        currentRoute = selectedRoute.value,
                        onSelectTab = { selectedRoute.value = it.route },
                        modifier = Modifier.align(Alignment.BottomCenter),
                    )
                }
            }
        }
        val dock = compose.onNodeWithTag("floating_glass_dock")
        dock.performTouchInput {
            swipeRight(startX = centerX * 0.25f, endX = centerX * 1.15f, durationMillis = 120)
        }
        compose.runOnIdle { assertEquals("tab_compare", selectedRoute.value) }

        dock.performTouchInput {
            swipeRight(startX = centerX, endX = right - 10f, durationMillis = 120)
        }
        compose.runOnIdle { assertEquals("tab_profile", selectedRoute.value) }

        dock.performTouchInput {
            swipeLeft(startX = right - 10f, endX = centerX, durationMillis = 120)
        }
        compose.runOnIdle { assertEquals("tab_compare", selectedRoute.value) }
    }

    @Test fun relaySearchAndQuickFiltersFilterAndSortSites() {
        val sampleSites = listOf(
            RelaySite("relay-a", "Alpha Relay", isAvailable = false, uptimePercent = 95.0, listedDays = 10, rechargeRate = 1.5, minGroupRatio = 1.0, effectiveRatio = 1.5, isDefaultRateUnverified = true, hasInvalidModelRatio375 = false, supportedModelCount = 200, updatedMinutesAgo = 5, isSponsoredOrSelfOperated = false),
            RelaySite("relay-b", "Beta Hub", isAvailable = true, uptimePercent = 99.5, listedDays = 60, rechargeRate = 2.0, minGroupRatio = 1.0, effectiveRatio = 2.0, isDefaultRateUnverified = false, hasInvalidModelRatio375 = false, supportedModelCount = 90, updatedMinutesAgo = 5, isSponsoredOrSelfOperated = false),
            RelaySite("relay-c", "Gamma API", isAvailable = true, uptimePercent = 99.8, listedDays = 120, rechargeRate = 2.5, minGroupRatio = 1.0, effectiveRatio = 2.5, isDefaultRateUnverified = false, hasInvalidModelRatio375 = false, supportedModelCount = 150, updatedMinutesAgo = 5, isSponsoredOrSelfOperated = false),
        )
        assertEquals(listOf("relay-b"), sampleSites.matchingRelays("relay-b", RelayQuickFilter.ALL).map { it.siteId })
        assertEquals(listOf("relay-b", "relay-c"), sampleSites.matchingRelays("", RelayQuickFilter.AVAILABLE_ONLY).map { it.siteId })
        assertEquals(listOf("relay-b", "relay-c"), sampleSites.matchingRelays("", RelayQuickFilter.VERIFIED_ONLY).map { it.siteId })
        assertEquals(listOf("relay-a", "relay-c", "relay-b"), sampleSites.matchingRelays("", RelayQuickFilter.MOST_MODELS).map { it.siteId })

        val model = CompareViewModel(FakePriceRepository())
        compose.setContent {
            AppTheme(darkTheme = false) {
                CompareScreen(viewModel = model, onOfferClick = {})
            }
        }
        compose.onNodeWithTag("compare_subtab_1").performClick()
        compose.waitForIdle()
        val list = compose.onNode(hasScrollToIndexAction())
        list.performScrollToNode(hasTestTag("relay_quick_filter_MOST_MODELS"))
        compose.onNodeWithTag("relay_quick_filter_MOST_MODELS").performScrollTo().performClick()
        compose.waitForIdle()
        list.performScrollToNode(hasTestTag("relay_card_relay-stardust"))
        compose.onNodeWithTag("relay_card_relay-stardust").assertIsDisplayed()

        list.performScrollToNode(hasTestTag("compare_search_input"))
        compose.onNodeWithTag("compare_search_input").performTextInput("Aurora")
        compose.waitForIdle()
        list.performScrollToNode(hasTestTag("relay_card_relay-aurora"))
        compose.onNodeWithTag("relay_card_relay-aurora").assertIsDisplayed()
        compose.onNodeWithTag("relay_card_relay-stardust").assertDoesNotExist()
    }

    @Test fun detailDeliveryFilterAndCopyChannelWorkSafely() {
        val repo = FakePriceRepository()
        val sampleDetail = runBlocking { repo.observeOfferDetail("spu-chatgpt-plus-1m").first()!! }
        assertEquals(listOf("q-gpt-1", "q-gpt-3"), filterDetailQuotes(sampleDetail.quotes, "直充").map { it.quoteId })
        assertEquals(listOf("q-gpt-5"), filterDetailQuotes(sampleDetail.quotes, "卡密").map { it.quoteId })
        val firstQuote = sampleDetail.quotes.first()
        assertEquals("链动小铺官方直充 https://example.com/channels/liandong-gpt", formatQuoteCopyText(firstQuote))
        assertEquals("unsafe", formatQuoteCopyText(firstQuote.copy(channelName = "unsafe", sourceUrl = "http://bad.example/x")))

        val model = OfferDetailViewModel("spu-chatgpt-plus-1m", repo)
        compose.setContent {
            AppTheme(darkTheme = false) {
                OfferDetailScreen(viewModel = model, onBack = {})
            }
        }
        val list = compose.onNode(hasScrollToIndexAction())
        list.performScrollToNode(hasTestTag("detail_delivery_卡密"))
        compose.onNodeWithTag("detail_delivery_卡密").performClick()
        compose.waitForIdle()
        list.performScrollToNode(hasTestTag("quote_card_q-gpt-5"))
        compose.onNodeWithTag("quote_card_q-gpt-5").assertIsDisplayed()
        compose.onNodeWithTag("quote_card_q-gpt-1").assertDoesNotExist()

        list.performScrollToNode(hasTestTag("detail_delivery_全部"))
        compose.onNodeWithTag("detail_delivery_全部").performClick()
        list.performScrollToNode(hasTestTag("quote_copy_q-gpt-1"))
        compose.onNodeWithTag("quote_copy_q-gpt-1").performClick()
        compose.waitForIdle()

        val clipboard = ApplicationProvider.getApplicationContext<Context>()
            .getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        assertEquals(
            "链动小铺官方直充 https://example.com/channels/liandong-gpt",
            clipboard.primaryClip?.getItemAt(0)?.text?.toString(),
        )
        compose.onNodeWithText("已复制「链动小铺官方直充」渠道与链接").assertIsDisplayed()
    }
}
