package com.example.ui.theme

import androidx.compose.runtime.remember
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import com.example.data.model.AppFontMode

private val LightColorScheme = lightColorScheme(
    primary = ElectricBlue,
    onPrimary = Color.White,
    primaryContainer = LavenderBadgeLight,
    onPrimaryContainer = ElectricBlue,
    secondary = CoolSlateTextLight,
    onSecondary = Color.White,
    secondaryContainer = WarmSegmentBgLight,
    onSecondaryContainer = DeepCharcoalTextLight,
    background = WarmPaperBgLight,
    onBackground = DeepCharcoalTextLight,
    surface = WarmPaperBgLight,
    onSurface = DeepCharcoalTextLight,
    surfaceVariant = WarmCardLight,
    onSurfaceVariant = CoolSlateTextLight,
    surfaceContainerLowest = ElevatedWhiteLight,
    surfaceContainerLow = WarmCardLight,
    surfaceContainer = WarmSegmentBgLight,
    surfaceContainerHigh = WarmSegmentBgLight,
    outlineVariant = Color(0xFFD8DCE3),
    error = SemanticRedTextLight,
    onError = Color.White,
    errorContainer = SemanticRedBgLight,
    onErrorContainer = SemanticRedTextLight,
)

private val DarkColorScheme = darkColorScheme(
    primary = ElectricBlueDark,
    onPrimary = Color.White,
    primaryContainer = LavenderBadgeDark,
    onPrimaryContainer = LavenderBadgeTintDark,
    secondary = CoolSlateTextDark,
    onSecondary = DeepCharcoalBgDark,
    secondaryContainer = DarkSegmentBg,
    onSecondaryContainer = WarmWhiteTextDark,
    background = DeepCharcoalBgDark,
    onBackground = WarmWhiteTextDark,
    surface = DeepCharcoalBgDark,
    onSurface = WarmWhiteTextDark,
    surfaceVariant = DarkCardSurface,
    onSurfaceVariant = CoolSlateTextDark,
    surfaceContainerLowest = DarkCardSurface,
    surfaceContainerLow = ElevatedCardDark,
    surfaceContainer = DarkSegmentBg,
    surfaceContainerHigh = Color(0xFF343842),
    outlineVariant = Color(0xFF444B58),
    error = SemanticRedTextDark,
    onError = DeepCharcoalBgDark,
    errorContainer = SemanticRedBgDark,
    onErrorContainer = SemanticRedTextDark,
)

private val AppShapes = Shapes(
    extraSmall = RoundedCornerShape(6.dp),
    small = RoundedCornerShape(10.dp),
    medium = RoundedCornerShape(14.dp),
    large = RoundedCornerShape(14.dp),
    extraLarge = RoundedCornerShape(18.dp),
)

val LocalAppColors = staticCompositionLocalOf { LightExtendedColors }
val LocalAppFontMode = staticCompositionLocalOf { AppFontMode.SYSTEM_DEFAULT }

object AppThemeTokens {
    val colors: AppExtendedColors
        @Composable
        get() = LocalAppColors.current

    val fontMode: AppFontMode
        @Composable
        get() = LocalAppFontMode.current
}

@Composable
fun AppTheme(
    fontMode: AppFontMode = AppFontMode.SYSTEM_DEFAULT,
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit,
) {
    val colorScheme = if (darkTheme) DarkColorScheme else LightColorScheme
    val extendedColors = if (darkTheme) DarkExtendedColors else LightExtendedColors
    val typography = remember(fontMode) { buildAppTypography(fontMode) }

    CompositionLocalProvider(
        LocalAppColors provides extendedColors,
        LocalAppFontMode provides fontMode,
    ) {
        MaterialTheme(
            colorScheme = colorScheme,
            typography = typography,
            shapes = AppShapes,
            content = content,
        )
    }
}
