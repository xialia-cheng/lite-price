package com.example.ui.theme

import androidx.compose.runtime.Immutable
import androidx.compose.ui.graphics.Color

// Brand Electric / Google Blue
val ElectricBlue = Color(0xFF1A73E8)
val ElectricBluePressed = Color(0xFF1557B0)
val ElectricBlueDark = Color(0xFF4285F4)
val ElectricBlueDarkPressed = Color(0xFF2B6DE0)

// Icon Badge Soft Lavender-Blue
val LavenderBadgeLight = Color(0xFFE8F0FE)
val LavenderBadgeDark = Color(0x2E4285F4)
val LavenderBadgeTintLight = Color(0xFF1A73E8)
val LavenderBadgeTintDark = Color(0xFF8AB4F8)

// Light Mode Warm Financial Paper Surfaces
val WarmPaperBgLight = Color(0xFFFDFCFB)
val WarmCardLight = Color(0xFFF6F3F2)
val WarmSegmentBgLight = Color(0xFFF1EDEC)
val ElevatedWhiteLight = Color(0xFFFFFFFF)
val DeepCharcoalTextLight = Color(0xFF1C1B1B)
val CoolSlateTextLight = Color(0xFF454558)

// Dark Mode Deep Graphite Surfaces (#0B0D11 canvas, #161A22 cards)
val DeepCharcoalBgDark = Color(0xFF0B0D11)
val DarkCardSurface = Color(0xFF161A22)
val DarkSegmentBg = Color(0xFF1F2430)
val ElevatedCardDark = Color(0xFF1B202B)
val WarmWhiteTextDark = Color(0xFFF3F6FC)
val CoolSlateTextDark = Color(0xFF9EA6B8)

// Semantic Capsule Colors
val SemanticGreenBgLight = Color(0xFFE6F6EC)
val SemanticGreenTextLight = Color(0xFF116D3A)
val SemanticGreenBgDark = Color(0xFF163524)
val SemanticGreenTextDark = Color(0xFF7BE3A5)

val SemanticAmberBgLight = Color(0xFFFFF3DC)
val SemanticAmberTextLight = Color(0xFF945600)
val SemanticAmberBgDark = Color(0xFF3A2A11)
val SemanticAmberTextDark = Color(0xFFFFCB6B)

val SemanticNeutralBgLight = Color(0xFFECEAE9)
val SemanticNeutralTextLight = Color(0xFF565560)
val SemanticNeutralBgDark = Color(0xFF2C2C33)
val SemanticNeutralTextDark = Color(0xFFAFAEB9)

val SemanticRedBgLight = Color(0xFFFDECEC)
val SemanticRedTextLight = Color(0xFFC4262B)
val SemanticRedBgDark = Color(0xFF3D1A1D)
val SemanticRedTextDark = Color(0xFFFF8C8E)

enum class Accent { BLUE, RED, YELLOW, GREEN }

@Immutable
data class AccentColors(val tint: Color, val container: Color, val onContainer: Color)

@Immutable
data class AppExtendedColors(
    val blue: AccentColors,
    val red: AccentColors,
    val yellow: AccentColors,
    val green: AccentColors,
    val isDark: Boolean,
    val cardSurface: Color,
    val segmentSurface: Color,
    val elevatedSurface: Color,
    val primaryText: Color,
    val secondaryText: Color,
    val brandPrimary: Color,
    val brandPressed: Color,
    val iconBadgeBg: Color,
    val iconBadgeTint: Color,
    val selectedSegmentBg: Color,
    val selectedSegmentText: Color,
    val greenBg: Color,
    val greenText: Color,
    val amberBg: Color,
    val amberText: Color,
    val neutralBg: Color,
    val neutralText: Color,
    val redBg: Color,
    val redText: Color,
    val glassTopSheen: Color,
    val glassBottomFill: Color,
    val glassHighlightEdge: Color,
    val ambientGlowBlue: Color,
    val ambientGlowWarm: Color,
) {
    operator fun get(accent: Accent): AccentColors = when (accent) {
        Accent.BLUE -> blue
        Accent.RED -> red
        Accent.YELLOW -> yellow
        Accent.GREEN -> green
    }
}

