package com.example

import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.hasScrollToIndexAction
import androidx.compose.ui.test.hasTestTag
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollToNode
import androidx.compose.ui.test.performSemanticsAction
import androidx.compose.ui.text.TextLayoutResult
import com.example.data.repository.FakePriceRepository
import com.example.data.repository.PriceRepository
import com.example.ui.screens.detail.OfferDetailScreen
import com.example.ui.theme.AppTheme
import com.example.viewmodel.OfferDetailViewModel
import kotlinx.coroutines.flow.map
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], qualifiers = "w320dp-h720dp")
class OfferLayoutTest {
    @get:Rule val compose = createComposeRule()

    @Test fun attributionStartsAtTwoLinesAndCanExpandAndCollapse() {
        val sources = (1..6).joinToString("\n") { "来源 $it" }
        val fake = FakePriceRepository()
        val repository = object : PriceRepository by fake {
            override fun observeOfferDetail(spuId: String) = fake.observeOfferDetail(spuId).map {
                it?.copy(summary = it.summary.copy(attribution = sources))
            }
        }
        val model = OfferDetailViewModel("spu-chatgpt-plus-1m", repository)
        compose.setContent {
            AppTheme(darkTheme = false) { OfferDetailScreen(model, onBack = {}) }
        }
        fun layout(): TextLayoutResult {
            val results = mutableListOf<TextLayoutResult>()
            compose.onNodeWithTag("detail_attribution")
                .performSemanticsAction(SemanticsActions.GetTextLayoutResult) { it(results) }
            return results.single()
        }
        assertEquals(2, layout().lineCount)
        assertTrue(layout().isLineEllipsized(1))
        compose.onNodeWithText("展开全部来源 ▾").performClick()
        assertEquals(6, layout().lineCount)
        assertEquals(sources.length, layout().getLineEnd(5))
        compose.onNodeWithText("收起 ▴").performClick()
        assertEquals(2, layout().lineCount)
    }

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
