package com.example.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.example.data.model.AppFontMode
import com.example.data.model.AppThemeMode
import com.example.data.model.AppUpdateInfo
import com.example.data.model.FavoriteOfferItem
import com.example.data.model.LatencyCheckResult
import com.example.data.model.LocalRelayKey
import com.example.data.model.UserAccount
import com.example.data.repository.AppConfigRepository
import com.example.data.repository.AuthRepository
import com.example.data.repository.PriceRepository
import com.example.data.repository.UpdateSettings
import java.io.File
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class ProfileUiState(
    val user: UserAccount? = null,
    val favorites: List<FavoriteOfferItem> = emptyList(),
    val isRefreshingFavorites: Boolean = false,
    val fontMode: AppFontMode = AppFontMode.SYSTEM_DEFAULT,
    val themeMode: AppThemeMode = AppThemeMode.SYSTEM,
    val localKeys: List<LocalRelayKey> = emptyList(),
    val remoteBaseUrlInput: String = "",
    val savedRemoteBaseUrl: String = "",
    val isTestingLatency: Boolean = false,
    val latencyResult: LatencyCheckResult? = null,
    val isSavingConfig: Boolean = false,
    val settings: UpdateSettings = UpdateSettings(),
    val downloadProgress: Float? = null,
    val updateError: String? = null,
    val readyApk: File? = null,
    val isCheckingUpdate: Boolean = false,
    val updateInfo: AppUpdateInfo? = null,
    val isSubmittingPassword: Boolean = false,
    val isSubmittingAccountAction: Boolean = false,
    val snackbarMessage: String? = null,
    val errorMessage: String? = null,
)

