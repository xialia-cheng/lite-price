package com.example

import android.content.Context
import androidx.core.content.FileProvider
import androidx.test.core.app.ApplicationProvider
import com.example.data.repository.AppConfigRepository
import com.example.data.repository.UpdateSettings
import com.example.data.repository.parseRelease
import com.example.di.AppContainer
import com.example.viewmodel.ProfileViewModel
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class UpdateIntegrationTest {
    private val context = ApplicationProvider.getApplicationContext<Context>()

    @Test fun providerOnlyExposesUpdateDirectory() {
        val authority = BuildConfig.APPLICATION_ID + ".fileprovider"
        val apk = File(context.cacheDir, "updates/lite-price.apk")
        assertEquals(authority, FileProvider.getUriForFile(context, authority, apk).authority)
        assertTrue(runCatching {
            FileProvider.getUriForFile(context, authority, File(context.cacheDir, "private.txt"))
        }.isFailure)
    }

    @Test fun skipPersistsAcrossLaunchesAndManualCheckStillWorks() {
        val container = AppContainer(context)
        val config = container.appConfigRepository
        assertEquals(UpdateSettings(), config.updateSettings())
        val info = parseRelease(
            """{"versionName":"999999999999.0.0","apkAssetName":"app.apk"}""",
            "https://example.org/",
        )
        var calls = 0
        fun createVm(): ProfileViewModel {
            val repository = object : AppConfigRepository by AppContainer(context).appConfigRepository {
                override suspend fun checkAppUpdate() = Result.success(info).also { calls++ }
            }
            return ProfileViewModel(container.authRepository, container.priceRepository, repository)
        }
        config.saveUpdateSettings(UpdateSettings(mirror = info.mirror))
        val first = createVm()
        first.checkOnStartup()
        first.checkOnStartup()
        assertEquals(1, calls)
        assertEquals(info, first.uiState.value.updateInfo)
        first.dismissUpdate(skip = true)
        val next = createVm()
        assertEquals(info.mirror, next.uiState.value.settings.mirror)
        next.checkOnStartup()
        assertNull(next.uiState.value.updateInfo)
        next.checkAppUpdate()
        assertEquals(info, next.uiState.value.updateInfo)
        next.saveSettings(next.uiState.value.settings.copy(automatic = false))
        createVm().checkOnStartup()
        assertEquals(3, calls)
    }
}
