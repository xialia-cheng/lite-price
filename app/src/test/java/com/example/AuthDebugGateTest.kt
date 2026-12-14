package com.example

import com.example.data.repository.AuthRepository
import com.example.data.repository.FakeAuthRepository
import com.example.viewmodel.AuthViewModel
import org.junit.Assert.assertEquals
import org.junit.Test

class AuthDebugGateTest {
    @Test fun previewRequiresBothDebugBuildAndDemoRepository() {
        for (demoMode in listOf(false, true)) {
            var skips = 0
            var navigations = 0
            val repository = object : AuthRepository by FakeAuthRepository() {
                override val isDemo = demoMode
                override fun debugSkipLogin() { skips++ }
            }
            val state = AuthViewModel(repository)
            state.debugSkipLogin { navigations++ }
            val expected = if (BuildConfig.DEBUG && demoMode) 1 else 0
            assertEquals(expected, skips)
            assertEquals(expected, navigations)
            assertEquals(expected == 1, state.canSkipLogin)
        }
    }
}
