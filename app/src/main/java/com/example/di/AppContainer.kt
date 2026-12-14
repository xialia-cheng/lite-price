package com.example.di

import android.content.Context
import com.example.data.repository.AppConfigRepository
import com.example.data.repository.AuthRepository
import com.example.data.repository.DeviceConfigRepository
import com.example.data.repository.MarketRepository
import com.example.data.repository.PriceRepository
import com.example.data.repository.RevocableSessionStore
import com.example.data.repository.SessionRepository
import com.example.data.repository.StudentPerkRepository
import com.example.data.security.AndroidLocalRelayKeyStore
import com.example.data.security.EncryptedTextStore
import com.example.data.security.LocalRelayKeyStore

/**
 * Manual dependency injection container.
 * Keeps single shared reactive repository instances across all screens without Hilt/Dagger/Koin.
 */
class AppContainer(context: Context) {
    private val appContext = context.applicationContext
    private val encryptedSession = EncryptedTextStore(appContext, "session")
    private val restoreFlag = appContext.getSharedPreferences("session_state", Context.MODE_PRIVATE)
    private val store = RevocableSessionStore(
        encryptedSession::read,
        encryptedSession::write,
        { restoreFlag.getBoolean("restore", false) },
        { allowed -> restoreFlag.edit().putBoolean("restore", allowed).commit() },
    )
    private val session = SessionRepository(
        DeviceConfigRepository.savedOrigin(appContext), store::read, store::write,
    )
    internal val serverScope = session.scope
    internal suspend fun restoreSession() = session.restore()

    val localRelayKeyStore: LocalRelayKeyStore = AndroidLocalRelayKeyStore(appContext)
    val authRepository: AuthRepository = session
    private val market = MarketRepository(session.scope)
    val priceRepository: PriceRepository = market
    val studentPerkRepository: StudentPerkRepository = market
    val appConfigRepository: AppConfigRepository =
        DeviceConfigRepository(localRelayKeyStore, appContext, session::switchServer)
}
