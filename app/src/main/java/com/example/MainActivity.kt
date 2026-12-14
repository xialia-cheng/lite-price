package com.example

import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.runtime.getValue
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.di.AppContainer
import com.example.ui.navigation.PriceBoardApp
import com.example.ui.theme.AppTheme

class MainActivity : ComponentActivity() {

    private val appContainer: AppContainer by lazy { AppContainer() }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(Color.TRANSPARENT),
        )
        setContent {
            val fontMode by appContainer.appConfigRepository
                .observeFontMode()
                .collectAsStateWithLifecycle()

            AppTheme(fontMode = fontMode, darkTheme = true) {
                PriceBoardApp(appContainer = appContainer)
            }
        }
    }
}
