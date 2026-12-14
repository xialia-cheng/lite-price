package com.example

import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.longClick
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTouchInput
import com.example.data.model.QuickTabId
import com.example.ui.screens.home.HomeHubScreen
import com.example.ui.theme.AppTheme
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], qualifiers = "w360dp-h800dp")
class HomeNavigationTest {
    @get:Rule val compose = createComposeRule()

    @Test fun longPressEditsShortcutsWithoutNavigating() {
        val pinned = mutableStateOf(listOf(QuickTabId.STUDENT))
        var opened: QuickTabId? = null
        compose.setContent {
            AppTheme(darkTheme = pinned.value.size == 2) {
                HomeHubScreen(
                    enabledQuickTabs = pinned.value,
                    onFeatureClick = { opened = it },
                    onCategoryClick = {},
                    onToggleTab = {
                        pinned.value = if (it in pinned.value) pinned.value - it else pinned.value + it
                    },
                    onReplaceTab = { old, new -> pinned.value = pinned.value - old + new },
                )
            }
        }
        val watch = compose.onNodeWithTag("home_feature_WATCHLIST")
        val low = compose.onNodeWithTag("home_feature_LOW_PRICE")
        watch.performTouchInput { longClick() }
        compose.onNodeWithText("固定到底部导航栏").performClick()
        low.performTouchInput { longClick() }
        compose.onNodeWithText("替换 学生").assertIsDisplayed()
        compose.onNodeWithText("替换 关注").performClick()
        compose.runOnIdle { assertEquals(listOf(QuickTabId.STUDENT, QuickTabId.LOW_PRICE), pinned.value) }
        low.performTouchInput { longClick() }
        compose.onNodeWithText("从底部导航栏移除").performClick()
        compose.runOnIdle {
            assertEquals(listOf(QuickTabId.STUDENT), pinned.value)
            assertNull(opened)
        }
        watch.performClick()
        compose.runOnIdle { assertEquals(QuickTabId.WATCHLIST, opened) }
    }
}
