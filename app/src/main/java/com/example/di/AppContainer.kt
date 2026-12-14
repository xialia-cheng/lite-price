package com.example.di

import android.content.Context
import com.example.data.repository.AppConfigRepository
import com.example.data.repository.AuthRepository
import com.example.data.repository.FakeAppConfigRepository
import com.example.data.repository.FakeAuthRepository
import com.example.data.repository.FakePriceRepository
import com.example.data.repository.FakeStudentPerkRepository
import com.example.data.repository.PriceRepository
import com.example.data.repository.StudentPerkRepository
import com.example.data.security.InMemoryEncryptedLocalRelayKeyStore
import com.example.data.security.LocalRelayKeyStore

/**
 * Manual dependency injection container.
 * Keeps single shared reactive repository instances across all screens without Hilt/Dagger/Koin.
 */
class AppContainer(context: Context) {
    val localRelayKeyStore: LocalRelayKeyStore = InMemoryEncryptedLocalRelayKeyStore()
    val authRepository: AuthRepository = FakeAuthRepository()
    val priceRepository: PriceRepository = FakePriceRepository()
    val studentPerkRepository: StudentPerkRepository = FakeStudentPerkRepository()
    val appConfigRepository: AppConfigRepository = FakeAppConfigRepository(localRelayKeyStore, context)
}
