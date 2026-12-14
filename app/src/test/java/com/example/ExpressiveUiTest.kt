package com.example

import androidx.compose.foundation.layout.Column
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.hasScrollToIndexAction
import androidx.compose.ui.test.hasTestTag
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performScrollToNode
import androidx.compose.ui.unit.dp
import com.example.data.model.EligibilityStatus
import com.example.data.repository.FakeStudentPerkRepository
import com.example.ui.components.BrandBadge
import com.example.ui.screens.home.HomeHubScreen
import com.example.ui.screens.perks.StudentPerksScreen
import com.example.ui.theme.AppTheme
import com.example.viewmodel.StudentPerksViewModel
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
        val left = compose.onNodeWithTag("home_feature_WATCHLIST").fetchSemanticsNode().boundsInRoot
        val right = compose.onNodeWithTag("home_feature_LOW_PRICE").fetchSemanticsNode().boundsInRoot
        val minH = with(compose.density) { 116.dp.toPx() - 1f }
        val maxH = with(compose.density) { 124.dp.toPx() + 1f }
        assertEquals(left.width, right.width, 1f)
        assertEquals(left.height, right.height, 1f)
        assertEquals(left.top, right.top, 1f)
        assertTrue(right.left > left.right)
        assertTrue(left.height < left.width)
        assertTrue("Expected compact tile height in 116dp..124dp, got ${left.height}", left.height in minH..maxH)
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
        val row1Left = compose.onNodeWithTag("perk_status_全部条件").fetchSemanticsNode().boundsInRoot.left
        val row2Left = compose.onNodeWithTag("perk_category_全部品类").fetchSemanticsNode().boundsInRoot.left
        val cardLeft = compose.onNodeWithTag("perk_card_perk-github-pack").fetchSemanticsNode().boundsInRoot.left
        assertEquals(expectedMargin, row1Left, 2f)
        assertEquals(expectedMargin, row2Left, 2f)
        assertEquals(expectedMargin, cardLeft, 2f)

        compose.onNodeWithTag("perk_category_影音娱乐").performScrollTo().assertIsDisplayed()
        val lastChipLeft = compose.onNodeWithTag("perk_category_影音娱乐").fetchSemanticsNode().boundsInRoot.left
        assertTrue("Scrolled chip left $lastChipLeft breached 16dp margin $expectedMargin", lastChipLeft >= expectedMargin - 1f)
    }

    @Test fun eligibilityLabelsKeepOriginalFilters() {
        val model = StudentPerksViewModel(FakeStudentPerkRepository())
        compose.setContent { AppTheme(darkTheme = true) { StudentPerksScreen(model) } }
        compose.onNodeWithTag("perk_status_待补材料").performScrollTo().performClick()
        compose.runOnIdle { assertEquals(EligibilityStatus.ONE_STEP_AWAY, model.uiState.value.selectedStatus) }
        compose.onNodeWithTag("perk_status_暂不符合").performScrollTo().performClick()
        compose.runOnIdle { assertEquals(EligibilityStatus.NOT_ELIGIBLE, model.uiState.value.selectedStatus) }
    }
}
