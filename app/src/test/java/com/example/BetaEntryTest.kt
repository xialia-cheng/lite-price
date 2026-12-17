package com.example

import android.content.Context
import android.os.Looper
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertTextContains
import androidx.compose.ui.test.hasScrollToIndexAction
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performScrollToKey
import androidx.compose.ui.test.performTextReplacement
import androidx.test.core.app.ApplicationProvider
import com.example.data.repository.AuthRepository
import com.example.data.repository.FakeAuthRepository
import com.example.data.repository.UpdateSettings
import com.example.di.AppContainer
import com.example.ui.navigation.LoginServerDialog
import com.example.ui.navigation.PriceBoardApp
import com.example.ui.screens.auth.ResetPasswordScreen
import com.example.ui.screens.profile.ProfileScreen
import com.example.ui.theme.AppTheme
import com.example.viewmodel.AuthViewModel
import com.example.viewmodel.ProfileViewModel
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], qualifiers = "w360dp-h800dp")
class BetaEntryTest {
    @get:Rule val compose = createComposeRule()

    private val container = AppContainer(ApplicationProvider.getApplicationContext<Context>())
    private val settings = container.appConfigRepository
    private val origin = "https://prices.example.org"

    @Test fun freshInstallRequiresAnExplicitDemoLogin() {
        settings.saveUpdateSettings(UpdateSettings(automatic = false))
        compose.setContent { AppTheme(darkTheme = false) { PriceBoardApp(container) } }
        compose.onNodeWithTag("login_configure_server").assertIsDisplayed()
        compose.onNodeWithTag("bottom_tab_home").assertDoesNotExist()
        assertEquals("", settings.getRemoteBaseUrl())
        assertNull(container.authRepository.currentUser.value)
        compose.onNodeWithText("进入演示模式").performScrollTo().performClick()
        shadowOf(Looper.getMainLooper()).idleFor(500, TimeUnit.MILLISECONDS)
        compose.waitForIdle()
        assertEquals("lin@example.com", container.authRepository.currentUser.value?.email)
        compose.onNodeWithTag("bottom_tab_home").assertExists()
    }

    @Test fun clearingTheLoginAddressCanBeCancelledAndNeverSignsInSilently() {
        runBlocking { settings.saveRemoteBaseUrl(origin).getOrThrow() }
        var closed = false
        compose.setContent { AppTheme(darkTheme = false) { LoginServerDialog(settings) { closed = true } } }
        compose.onNodeWithTag("login_server_address_input").performTextReplacement("")
        compose.onNodeWithText("保存").performClick()
        compose.onNodeWithText("取消").performClick()
        assertEquals(origin, settings.getRemoteBaseUrl())
        compose.onNodeWithText("保存").performClick()
        compose.onNodeWithTag("confirm_local_demo").performClick()
        compose.waitUntil(5000) { settings.getRemoteBaseUrl().isEmpty() }
        compose.runOnIdle {
            assertEquals(true, closed)
            assertNull(container.authRepository.currentUser.value)
        }
    }

    @Test fun profileResetAndBlankSaveBothRequireConfirmation() {
        runBlocking { settings.saveRemoteBaseUrl(origin).getOrThrow() }
        val model = ProfileViewModel(container.authRepository, container.priceRepository, settings)
        compose.setContent { AppTheme(darkTheme = false) { ProfileScreen(model, {}) } }
        compose.onNode(hasScrollToIndexAction()).performScrollToKey("remote_config_card")
        compose.onNodeWithTag("profile_reset_url_button").performScrollTo().performClick()
        compose.onNodeWithText("取消").performClick()
        assertEquals(origin, settings.getRemoteBaseUrl())
        compose.onNodeWithTag("profile_base_url_input").performScrollTo().performTextReplacement("")
        compose.onNodeWithTag("profile_save_url_button").performScrollTo().performClick()
        compose.onNodeWithTag("confirm_local_demo").assertIsDisplayed()
        assertEquals(origin, settings.getRemoteBaseUrl())
        compose.onNodeWithTag("confirm_local_demo").performClick()
        compose.waitUntil(5000) { settings.getRemoteBaseUrl().isEmpty() }
    }

    @Test fun remoteResetAcceptsOnlySixAsciiDigitsEvenOnPaste() {
        val auth = object : AuthRepository by FakeAuthRepository() { override val isDemo = false }
        val model = AuthViewModel(auth)
        compose.setContent { AppTheme(darkTheme = false) { ResetPasswordScreen(model, {}, {}, {}) } }
        compose.onNodeWithText("lin@example.com").assertDoesNotExist()
        compose.onNodeWithTag("reset_code_input").performTextReplacement("0a12-3４45 678")
        compose.onNodeWithTag("reset_code_input").assertTextContains("012345")
    }
}
