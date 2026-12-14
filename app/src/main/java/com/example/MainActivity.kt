package com.example

import android.graphics.Color
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.example.data.model.AppThemeMode
import com.example.di.AppContainer
import com.example.ui.navigation.PriceBoardApp
import com.example.ui.theme.AppTheme

class MainActivity : ComponentActivity() {

    private class ContainerOwner(val container: AppContainer) : ViewModel()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val currentDisplay = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            display
        } else {
            @Suppress("DEPRECATION")
            windowManager.defaultDisplay
        }
        currentDisplay?.let { screen ->
            val current = screen.mode
            screen.supportedModes
                .filter {
                    it.physicalWidth == current.physicalWidth &&
                        it.physicalHeight == current.physicalHeight
                }
                .maxByOrNull { it.refreshRate }
                ?.let { best ->
                    window.attributes = window.attributes.apply {
                        preferredDisplayModeId = best.modeId
                    }
                }
        }

        setContent {
            // Retain the same repositories as the screen ViewModels across configuration changes.
            val owner = viewModel { ContainerOwner(AppContainer(applicationContext)) }
            val appContainer = owner.container
            val themeMode by appContainer.appConfigRepository.observeThemeMode().collectAsStateWithLifecycle()
            val useDarkTheme = when (themeMode) {
                AppThemeMode.SYSTEM -> isSystemInDarkTheme()
                AppThemeMode.LIGHT -> false
                AppThemeMode.DARK -> true
            }
            DisposableEffect(useDarkTheme) {
                val style = if (useDarkTheme) {
                    SystemBarStyle.dark(Color.TRANSPARENT)
                } else {
                    SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT)
                }
                enableEdgeToEdge(statusBarStyle = style, navigationBarStyle = style)
                onDispose {}
            }
            val fontMode by appContainer.appConfigRepository
                .observeFontMode()
                .collectAsStateWithLifecycle()

            AppTheme(fontMode = fontMode, darkTheme = useDarkTheme) {
                PriceBoardApp(appContainer = appContainer)
            }
        }
    }
}