val LightExtendedColors = AppExtendedColors(
    isDark = false,
    blue = AccentColors(ElectricBlue, LavenderBadgeLight, ElectricBluePressed),
    red = AccentColors(Color(0xFFD93025), Color(0xFFFCE8E6), SemanticRedTextLight),
    yellow = AccentColors(Color(0xFFE37400), Color(0xFFFEF7E0), SemanticAmberTextLight),
    green = AccentColors(Color(0xFF1E8E3E), Color(0xFFE6F4EA), SemanticGreenTextLight),
    cardSurface = WarmCardLight,
    segmentSurface = WarmSegmentBgLight,
    elevatedSurface = ElevatedWhiteLight,
    primaryText = DeepCharcoalTextLight,
    secondaryText = CoolSlateTextLight,
    brandPrimary = ElectricBlue,
    brandPressed = ElectricBluePressed,
    iconBadgeBg = LavenderBadgeLight,
    iconBadgeTint = LavenderBadgeTintLight,
    selectedSegmentBg = DeepCharcoalTextLight,
    selectedSegmentText = ElevatedWhiteLight,
    greenBg = SemanticGreenBgLight,
    greenText = SemanticGreenTextLight,
    amberBg = SemanticAmberBgLight,
    amberText = SemanticAmberTextLight,
    neutralBg = SemanticNeutralBgLight,
    neutralText = SemanticNeutralTextLight,
    redBg = SemanticRedBgLight,
    redText = SemanticRedTextLight,
    glassTopSheen = Color(0xEBFFFFFF),
    glassBottomFill = Color(0xCCF6F3F2),
    glassHighlightEdge = Color(0xFFFFFFFF),
    ambientGlowBlue = Color(0x161A73E8),
    ambientGlowWarm = Color(0x1EE8D9CE),
)

val DarkExtendedColors = AppExtendedColors(
    isDark = true,
    blue = AccentColors(LavenderBadgeTintDark, LavenderBadgeDark, LavenderBadgeTintDark),
    red = AccentColors(Color(0xFFF28B82), SemanticRedBgDark, SemanticRedTextDark),
    yellow = AccentColors(Color(0xFFFDD663), SemanticAmberBgDark, SemanticAmberTextDark),
    green = AccentColors(Color(0xFF81C995), SemanticGreenBgDark, SemanticGreenTextDark),
    cardSurface = DarkCardSurface,
    segmentSurface = DarkSegmentBg,
    elevatedSurface = ElevatedCardDark,
    primaryText = WarmWhiteTextDark,
    secondaryText = CoolSlateTextDark,
    brandPrimary = ElectricBlueDark,
    brandPressed = ElectricBlueDarkPressed,
    iconBadgeBg = LavenderBadgeDark,
    iconBadgeTint = LavenderBadgeTintDark,
    selectedSegmentBg = Color(0x384285F4),
    selectedSegmentText = Color(0xFFEAF1FF),
    greenBg = Color(0x2E34A853),
    greenText = Color(0xFF81C995),
    amberBg = Color(0x2EFBBC04),
    amberText = Color(0xFFFDD663),
    neutralBg = Color(0x14FFFFFF),
    neutralText = Color(0xFFB4BCD0),
    redBg = Color(0x2EEA4335),
    redText = Color(0xFFF28B82),
    glassTopSheen = Color(0xB81D222E),
    glassBottomFill = Color(0xCC121620),
    glassHighlightEdge = Color(0x47FFFFFF),
    ambientGlowBlue = Color(0x2E4285F4),
    ambientGlowWarm = Color(0x2EFBBC04),
)
