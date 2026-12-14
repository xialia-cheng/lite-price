package com.example.ui.theme

import androidx.compose.material3.Typography
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import com.example.data.model.AppFontMode

fun buildAppTypography(fontMode: AppFontMode): Typography {
    val refined = fontMode == AppFontMode.FINANCE_REFINED
    val numeralTracking = if (refined) (-0.04).sp else 0.sp
    val displayWeight = if (refined) FontWeight.ExtraBold else FontWeight.Bold
    val titleWeight = if (refined) FontWeight.Bold else FontWeight.SemiBold

    return Typography(
        displayLarge = TextStyle(
            fontFamily = FontFamily.Default,
            fontWeight = displayWeight,
            fontSize = 60.sp,
            lineHeight = 66.sp,
            letterSpacing = if (refined) (-0.04).sp else (-0.01).sp,
            fontFeatureSettings = "tnum",
        ),
        displayMedium = TextStyle(
            fontFamily = FontFamily.Default,
            fontWeight = displayWeight,
            fontSize = 36.sp,
            lineHeight = 42.sp,
            letterSpacing = numeralTracking,
            fontFeatureSettings = "tnum",
        ),
        headlineMedium = TextStyle(
            fontFamily = FontFamily.Default,
            fontWeight = titleWeight,
            fontSize = 24.sp,
            lineHeight = 30.sp,
            letterSpacing = numeralTracking,
        ),
        headlineSmall = TextStyle(
            fontFamily = FontFamily.Default,
            fontWeight = titleWeight,
            fontSize = 20.sp,
            lineHeight = 26.sp,
            letterSpacing = numeralTracking,
        ),
        titleLarge = TextStyle(
            fontFamily = FontFamily.Default,
            fontWeight = titleWeight,
            fontSize = 18.sp,
            lineHeight = 24.sp,
            letterSpacing = numeralTracking,
        ),
        titleMedium = TextStyle(
            fontFamily = FontFamily.Default,
            fontWeight = titleWeight,
            fontSize = 16.sp,
            lineHeight = 22.sp,
            letterSpacing = numeralTracking,
        ),
        titleSmall = TextStyle(
            fontFamily = FontFamily.Default,
            fontWeight = FontWeight.SemiBold,
            fontSize = 14.sp,
            lineHeight = 20.sp,
            letterSpacing = numeralTracking,
        ),
        bodyLarge = TextStyle(
            fontFamily = FontFamily.Default,
            fontWeight = FontWeight.Normal,
            fontSize = 15.sp,
            lineHeight = 22.sp,
        ),
        bodyMedium = TextStyle(
            fontFamily = FontFamily.Default,
            fontWeight = FontWeight.Normal,
            fontSize = 13.5.sp,
            lineHeight = 20.sp,
        ),
        bodySmall = TextStyle(
            fontFamily = FontFamily.Default,
            fontWeight = FontWeight.Normal,
            fontSize = 12.sp,
            lineHeight = 17.sp,
        ),
        labelLarge = TextStyle(
            fontFamily = FontFamily.Default,
            fontWeight = titleWeight,
            fontSize = 14.sp,
            lineHeight = 18.sp,
            letterSpacing = numeralTracking,
        ),
        labelMedium = TextStyle(
            fontFamily = FontFamily.Default,
            fontWeight = FontWeight.Medium,
            fontSize = 12.sp,
            lineHeight = 16.sp,
            letterSpacing = numeralTracking,
        ),
        labelSmall = TextStyle(
            fontFamily = FontFamily.Default,
            fontWeight = FontWeight.Medium,
            fontSize = 11.sp,
            lineHeight = 14.sp,
            letterSpacing = numeralTracking,
        ),
    )
}
