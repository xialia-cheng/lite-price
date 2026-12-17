package com.example

import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.platform.ClipboardManager
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.platform.UriHandler
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.longClick
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import com.example.data.model.LifeDeal
import com.example.data.repository.FakePriceRepository
import com.example.data.repository.PriceRepository
import com.example.ui.screens.quick.LifeDealsQuickScreen
import com.example.ui.theme.AppTheme
import com.example.viewmodel.QuickTabViewModel
import kotlinx.coroutines.flow.flow
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], qualifiers = "w320dp-h720dp")
class LifeDealsScreenTest {
    @get:Rule val compose = createComposeRule()

    @Test fun sourceFilterCopyGesturesAndThreadLinkAreIndependent() {
        val v2 = LifeDeal("v2ex:3", "云盘兑换", "V2EX", "https://www.v2ex.com/t/3", null)
        val xb = LifeDeal("xb:2", "话费活动", "线报酷", "https://new.xianbao.fun/deals/2.html", null)
        val prices = object : PriceRepository by FakePriceRepository() {
            override fun observeLifeDeals() = flow { emit(listOf(v2, xb)) }
        }
        val copies = mutableListOf<String>()
        var opened: String? = null
        val clipboard = object : ClipboardManager {
            override fun getText(): AnnotatedString? = null
            override fun setText(annotatedString: AnnotatedString) { copies.add(annotatedString.text) }
        }
        val browser = object : UriHandler {
            override fun openUri(uri: String) { opened = uri }
        }
        val model = QuickTabViewModel(prices)
        compose.setContent {
            CompositionLocalProvider(LocalClipboardManager provides clipboard, LocalUriHandler provides browser) {
                AppTheme(darkTheme = true) { LifeDealsQuickScreen(model) }
            }
        }
        compose.onNodeWithTag("life_source_线报酷").performClick()
        compose.onNodeWithText(v2.title).assertDoesNotExist()
        compose.onNodeWithText(xb.title).performClick()
        compose.onNodeWithText(xb.title).performTouchInput { longClick() }
        compose.runOnIdle {
            assertEquals(listOf(xb.title, xb.title), copies)
            assertNull(opened)
        }
        compose.onNodeWithText("查看原站 · new.xianbao.fun").performClick()
        compose.runOnIdle { assertEquals(xb.sourceUrl, opened) }
        compose.onNodeWithTag("life_source_all").performClick()
        compose.onNodeWithText(v2.title).assertIsDisplayed()
    }

    @Test fun loadsOnDemandAndCanRetryWithoutChangingOtherTabs() {
        var calls = 0
        val repository = object : PriceRepository by FakePriceRepository() {
            override fun observeLifeDeals() = flow {
                if (++calls == 1) error("活动加载失败")
                emit(listOf(LifeDeal("v2ex:3", "活动标题", "V2EX", "https://www.v2ex.com/t/3", null)))
            }
        }
        val model = QuickTabViewModel(repository)
        compose.runOnIdle { assertEquals(0, calls) }
        compose.setContent { AppTheme(darkTheme = false) { LifeDealsQuickScreen(model) } }
        compose.onNodeWithText("活动加载失败").assertIsDisplayed()
        compose.onNodeWithText("重试").performClick()
        compose.onNodeWithText("活动标题").assertIsDisplayed()
        compose.onNodeWithText("查看原站 · www.v2ex.com").assertIsDisplayed()
        compose.runOnIdle {
            assertEquals(2, calls)
            assertNull(model.uiState.value.watchlistError)
            assertNull(model.uiState.value.offersError)
            assertNull(model.uiState.value.historyError)
            assertNull(model.uiState.value.benchmarksError)
            assertNull(model.uiState.value.ordersError)
            assertNull(model.uiState.value.sourcesError)
        }
    }
}