class ProfileViewModel(
    private val authRepository: AuthRepository,
    private val priceRepository: PriceRepository,
    private val appConfigRepository: AppConfigRepository,
) : ViewModel() {

    val isDemo: Boolean get() = authRepository.isDemo

    private val _uiState = MutableStateFlow(
        ProfileUiState(
            settings = appConfigRepository.updateSettings(),
            user = authRepository.currentUser.value,
            fontMode = appConfigRepository.observeFontMode().value,
            themeMode = appConfigRepository.observeThemeMode().value,
            remoteBaseUrlInput = appConfigRepository.getRemoteBaseUrl(),
            savedRemoteBaseUrl = appConfigRepository.getRemoteBaseUrl(),
        ),
    )
    val uiState: StateFlow<ProfileUiState> = _uiState.asStateFlow()

    private val retryTrigger = MutableStateFlow(0L)

    init {
        observeAllStreams()
    }

    private fun observeWithRetry(block: suspend () -> Unit) = viewModelScope.launch {
        retryTrigger.collectLatest {
            try { block() } catch (e: CancellationException) { throw e }
            catch (e: Exception) {
                _uiState.update { it.copy(errorMessage = e.message ?: "读取设置失败，请重试") }
            }
        }
    }

    private fun observeAllStreams() {
        observeWithRetry {
            authRepository.currentUser.collect { account ->
                _uiState.update { it.copy(user = account) }
            }
        }

        observeWithRetry {
            priceRepository.observeFavoritesWithPriceDelta()
                .catch { err ->
                    if (err is CancellationException) throw err
                    _uiState.update { it.copy(errorMessage = err.message ?: "读取收藏涨跌失败") }
                }
                .collect { favorites ->
                    _uiState.update { it.copy(favorites = favorites, errorMessage = null) }
                }
        }

        observeWithRetry {
            appConfigRepository.observeFontMode().collect { mode ->
                _uiState.update { it.copy(fontMode = mode) }
            }
        }

        observeWithRetry {
            appConfigRepository.observeThemeMode().collect { mode ->
                _uiState.update { it.copy(themeMode = mode) }
            }
        }

        observeWithRetry {
            appConfigRepository.observeLocalRelayKeys()
                .catch { e ->
                    if (e is CancellationException) throw e
                    _uiState.update { it.copy(localKeys = emptyList(), snackbarMessage = "无法读取本机加密密钥，请检查设备安全设置") }
                }
                .collect { keys ->
                    _uiState.update { it.copy(localKeys = keys) }
                }
        }

        observeWithRetry {
            appConfigRepository.observeRemoteBaseUrl().collect { url ->
                _uiState.update { it.copy(savedRemoteBaseUrl = url) }
            }
        }
    }

    fun consumeSnackbar() {
        _uiState.update { it.copy(snackbarMessage = null) }
    }

    fun refreshFavorites() {
        retryTrigger.update { it + 1 }
        if (_uiState.value.isRefreshingFavorites) return
        viewModelScope.launch {
            _uiState.update { it.copy(isRefreshingFavorites = true) }
            val result = try {
                priceRepository.refreshFavoritesSnapshot()
            } catch (t: Throwable) {
                if (t is CancellationException) throw t
                Result.failure(t)
            }
            _uiState.update {
                it.copy(
                    isRefreshingFavorites = false,
                    snackbarMessage = result.fold(
                        onSuccess = { "已刷新最新收藏行情涨跌" },
                        onFailure = { err -> err.message ?: "刷新收藏失败，请重试" },
                    ),
                )
            }
        }
    }

    fun setFontMode(mode: AppFontMode) {
        viewModelScope.launch {
            try {
                appConfigRepository.setFontMode(mode)
                _uiState.update {
                    it.copy(
                        snackbarMessage = if (mode == AppFontMode.SYSTEM_DEFAULT) {
                            "已切换：跟随系统默认字体"
                        } else {
                            "已切换：精细金融数字排版"
                        },
                    )
                }
            } catch (t: Throwable) {
                if (t is CancellationException) throw t
                _uiState.update { it.copy(snackbarMessage = t.message ?: "字体切换失败") }
            }
        }
    }

    fun setThemeMode(mode: AppThemeMode) {
        viewModelScope.launch { appConfigRepository.setThemeMode(mode) }
    }

    fun addLocalRelayKey(siteName: String, rawKey: String, onSuccess: () -> Unit) {
        if (_uiState.value.isSavingConfig) return
        viewModelScope.launch {
            _uiState.update { it.copy(isSavingConfig = true) }
            val result = try {
                appConfigRepository.addLocalRelayKey(siteName, rawKey)
            } catch (t: Throwable) {
                if (t is CancellationException) throw t
                Result.failure(t)
            }
            result.fold(
                onSuccess = { saved ->
                    _uiState.update {
                        it.copy(
                            isSavingConfig = false,
                            snackbarMessage = "已本地加密保存：${saved.maskedKey}",
                        )
                    }
                    onSuccess()
                },
                onFailure = { err ->
                    if (err is CancellationException) throw err
                    _uiState.update {
                        it.copy(
                            isSavingConfig = false,
                            snackbarMessage = err.message ?: "保存密钥失败",
                        )
                    }
                },
            )
        }
    }

    fun updateLocalRelayKey(id: String, siteName: String, newRawKey: String?, onSuccess: () -> Unit) {
        if (_uiState.value.isSavingConfig) return
        viewModelScope.launch {
            _uiState.update { it.copy(isSavingConfig = true) }
            val result = try {
                appConfigRepository.updateLocalRelayKey(id, siteName, newRawKey)
            } catch (t: Throwable) {
                if (t is CancellationException) throw t
                Result.failure(t)
            }
            result.fold(
                onSuccess = {
                    _uiState.update {
                        it.copy(isSavingConfig = false, snackbarMessage = "已更新本地中转 Key")
                    }
                    onSuccess()
                },
                onFailure = { err ->
                    if (err is CancellationException) throw err
                    _uiState.update {
                        it.copy(isSavingConfig = false, snackbarMessage = err.message ?: "更新失败")
                    }
                },
            )
        }
    }

    fun deleteLocalRelayKey(id: String) {
        viewModelScope.launch {
            val result = try {
                appConfigRepository.deleteLocalRelayKey(id)
            } catch (t: Throwable) {
                if (t is CancellationException) throw t
                Result.failure(t)
            }
            _uiState.update {
                it.copy(
                    snackbarMessage = result.fold(
                        onSuccess = { "已从本机加密容器删除该 Key" },
                        onFailure = { err -> err.message ?: "删除失败" },
                    ),
                )
            }
        }
    }

    fun updateBaseUrlInput(value: String) {
        _uiState.update { it.copy(remoteBaseUrlInput = value, latencyResult = null) }
    }

    fun testBaseUrlLatency() {
        if (_uiState.value.isTestingLatency) return
        val url = _uiState.value.remoteBaseUrlInput
        viewModelScope.launch {
            _uiState.update { it.copy(isTestingLatency = true, latencyResult = null) }
            val result = try {
                appConfigRepository.testBaseUrlLatency(url)
            } catch (t: Throwable) {
                if (t is CancellationException) throw t
                Result.failure(t)
            }
            result.fold(
                onSuccess = { latency ->
                    _uiState.update {
                        it.copy(
                            isTestingLatency = false,
                            latencyResult = latency,
                            snackbarMessage = if (latency.isReachable) {
                                "连通成功 (${latency.latencyMs}ms · ${latency.serverVersion})"
                            } else {
                                "服务地址不可达，请检查配置"
                            },
                        )
                    }
                },
                onFailure = { err ->
                    if (err is CancellationException) throw err
                    _uiState.update {
                        it.copy(
                            isTestingLatency = false,
                            snackbarMessage = err.message ?: "测速失败",
                        )
                    }
                },
            )
        }
    }

    fun saveRemoteBaseUrl() {
        if (_uiState.value.isSavingConfig) return
        val url = _uiState.value.remoteBaseUrlInput
        viewModelScope.launch {
            _uiState.update { it.copy(isSavingConfig = true) }
            val result = try {
                appConfigRepository.saveRemoteBaseUrl(url)
            } catch (t: Throwable) {
                if (t is CancellationException) throw t
                Result.failure(t)
            }
            result.fold(
                onSuccess = { saved ->
                    _uiState.update {
                        it.copy(
                            isSavingConfig = false,
                            remoteBaseUrlInput = saved,
                            snackbarMessage = if (saved.isEmpty()) "已切换为本地演示" else "远程 BaseURL 已保存",
                        )
                    }
                },
                onFailure = { err ->
                    if (err is CancellationException) throw err
                    _uiState.update {
                        it.copy(
                            isSavingConfig = false,
                            snackbarMessage = err.message ?: "保存 BaseURL 失败",
                        )
                    }
                },
            )
        }
    }

    fun resetDefaultBaseUrl() {
        if (_uiState.value.isSavingConfig) return
        viewModelScope.launch {
            _uiState.update { it.copy(isSavingConfig = true) }
            val result = try {
                appConfigRepository.resetDefaultBaseUrl()
            } catch (t: Throwable) {
                if (t is CancellationException) throw t
                Result.failure(t)
            }
            result.fold(
                onSuccess = { defaultUrl ->
                    _uiState.update {
                        it.copy(
                            isSavingConfig = false,
                            remoteBaseUrlInput = defaultUrl,
                            latencyResult = null,
                            snackbarMessage = "已切换为本地演示",
                        )
                    }
                },
                onFailure = { err ->
                    if (err is CancellationException) throw err
                    _uiState.update {
                        it.copy(isSavingConfig = false, snackbarMessage = err.message ?: "重置失败")
                    }
                },
            )
        }
    }

    fun saveSettings(settings: UpdateSettings) {
        appConfigRepository.saveUpdateSettings(settings)
        _uiState.update { it.copy(settings = settings) }
    }

    private var startupChecked = false

    fun checkOnStartup() {
        if (startupChecked) return
        startupChecked = true
        if (uiState.value.settings.automatic) checkAppUpdate(automatic = true)
    }

    fun checkAppUpdate(automatic: Boolean = false) {
        if (uiState.value.isCheckingUpdate) return
        val channel = uiState.value.settings.mirror
        viewModelScope.launch {
            _uiState.update { it.copy(isCheckingUpdate = true) }
            val info = appConfigRepository.checkAppUpdate().getOrNull()
            _uiState.update { state ->
                val silent = automatic && (!state.settings.automatic ||
                    state.settings.skipped == info?.latestVersion || channel != state.settings.mirror)
                state.copy(
                    isCheckingUpdate = false,
                    updateInfo = info?.takeIf { it.hasUpdate && !silent },
                    snackbarMessage = when {
                        automatic -> state.snackbarMessage
                        info == null -> "检查更新失败，请检查网络或切换镜像"
                        !info.hasUpdate -> "已是最新版"
                        else -> state.snackbarMessage
                    },
                )
            }
        }
    }

    fun dismissUpdate(skip: Boolean = false) {
        val state = uiState.value
        if (state.downloadProgress != null) return
        if (skip) saveSettings(state.settings.copy(skipped = state.updateInfo?.latestVersion))
        _uiState.update { it.copy(updateInfo = null, readyApk = null, updateError = null) }
    }

    fun downloadUpdate() {
        val info = uiState.value.updateInfo ?: return
        if (uiState.value.downloadProgress != null) return
        viewModelScope.launch {
            _uiState.update { it.copy(downloadProgress = -1f, updateError = null) }
            try {
                val apk = appConfigRepository.downloadUpdate(info) { fraction ->
                    _uiState.update { it.copy(downloadProgress = fraction) }
                }
                _uiState.update { it.copy(downloadProgress = null, readyApk = apk) }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                installationFailed("下载或安装包校验失败，请检查网络、版本和签名")
            }
        }
    }

    fun installationFailed(message: String) {
        _uiState.update { it.copy(downloadProgress = null, readyApk = null, updateError = message) }
    }

    fun changePassword(oldPwd: String, newPwd: String, onSuccess: () -> Unit) {
        if (_uiState.value.isSubmittingPassword) return
        viewModelScope.launch {
            _uiState.update { it.copy(isSubmittingPassword = true) }
            val result = try {
                authRepository.changePassword(oldPwd, newPwd)
            } catch (t: Throwable) {
                if (t is CancellationException) throw t
                Result.failure(t)
            }
            result.fold(
                onSuccess = {
                    _uiState.update {
                        it.copy(
                            isSubmittingPassword = false,
                            snackbarMessage = "密码已修改，当前 30 天会话保持有效",
                        )
                    }
                    onSuccess()
                },
                onFailure = { err ->
                    if (err is CancellationException) throw err
                    _uiState.update {
                        it.copy(
                            isSubmittingPassword = false,
                            snackbarMessage = err.message ?: "修改密码失败",
                        )
                    }
                },
            )
        }
    }

    fun logout(onCleared: () -> Unit) {
        if (_uiState.value.isSubmittingAccountAction) return
        viewModelScope.launch {
            _uiState.update { it.copy(isSubmittingAccountAction = true) }
            try {
                authRepository.logout()
            } finally {
                _uiState.update { it.copy(isSubmittingAccountAction = false) }
                onCleared()
            }
        }
    }

    fun deleteAccount(password: String, onDeleted: () -> Unit) {
        if (_uiState.value.isSubmittingAccountAction) return
        viewModelScope.launch {
            _uiState.update { it.copy(isSubmittingAccountAction = true) }
            val result = try {
                authRepository.deleteAccount(password)
            } catch (t: Throwable) {
                if (t is CancellationException) throw t
                Result.failure(t)
            }
            result.fold(
                onSuccess = {
                    _uiState.update { it.copy(isSubmittingAccountAction = false) }
                    onDeleted()
                },
                onFailure = { err ->
                    if (err is CancellationException) throw err
                    _uiState.update {
                        it.copy(
                            isSubmittingAccountAction = false,
                            snackbarMessage = err.message ?: "注销失败，请稍后重试",
                        )
                    }
                },
            )
        }
    }

    companion object {
        fun factory(
            authRepository: AuthRepository,
            priceRepository: PriceRepository,
            appConfigRepository: AppConfigRepository,
        ): ViewModelProvider.Factory = object : ViewModelProvider.Factory {
            @Suppress("UNCHECKED_CAST")
            override fun <T : ViewModel> create(modelClass: Class<T>): T {
                return ProfileViewModel(
                    authRepository = authRepository,
                    priceRepository = priceRepository,
                    appConfigRepository = appConfigRepository,
                ) as T
            }
        }
    }
}
