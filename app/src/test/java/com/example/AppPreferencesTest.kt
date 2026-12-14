package com.example

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import com.example.data.model.AppFontMode
import com.example.data.model.AppThemeMode
import com.example.data.model.QuickTabId
import com.example.data.repository.FakeAppConfigRepository
import com.example.di.AppContainer
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class AppPreferencesTest {
    private val context = ApplicationProvider.getApplicationContext<Context>()
    private fun open() = AppContainer(context).appConfigRepository

    @Test fun restoresThemeFontAndNormalizedServiceAddress() = runTest {
        val config = open()
        assertEquals(AppThemeMode.SYSTEM, config.observeThemeMode().value)
        config.setThemeMode(AppThemeMode.LIGHT)
        config.setFontMode(AppFontMode.FINANCE_REFINED)
        config.saveRemoteBaseUrl(" https://prices.example.org/ ").getOrThrow()

        val restored = open()
        assertEquals(AppThemeMode.LIGHT, restored.observeThemeMode().value)
        assertEquals(AppFontMode.FINANCE_REFINED, restored.observeFontMode().value)
        assertEquals("https://prices.example.org", restored.getRemoteBaseUrl())
        assertTrue(restored.saveRemoteBaseUrl("invalid").isFailure)
        assertEquals(restored.getRemoteBaseUrl(), open().observeRemoteBaseUrl().value)
        restored.resetDefaultBaseUrl().getOrThrow()
        restored.setThemeMode(AppThemeMode.DARK)
        assertEquals(AppThemeMode.DARK, open().observeThemeMode().value)
        assertEquals(FakeAppConfigRepository.DEFAULT_BASE_URL, open().getRemoteBaseUrl())
    }

    @Test fun replacingAFullDockPreservesLimitOrderAndEmptySelection() = runTest {
        val config = open()
        assertTrue(config.toggleQuickTab(QuickTabId.ORDERS))
        assertFalse(config.toggleQuickTab(QuickTabId.RELAY))
        assertFalse(config.replaceQuickTab(QuickTabId.STUDENT, QuickTabId.ORDERS))
        assertFalse(config.replaceQuickTab(QuickTabId.LATENCY, QuickTabId.RELAY))
        assertTrue(config.replaceQuickTab(QuickTabId.ORDERS, QuickTabId.RELAY))
        val restored = open()
        assertEquals(listOf(QuickTabId.RELAY, QuickTabId.STUDENT), restored.observeEnabledQuickTabs().value)
        restored.toggleQuickTab(QuickTabId.STUDENT)
        restored.toggleQuickTab(QuickTabId.RELAY)
        assertTrue(open().observeEnabledQuickTabs().value.isEmpty())
        restored.resetQuickTabs()
        assertEquals(listOf(QuickTabId.STUDENT), open().observeEnabledQuickTabs().value)
    }
}
