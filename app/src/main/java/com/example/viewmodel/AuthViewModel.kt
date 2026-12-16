package com.example.viewmodel

import kotlinx.coroutines.CancellationException
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.example.BuildConfig
import com.example.data.repository.AuthRepository
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class AuthUiState(
    val isSubmitting: Boolean = false,
    val errorMessage: String? = null,
    val registerNotice: String? = null,
    val registerCooldownSeconds: Int = 0,
    val isSendingRegisterCode: Boolean = false,
    val resetNotice: String? = null,
    val resetCooldownSeconds: Int = 0,
    val resetSucceeded: Boolean = false,
    val isSendingResetCode: Boolean = false,
    val isResettingPassword: Boolean = false,
)

class AuthViewModel(
    private val authRepository: AuthRepository,
) : ViewModel() {

    private val _uiState = MutableStateFlow(AuthUiState())
    val uiState: StateFlow<AuthUiState> = _uiState.asStateFlow()

    private var cooldownJob: Job? = null
    val isDemo: Boolean get() = authRepository.isDemo
    val canSkipLogin: Boolean get() = BuildConfig.DEBUG && isDemo

    fun clearFeedback() {
        _uiState.update { it.copy(errorMessage = null, resetSucceeded = false) }
    }

    fun login(email: String, password: String, onSuccess: () -> Unit) {
        if (_uiState.value.isSubmitting) return
        viewModelScope.launch {
            _uiState.update { it.copy(isSubmitting = true, errorMessage = null) }
            val result = try {
                authRepository.login(email, password)
            } catch (t: Throwable) {
                if (t is CancellationException) throw t
                Result.failure(t)
            }
            result.fold(
                onSuccess = {
                    _uiState.update { it.copy(isSubmitting = false, errorMessage = null) }
                    onSuccess()
                },
                onFailure = { err ->
                    if (err is CancellationException) throw err
                    _uiState.update {
                        it.copy(
                            isSubmitting = false,
                            errorMessage = err.message ?: "登录失败，请检查网络或账号后重试",
                        )
                    }
                },
            )
        }
    }

    private fun registrationError(email: String, inviteCode: String): String? = when {
        email.isBlank() || '@' !in email -> "请输入有效的注册邮箱"
        inviteCode.isBlank() -> "请输入邀请码"
        else -> null
    }

    fun clearRegisterFeedback() {
        _uiState.update { it.copy(errorMessage = null, registerNotice = null) }
    }

    fun requestRegisterCode(email: String, inviteCode: String) {
        if (_uiState.value.isSubmitting || _uiState.value.registerCooldownSeconds > 0) return
        registrationError(email, inviteCode)?.let { error ->
            _uiState.update { it.copy(errorMessage = error, registerNotice = null) }
            return
        }
        _uiState.update {
            it.copy(isSubmitting = true, isSendingRegisterCode = true, errorMessage = null, registerNotice = null)
        }
        viewModelScope.launch {
            val notice = try {
                authRepository.requestRegisterCode(email, inviteCode).getOrThrow()
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                _uiState.update {
                    it.copy(
                        isSubmitting = false,
                        isSendingRegisterCode = false,
                        errorMessage = e.message ?: "发送验证码失败，请稍后重试",
                    )
                }
                return@launch
            }
            _uiState.update {
                it.copy(
                    isSubmitting = false,
                    isSendingRegisterCode = false,
                    registerNotice = notice,
                    registerCooldownSeconds = 60,
                )
            }
            for (remaining in 59 downTo 0) {
                delay(1000)
                _uiState.update { it.copy(registerCooldownSeconds = remaining) }
            }
        }
    }

    fun registerWithInviteCode(
        email: String,
        password: String,
        confirmPassword: String,
        inviteCode: String,
        verificationCode: String,
        onSuccess: () -> Unit,
    ) {
        if (_uiState.value.isSubmitting) return
        val code = verificationCode.trim()
        val error = registrationError(email, inviteCode) ?: when {
            code.length != 6 || code.any { it !in '0'..'9' } -> "请输入 6 位数字邮箱验证码"
            password.length < 8 -> "注册密码需不少于 8 位字符"
            password != confirmPassword -> "两次输入的密码不一致"
            else -> null
        }
        if (error != null) {
            _uiState.update { it.copy(errorMessage = error) }
            return
        }
        _uiState.update { it.copy(isSubmitting = true, errorMessage = null) }
        viewModelScope.launch {
            val result = try {
                authRepository.registerWithInviteCode(email, password, inviteCode, code)
            } catch (t: Throwable) {
                if (t is CancellationException) throw t
                Result.failure(t)
            }
            result.fold(
                onSuccess = {
                    _uiState.update { it.copy(isSubmitting = false, errorMessage = null) }
                    onSuccess()
                },
                onFailure = { err ->
                    if (err is CancellationException) throw err
                    _uiState.update {
                        it.copy(
                            isSubmitting = false,
                            errorMessage = err.message ?: "注册失败，请检查邀请码后重试",
                        )
                    }
                },
            )
        }
    }

    fun sendResetCode(email: String) {
        if (_uiState.value.isSubmitting || _uiState.value.resetCooldownSeconds > 0) return
        viewModelScope.launch {
            _uiState.update { it.copy(isSubmitting = true, isSendingResetCode = true, errorMessage = null, resetSucceeded = false) }
            val result = try {
                authRepository.sendResetCode(email)
            } catch (t: Throwable) {
                if (t is CancellationException) throw t
                Result.failure(t)
            }
            result.fold(
                onSuccess = { notice ->
                    _uiState.update {
                        it.copy(
                            isSubmitting = false,
                            isSendingResetCode = false,
                            resetNotice = notice,
                            errorMessage = null,
                        )
                    }
                    startCooldown()
                },
                onFailure = { err ->
                    if (err is CancellationException) throw err
                    _uiState.update {
                        it.copy(
                            isSubmitting = false,
                            isSendingResetCode = false,
                            errorMessage = err.message ?: "发送验证码失败，请稍后重试",
                        )
                    }
                },
            )
        }
    }

    fun confirmResetPassword(
        email: String,
        code: String,
        newPassword: String,
        onSuccess: () -> Unit,
    ) {
        if (_uiState.value.isSubmitting) return
        viewModelScope.launch {
            _uiState.update { it.copy(isSubmitting = true, isResettingPassword = true, errorMessage = null) }
            val result = try {
                authRepository.confirmResetPassword(email, code, newPassword)
            } catch (t: Throwable) {
                if (t is CancellationException) throw t
                Result.failure(t)
            }
            result.fold(
                onSuccess = {
                    _uiState.update {
                        it.copy(
                            isSubmitting = false,
                            isResettingPassword = false,
                            errorMessage = null,
                            resetSucceeded = true,
                        )
                    }
                    onSuccess()
                },
                onFailure = { err ->
                    if (err is CancellationException) throw err
                    _uiState.update {
                        it.copy(
                            isSubmitting = false,
                            isResettingPassword = false,
                            errorMessage = err.message ?: "重置密码失败，请核对验证码",
                        )
                    }
                },
            )
        }
    }

    fun debugSkipLogin(onSuccess: () -> Unit) {
        if (!canSkipLogin) return
        authRepository.debugSkipLogin()
        onSuccess()
    }

    private fun startCooldown() {
        cooldownJob?.cancel()
        cooldownJob = viewModelScope.launch {
            for (remaining in 60 downTo 1) {
                _uiState.update { it.copy(resetCooldownSeconds = remaining) }
                delay(1000)
            }
            _uiState.update { it.copy(resetCooldownSeconds = 0) }
        }
    }

    companion object {
        fun factory(authRepository: AuthRepository): ViewModelProvider.Factory =
            object : ViewModelProvider.Factory {
                @Suppress("UNCHECKED_CAST")
                override fun <T : ViewModel> create(modelClass: Class<T>): T {
                    return AuthViewModel(authRepository) as T
                }
            }
    }
}
