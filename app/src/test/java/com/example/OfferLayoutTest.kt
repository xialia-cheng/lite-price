package com.example

import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.hasScrollToIndexAction
import androidx.compose.ui.test.hasTestTag
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performScrollToNode
import com.example.data.repository.FakePriceRepository
import com.example.ui.screens.detail.OfferDetailScreen
import com.example.ui.theme.AppTheme
import com.example.viewmodel.OfferDetailViewModel
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], qualifiers = "w320dp-h720dp")
class OfferLayoutTest {
    @get:Rule val compose = createComposeRule()

    @Test fun quoteFooterRemainsVisibleWhenTagsWrap() {
        val model = OfferDetailViewModel("spu-chatgpt-plus-1m", FakePriceRepository())
        compose.setContent {
            AppTheme(darkTheme = false) { OfferDetailScreen(model, onBack = {}) }
        }
        compose.onNode(hasScrollToIndexAction()).performScrollToNode(hasTestTag("quote_card_q-gpt-1"))
        compose.onNodeWithText("采集 12-13 08:32 · 核验 12-13 08:39").assertIsDisplayed()
        compose.onNodeWithTag("quote_open_q-gpt-1").assertIsDisplayed()
    }
}
