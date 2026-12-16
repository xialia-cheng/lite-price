package com.example

import com.example.data.repository.AuthRepository
import com.example.data.repository.FakeAuthRepository
import com.example.viewmodel.AuthViewModel
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class RegisterCodeTest {
    private val email = "user@example.org"
    private val invitation = "INV-2026-ALPHA"

    @Test fun demoRequiresARequestedCodeForThisEmailAndConsumesInviteOnlyOnSuccess() = runTest {
        val demo = FakeAuthRepository()
        suspend fun register(address: String, code: String) =
            demo.registerWithInviteCode(address, "password", invitation, code)
        assertTrue(register(email, "123456").isFailure)
        assertTrue(demo.requestRegisterCode(email, "missing").isFailure)
        assertTrue(demo.requestRegisterCode(email, invitation).getOrThrow().contains("123456"))
        assertTrue(register("other@example.org", "123456").isFailure)
        assertTrue(register(email, "654321").isFailure)
        assertEquals(email, register(email, "123456").getOrThrow().email)
        assertTrue(demo.requestRegisterCode(email, invitation).isFailure)
    }

    @Test fun failedSendCanRetryButSuccessStartsAnIndependentSixtySecondCooldown() = runTest {
        Dispatchers.setMain(StandardTestDispatcher(testScheduler))
        try {
            var sends = 0
            val auth = object : AuthRepository by FakeAuthRepository() {
                override suspend fun requestRegisterCode(email: String, inviteCode: String): Result<String> {
                    sends++
                    if (sends == 1) return Result.failure(IllegalArgumentException("邀请码无效"))
                    return Result.success("已发送")
                }
            }
            val vm = AuthViewModel(auth)
            fun send() = vm.requestRegisterCode(email, invitation)
            vm.requestRegisterCode("", invitation)
            vm.requestRegisterCode(email, " ")
            runCurrent()
            assertEquals(0, sends)
            send()
            send()
            assertTrue(vm.uiState.value.isSendingRegisterCode)
            runCurrent()
            assertEquals(1, sends)
            assertEquals("邀请码无效", vm.uiState.value.errorMessage)
            assertFalse(vm.uiState.value.isSubmitting)
            send()
            runCurrent()
            assertEquals(60, vm.uiState.value.registerCooldownSeconds)
            assertEquals(0, vm.uiState.value.resetCooldownSeconds)
            advanceTimeBy(59_999)
            assertEquals(1, vm.uiState.value.registerCooldownSeconds)
            send()
            runCurrent()
            assertEquals(2, sends)
            advanceTimeBy(1)
            runCurrent()
            assertEquals(0, vm.uiState.value.registerCooldownSeconds)
            send()
            advanceUntilIdle()
            assertEquals(3, sends)
        } finally {
            Dispatchers.resetMain()
        }
    }

    @Test fun registrationChecksSixAsciiDigitsAndCanSubmitDuringResendCooldown() = runTest {
        Dispatchers.setMain(StandardTestDispatcher(testScheduler))
        try {
            val vm = AuthViewModel(FakeAuthRepository())
            var registered = 0
            fun submit(code: String) =
                vm.registerWithInviteCode(email, "password", "password", invitation, code) { registered++ }
            vm.requestRegisterCode(email, invitation)
            advanceTimeBy(500)
            assertTrue(vm.uiState.value.registerCooldownSeconds > 0)
            for (invalid in listOf("", "12345", "1234567", "12345a", "１２３４５６")) {
                submit(invalid)
                assertFalse(vm.uiState.value.isSubmitting)
                assertEquals("请输入 6 位数字邮箱验证码", vm.uiState.value.errorMessage)
            }
            submit("123456")
            submit("123456")
            advanceUntilIdle()
            assertEquals(1, registered)
        } finally {
            Dispatchers.resetMain()
        }
    }
}
