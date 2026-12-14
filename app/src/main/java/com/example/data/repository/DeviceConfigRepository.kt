package com.example.data.repository

import android.content.Context
import com.example.data.model.AppFontMode
import com.example.data.model.AppThemeMode
import com.example.data.model.AppUpdateInfo
import com.example.data.model.LatencyCheckResult
import com.example.data.model.LocalRelayKey
import com.example.data.model.QuickTabId
import com.example.data.security.LocalRelayKeyStore
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext

internal class DeviceConfigRepository(
    private val localRelayKeyStore: LocalRelayKeyStore,
    private val context: Context,
    private val onServerChange: (String) -> Unit,
    private val transport: ApiTransport = UrlConnectionTransport,
) : AppConfigRepository {

    private val prefs = context.getSharedPreferences("liteprice_prefs", Context.MODE_PRIVATE)
    private val _themeMode = MutableStateFlow(
        AppThemeMode.entries.find { it.name == prefs.getString("themeMode", null) } ?: AppThemeMode.SYSTEM,
    )
    private val _fontMode = MutableStateFlow(
        AppFontMode.entries.find { it.name == prefs.getString("fontMode", null) } ?: AppFontMode.SYSTEM_DEFAULT,
    )
    private val _enabledQuickTabs = MutableStateFlow(
        prefs.getStringSet("enabledQuickTabs", null)?.let { names ->
            QuickTabId.entries.filter { it.name in names }.take(MAX_OPTIONAL_QUICK_TABS)
        } ?: DEFAULT_QUICK_TABS,
    )
    private val _remoteBaseUrl = MutableStateFlow(savedOrigin(context))

    override fun observeThemeMode() = _themeMode.asStateFlow()

    override suspend fun setThemeMode(mode: AppThemeMode) {
        prefs.edit().putString("themeMode", mode.name).apply()
        _themeMode.value = mode
    }

    override fun observeFontMode() = _fontMode.asStateFlow()

    override suspend fun setFontMode(mode: AppFontMode) {
        prefs.edit().putString("fontMode", mode.name).apply()
        _fontMode.value = mode
    }

    override fun observeEnabledQuickTabs() = _enabledQuickTabs.asStateFlow()

    // Publish a single snapshot in the same order used by the Dock.
    @Synchronized
    private fun changeTabs(transform: (List<QuickTabId>) -> List<QuickTabId>?): Boolean {
        val next = transform(_enabledQuickTabs.value)?.sortedBy { it.ordinal } ?: return false
        if (next.size > MAX_OPTIONAL_QUICK_TABS) return false
        prefs.edit().putStringSet("enabledQuickTabs", next.map { it.name }.toSet()).apply()
        _enabledQuickTabs.value = next
        return true
    }

    override suspend fun toggleQuickTab(tabId: QuickTabId) = changeTabs { current ->
        if (tabId in current) current - tabId else current + tabId
    }

    override suspend fun replaceQuickTab(oldTab: QuickTabId, newTab: QuickTabId) = changeTabs { current ->
        if (oldTab !in current || newTab in current) null else current - oldTab + newTab
    }

    override suspend fun resetQuickTabs() {
        changeTabs { DEFAULT_QUICK_TABS }
    }

    override fun observeRemoteBaseUrl(): StateFlow<String> = _remoteBaseUrl.asStateFlow()

    override fun getRemoteBaseUrl(): String = _remoteBaseUrl.value

    override suspend fun saveRemoteBaseUrl(url: String): Result<String> = ioResult {
        val origin = serverAddress(url)
        require(origin != LEGACY_SERVER_PLACEHOLDER) { "请填写实际服务地址，或留空使用本地演示" }
        synchronized(this) {
            if (origin != _remoteBaseUrl.value) {
                onServerChange(origin)
                prefs.edit().putString("remoteBaseUrl", origin).apply()
                _remoteBaseUrl.value = origin
            }
        }
        origin
    }

    override suspend fun resetDefaultBaseUrl() = saveRemoteBaseUrl(DEFAULT_BASE_URL)

    override suspend fun testBaseUrlLatency(url: String): Result<LatencyCheckResult> =
        ioResult { probeHealth(url, transport) }

    private val preferences = context.getSharedPreferences("updates", Context.MODE_PRIVATE)

    override fun updateSettings() = UpdateSettings(
        automatic = preferences.getBoolean("automatic", true),
        mirror = preferences.getString("mirror", "").orEmpty(),
        skipped = preferences.getString("skipped", null),
    )

    override fun saveUpdateSettings(settings: UpdateSettings) {
        preferences.edit()
            .putBoolean("automatic", settings.automatic)
            .putString("mirror", settings.mirror)
            .putString("skipped", settings.skipped)
            .apply()
    }

    override suspend fun checkAppUpdate(): Result<AppUpdateInfo> =
        withContext(Dispatchers.IO) {
            runCatching { checkRelease(updateSettings().mirror) }
        }

    override suspend fun downloadUpdate(info: AppUpdateInfo, progress: (Float) -> Unit) =
        withContext(Dispatchers.IO) {
            downloadApk(context, info, progress)
        }

    override fun observeLocalRelayKeys(): Flow<List<LocalRelayKey>> = localRelayKeyStore.observeKeys()

    override suspend fun addLocalRelayKey(name: String, rawKey: String): Result<LocalRelayKey> =
        localRelayKeyStore.addKey(name, rawKey)

    override suspend fun updateLocalRelayKey(
        id: String,
        name: String,
        newRawKey: String?,
    ): Result<Unit> = localRelayKeyStore.updateKey(id, name, newRawKey)

    override suspend fun deleteLocalRelayKey(id: String): Result<Unit> =
        localRelayKeyStore.deleteKey(id)

    companion object {
        const val DEFAULT_BASE_URL = ""

        fun savedOrigin(context: Context): String {
            val raw = context.getSharedPreferences("liteprice_prefs", Context.MODE_PRIVATE)
                .getString("remoteBaseUrl", null).orEmpty()
            return runCatching { serverAddress(raw) }.getOrNull()
                ?.takeUnless { it == LEGACY_SERVER_PLACEHOLDER }.orEmpty()
        }
        val DEFAULT_QUICK_TABS = listOf(QuickTabId.STUDENT)
    }
}
