package com.example

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.assertIsSelected
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTextReplacement
import androidx.compose.ui.unit.dp
import com.example.data.repository.AuthRepository
import com.example.data.repository.FakeAuthRepository
import com.example.data.repository.UpdateSettings
import com.example.ui.screens.auth.LoginScreen
import com.example.ui.screens.auth.RegisterScreen
import com.example.ui.screens.profile.UpdatePreferences
import com.example.ui.theme.AppTheme
import com.example.viewmodel.AuthViewModel
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], qualifiers = "w320dp-h720dp")
class MirrorAndLoginUiTest {
    @get:Rule val compose = createComposeRule()

    @Test fun equalMirrorColumnsAndCustomPrefixNeedsExplicitApply() {
        val settings = mutableStateOf(UpdateSettings())
        compose.setContent {
            AppTheme(darkTheme = false) {
                Column(Modifier.padding(24.dp)) {
                    UpdatePreferences(settings.value) { settings.value = it }
                }
            }
        }
        val cells = listOf("mirror_0", "mirror_1", "mirror_2", "mirror_custom").map {
            compose.onNodeWithTag(it).fetchSemanticsNode().boundsInRoot
        }
        cells.forEach { assertEquals(cells.first().width, it.width, 1f) }
        assertEquals(cells[0].top, cells[1].top, 1f)
        assertEquals(cells[2].top, cells[3].top, 1f)
        assertEquals(cells[0].left, cells[2].left, 1f)
        assertTrue(cells[2].top > cells[0].bottom)
        assertTrue(cells[1].left > cells[0].right)
        compose.onNodeWithTag("mirror_1").performClick()
        compose.onNodeWithTag("mirror_1").assertIsSelected()
        compose.onNodeWithTag("mirror_custom").performClick()
        val input = compose.onNodeWithTag("mirror_custom_input")
        val apply = compose.onNodeWithTag("mirror_apply")
        input.performTextReplacement("http://mirror.example.org/")
        apply.assertIsNotEnabled()
        input.performTextReplacement("https://mirror.example.org")
        apply.assertIsEnabled()
        compose.onNodeWithText("待应用（点击右侧「应用」生效）").assertIsDisplayed()
        assertEquals("https://ghfast.top/", settings.value.mirror)
        apply.performClick()
        compose.onNodeWithText("当前镜像 · https://mirror.example.org/").assertIsDisplayed()
        assertEquals("https://mirror.example.org/", settings.value.mirror)
        apply.assertIsNotEnabled()
        compose.onNodeWithTag("mirror_0").performClick()
        compose.onNodeWithTag("mirror_0").assertIsSelected()
        assertEquals("", settings.value.mirror)
    }

    @Test fun sendingARegistrationCodeRequiresBothEmailAndInvite() {
        val viewModel = AuthViewModel(object : AuthRepository by FakeAuthRepository() {
            override val isDemo = false
        })
        compose.setContent {
            AppTheme(darkTheme = false) { RegisterScreen(viewModel, {}, {}) }
        }
        val send = compose.onNodeWithTag("register_send_code_button")
        send.assertIsNotEnabled()
        compose.onNodeWithTag("register_email_input").performTextReplacement("user@example.org")
        send.assertIsNotEnabled()
        compose.onNodeWithTag("register_invite_code_input").performTextReplacement("INV-2026-ALPHA")
        send.assertIsEnabled()
        compose.onNodeWithTag("register_verification_code_input").performTextReplacement("001234")
        compose.onNodeWithTag("register_submit_button").assertExists()
    }

    @Test fun remoteLoginHasServerConfigurationButNoPreviewSkip() {
        val remote = object : AuthRepository by FakeAuthRepository() {
            override val isDemo = false
        }
        val viewModel = AuthViewModel(remote)
        var configured = false
        compose.setContent {
            AppTheme(darkTheme = false) {
                LoginScreen(viewModel, {}, {}, {}, onConfigureServer = { configured = true })
            }
        }
        compose.onNodeWithTag("debug_skip_login_pill").assertDoesNotExist()
        compose.onNodeWithTag("login_configure_server").performClick()
        compose.runOnIdle { assertTrue(configured) }
    }
}
