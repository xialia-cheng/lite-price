package com.example.data.repository

import com.example.data.model.AppFontMode
import com.example.data.model.AppThemeMode
import com.example.data.model.AppUpdateInfo
import com.example.data.model.EligibilityStatus
import com.example.data.model.FavoriteOfferItem
import com.example.data.model.LatencyCheckResult
import com.example.data.model.LifeDeal
import com.example.data.model.LocalRelayKey
import com.example.data.model.OfferDetail
import com.example.data.model.OfferFilterState
import com.example.data.model.OfferSummary
import com.example.data.model.OfficialPriceBenchmark
import com.example.data.model.PriceHistorySeries
import com.example.data.model.PurchasedOrderItem
import com.example.data.model.QuickTabId
import com.example.data.model.RelaySite
import com.example.data.model.SourceLatencyItem
import com.example.data.model.StudentPerk
import com.example.data.model.UserAccount
import java.io.File
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.flowOf

interface AuthRepository {
    val isDemo: Boolean get() = true
    val currentUser: StateFlow<UserAccount?>
    suspend fun login(email: String, password: String): Result<UserAccount>
    suspend fun requestRegisterCode(email: String, inviteCode: String): Result<String>
    suspend fun registerWithInviteCode(
        email: String,
        password: String,
        inviteCode: String,
        verificationCode: String,
    ): Result<UserAccount>
    suspend fun sendResetCode(email: String): Result<String>
    suspend fun confirmResetPassword(email: String, code: String, newPassword: String): Result<Unit>
    suspend fun changePassword(oldPassword: String, newPassword: String): Result<Unit>
    suspend fun deleteAccount(password: String): Result<Unit>
    suspend fun logout(): Result<Unit>
    fun debugSkipLogin()
}

interface PriceRepository {
    val isDemo: Boolean get() = true
    fun observePriceHistory(spuId: String): Flow<PriceHistorySeries?>
    fun observeOffers(query: String, filter: OfferFilterState): Flow<List<OfferSummary>>
    fun observeOfferDetail(spuId: String): Flow<OfferDetail?>
    suspend fun toggleFavorite(spuId: String): Result<Boolean>
    fun observeFavoritesWithPriceDelta(): Flow<List<FavoriteOfferItem>>
    suspend fun refreshFavoritesSnapshot(): Result<Unit>
    suspend fun refreshOfferDetail(spuId: String): Result<Unit> = Result.success(Unit)
    suspend fun refreshMarket(): Result<Unit> = refreshFavoritesSnapshot()
    fun observeRelaySites(onlyFeatured: Boolean): Flow<List<RelaySite>>
    fun observeOfficialPriceBenchmarks(): Flow<List<OfficialPriceBenchmark>>
    fun observeLifeDeals(): Flow<List<LifeDeal>> = flowOf(emptyList())
    fun observePurchasedOrders(): Flow<List<PurchasedOrderItem>>
    fun observeSourceLatencies(): Flow<List<SourceLatencyItem>>
    suspend fun pingAllSources(): Result<Unit>
}

interface StudentPerkRepository {
    val totalCatalogCount: Int
    suspend fun refreshStudentPerks(): Result<Unit> = Result.success(Unit)
    fun observeStudentPerks(
        statusFilter: EligibilityStatus?,
        categoryFilter: String,
    ): Flow<List<StudentPerk>>
}

const val MAX_OPTIONAL_QUICK_TABS = 2

interface AppConfigRepository {
    fun observeThemeMode(): StateFlow<AppThemeMode>
    suspend fun setThemeMode(mode: AppThemeMode)
    suspend fun replaceQuickTab(oldTab: QuickTabId, newTab: QuickTabId): Boolean
    fun observeFontMode(): StateFlow<AppFontMode>
    suspend fun setFontMode(mode: AppFontMode)
    fun observeEnabledQuickTabs(): StateFlow<List<QuickTabId>>
    suspend fun toggleQuickTab(tabId: QuickTabId): Boolean
    suspend fun resetQuickTabs()
    fun observeRemoteBaseUrl(): StateFlow<String>
    fun getRemoteBaseUrl(): String
    suspend fun saveRemoteBaseUrl(url: String): Result<String>
    suspend fun resetDefaultBaseUrl(): Result<String>
    suspend fun testBaseUrlLatency(url: String): Result<LatencyCheckResult>
    suspend fun checkAppUpdate(): Result<AppUpdateInfo>
    fun updateSettings(): UpdateSettings
    fun saveUpdateSettings(settings: UpdateSettings)
    suspend fun downloadUpdate(info: AppUpdateInfo, progress: (Float) -> Unit): File
    fun observeLocalRelayKeys(): Flow<List<LocalRelayKey>>
    suspend fun addLocalRelayKey(name: String, rawKey: String): Result<LocalRelayKey>
    suspend fun updateLocalRelayKey(id: String, name: String, newRawKey: String?): Result<Unit>
    suspend fun deleteLocalRelayKey(id: String): Result<Unit>
}
