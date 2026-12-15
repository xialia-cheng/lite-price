package com.example

import androidx.compose.ui.test.assertIsDisplayed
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
            assertNull(model.uiState.value.errorMessage)
        }
    }
}
