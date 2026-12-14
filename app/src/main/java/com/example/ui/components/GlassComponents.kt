@file:OptIn(ExperimentalMaterial3Api::class)

package com.example.ui.components

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.spring
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.CutCornerShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.ErrorOutline
import androidx.compose.material.icons.rounded.Inbox
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.Snackbar
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.data.model.AppFontMode
import com.example.ui.theme.AppThemeTokens

enum class CapsuleTone {
    GREEN,
    AMBER,
    NEUTRAL,
    RED,
    BRAND,
}

@Composable
fun glassSurfaceBrush(): Brush {
    val tokens = AppThemeTokens.colors
    return Brush.verticalGradient(listOf(tokens.glassTopSheen, tokens.glassBottomFill))
}

@Composable
fun FinancialCard(
    modifier: Modifier = Modifier,
    elevated: Boolean = false,
    liquidGlass: Boolean = false,
    shape: Shape = RoundedCornerShape(14.dp),
    contentPadding: PaddingValues = PaddingValues(12.dp),
    onClick: (() -> Unit)? = null,
    content: @Composable ColumnScope.() -> Unit,
) {
    val tokens = AppThemeTokens.colors
    val cardBgModifier = if (liquidGlass) {
        Modifier
            .clip(shape)
            .background(glassSurfaceBrush())
            .glassBorder(cornerRadius = 14.dp)
    } else {
        val surfaceColor = if (elevated) tokens.elevatedSurface else tokens.cardSurface
        Modifier
            .clip(shape)
            .background(surfaceColor.copy(alpha = 0.80f))
            .glassBorder(cornerRadius = 14.dp)
    }

    val clickableModifier = if (onClick != null) {
        val interactionSource = remember { MutableInteractionSource() }
        Modifier.clickable(
            interactionSource = interactionSource,
            indication = null,
            onClick = onClick,
        )
    } else {
        Modifier
    }

    Column(
        modifier = modifier
            .then(cardBgModifier)
            .then(clickableModifier)
            .padding(contentPadding),
        content = content,
    )
}

@Composable
fun IconBadgeCircle(
    icon: ImageVector,
    contentDescription: String?,
    modifier: Modifier = Modifier,
    size: Dp = 36.dp,
    iconSize: Dp = 18.dp,
    containerColor: Color = AppThemeTokens.colors.iconBadgeBg,
    tintColor: Color = AppThemeTokens.colors.iconBadgeTint,
    shape: Shape = CircleShape,
) {
    Box(
        modifier = modifier
            .size(size)
            .clip(shape)
            .background(containerColor)
            .border(1.dp, AppThemeTokens.colors.glassHighlightEdge.copy(alpha = 0.25f), shape),
        contentAlignment = Alignment.Center,
    ) {
        Icon(
            imageVector = icon,
            contentDescription = contentDescription,
            tint = tintColor,
            modifier = Modifier.size(iconSize),
        )
    }
}

@Composable
fun StatusCapsule(
    text: String,
    tone: CapsuleTone,
    modifier: Modifier = Modifier,
    leadingIcon: ImageVector? = null,
) {
    val tokens = AppThemeTokens.colors
    val shape = when (tone) {
        CapsuleTone.GREEN -> CircleShape
        CapsuleTone.AMBER, CapsuleTone.RED -> CutCornerShape(6.dp)
        CapsuleTone.BRAND, CapsuleTone.NEUTRAL -> RoundedCornerShape(6.dp)
    }
    val (bg, fg) = when (tone) {
        CapsuleTone.GREEN -> tokens.greenBg to tokens.greenText
        CapsuleTone.AMBER -> tokens.amberBg to tokens.amberText
        CapsuleTone.NEUTRAL -> tokens.neutralBg to tokens.neutralText
        CapsuleTone.RED -> tokens.redBg to tokens.redText
        CapsuleTone.BRAND -> tokens.iconBadgeBg to tokens.iconBadgeTint
    }

    Row(
        modifier = modifier
            .clip(shape)
            .background(bg)
            .border(1.dp, tokens.glassHighlightEdge.copy(alpha = 0.25f), shape)
            .padding(horizontal = 7.dp, vertical = 3.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        if (leadingIcon != null) {
            Icon(
                imageVector = leadingIcon,
                contentDescription = null,
                tint = fg,
                modifier = Modifier.size(13.dp),
            )
        }
        Text(
            text = text,
            style = MaterialTheme.typography.labelSmall,
            color = fg,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

/**
 * Tabular numeral text honoring AppFontMode (SYSTEM_DEFAULT vs FINANCE_REFINED).
 */
@Composable
fun PriceNumberText(
    text: String,
    modifier: Modifier = Modifier,
    fontSize: TextUnit = 20.sp,
    color: Color = AppThemeTokens.colors.primaryText,
    boldWeight: FontWeight = FontWeight.Bold,
    style: TextStyle? = null,
) {
    val fontMode = AppThemeTokens.fontMode
    val isRefined = fontMode == AppFontMode.FINANCE_REFINED
    val computedWeight = if (isRefined && boldWeight == FontWeight.Bold) FontWeight.ExtraBold else boldWeight
    val computedTracking = if (isRefined) (-0.04).sp else 0.sp

    val baseStyle = style ?: TextStyle(
        fontFamily = FontFamily.Default,
        fontSize = fontSize,
        fontWeight = computedWeight,
    )

    Text(
        text = text,
        modifier = modifier,
        color = color,
        maxLines = 1,
        softWrap = false,
        overflow = TextOverflow.Ellipsis,
        style = baseStyle.copy(
            fontFamily = FontFamily.Default,
            fontWeight = computedWeight,
            letterSpacing = computedTracking,
            fontFeatureSettings = "tnum",
        ),
    )
}

@Composable
fun CapsuleSegmentedControl(
    options: List<String>,
    selectedIndex: Int,
    onSelected: (Int) -> Unit,
    modifier: Modifier = Modifier,
    testTagPrefix: String = "segment",
) {
    val tokens = AppThemeTokens.colors
    Row(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(10.dp))
            .background(tokens.segmentSurface)
            .padding(4.dp),
        horizontalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        options.forEachIndexed { index, label ->
            val selected = index == selectedIndex
            val bgColor by animateColorAsState(
                targetValue = if (selected) tokens.selectedSegmentBg else Color.Transparent,
                animationSpec = spring(stiffness = Spring.StiffnessMediumLow),
                label = "segmentBg",
            )
            val textColor by animateColorAsState(
                targetValue = if (selected) tokens.selectedSegmentText else tokens.secondaryText,
                animationSpec = spring(stiffness = Spring.StiffnessMediumLow),
                label = "segmentText",
            )
            Box(
                modifier = Modifier
                    .weight(1f)
                    .height(40.dp)
                    .clip(RoundedCornerShape(8.dp))
                    .background(bgColor)
                    .testTag("${testTagPrefix}_$index")
                    .clickable { onSelected(index) },
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    text = label,
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium,
                    color = textColor,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
    }
}

/**
 * Primary electric-blue full-pill action button with pressed state & submitting lock.
 */
@Composable
fun ElectricBluePillButton(
    text: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    isSubmitting: Boolean = false,
    leadingIcon: ImageVector? = null,
    testTag: String? = null,
) {
    val tokens = AppThemeTokens.colors
    val interactionSource = remember { MutableInteractionSource() }
    val isPressed by interactionSource.collectIsPressedAsState()
    val containerColor = when {
        !enabled -> tokens.neutralBg
        isPressed -> tokens.brandPressed
        else -> tokens.brandPrimary
    }
    val contentColor = if (enabled) Color.White else tokens.neutralText

    Button(
        onClick = { if (!isSubmitting) onClick() },
        enabled = enabled && !isSubmitting,
        interactionSource = interactionSource,
        shape = CircleShape,
        colors = ButtonDefaults.buttonColors(
            containerColor = containerColor,
            contentColor = contentColor,
            disabledContainerColor = tokens.neutralBg,
            disabledContentColor = tokens.neutralText,
        ),
        contentPadding = PaddingValues(horizontal = 20.dp, vertical = 14.dp),
        modifier = modifier
            .height(52.dp)
            .then(if (testTag != null) Modifier.testTag(testTag) else Modifier),
    ) {
        if (isSubmitting) {
            CircularProgressIndicator(
                modifier = Modifier.size(18.dp),
                strokeWidth = 2.dp,
                color = contentColor,
            )
            Spacer(modifier = Modifier.width(8.dp))
        } else if (leadingIcon != null) {
            Icon(
                imageVector = leadingIcon,
                contentDescription = null,
                modifier = Modifier.size(18.dp),
            )
            Spacer(modifier = Modifier.width(8.dp))
        }
        Text(
            text = text,
            style = MaterialTheme.typography.labelLarge,
            fontWeight = FontWeight.SemiBold,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

data class BottomNavTab(
    val route: String,
    val label: String,
    val icon: ImageVector,
    val testTag: String,
    val isFixed: Boolean = false,
)

/**
 * Liquid Glass Floating Bottom NavigationBar.
 * Respects WindowInsets.navigationBars cleanly while delivering frosted specular glass aesthetics.
 */
@Composable
fun LiquidGlassBottomBar(
    tabs: List<BottomNavTab>,
    currentRoute: String?,
    onSelectTab: (BottomNavTab) -> Unit,
    modifier: Modifier = Modifier,
) {
    FloatingGlassDock(
        allCandidateTabs = tabs,
        enabledRoutes = tabs.map { it.route }.toSet(),
        currentRoute = currentRoute,
        onSelectTab = onSelectTab,
        modifier = modifier,
    )
}

@Composable
fun ThemedGlassSnackbarHost(hostState: SnackbarHostState, modifier: Modifier = Modifier) {
    val tokens = AppThemeTokens.colors
    SnackbarHost(hostState, modifier) { data ->
        Snackbar(
            snackbarData = data,
            modifier = Modifier.glassBorder(10.dp),
            shape = RoundedCornerShape(10.dp),
            containerColor = tokens.elevatedSurface.copy(alpha = 0.96f),
            contentColor = tokens.primaryText,
            actionColor = tokens.iconBadgeTint,
            dismissActionContentColor = tokens.secondaryText,
        )
    }
}

@Composable
fun ErrorRetryCard(
    message: String,
    onRetry: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val tokens = AppThemeTokens.colors
    FinancialCard(
        modifier = modifier.fillMaxWidth(),
        elevated = true,
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(vertical = 12.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            IconBadgeCircle(
                icon = Icons.Rounded.ErrorOutline,
                contentDescription = null,
                containerColor = tokens.redBg,
                tintColor = tokens.redText,
            )
            Text(
                text = message,
                style = MaterialTheme.typography.bodyMedium,
                color = tokens.primaryText,
            )
            Surface(
                shape = RoundedCornerShape(10.dp),
                color = tokens.iconBadgeBg,
                modifier = Modifier
                    .clip(RoundedCornerShape(10.dp))
                    .testTag("retry_button")
                    .clickable(onClick = onRetry),
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 16.dp, vertical = 10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Icon(
                        imageVector = Icons.Rounded.Refresh,
                        contentDescription = null,
                        tint = tokens.iconBadgeTint,
                        modifier = Modifier.size(16.dp),
                    )
                    Text(
                        text = "点击重试",
                        style = MaterialTheme.typography.labelLarge,
                        color = tokens.iconBadgeTint,
                    )
                }
            }
        }
    }
}

@Composable
fun EmptyStateCard(
    title: String,
    subtitle: String,
    modifier: Modifier = Modifier,
    actionLabel: String? = null,
    onAction: (() -> Unit)? = null,
) {
    val tokens = AppThemeTokens.colors
    FinancialCard(
        modifier = modifier.fillMaxWidth(),
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(vertical = 20.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            IconBadgeCircle(
                icon = Icons.Rounded.Inbox,
                contentDescription = null,
                containerColor = tokens.neutralBg,
                tintColor = tokens.secondaryText,
            )
            Text(
                text = title,
                style = MaterialTheme.typography.titleMedium,
                color = tokens.primaryText,
            )
            Text(
                text = subtitle,
                style = MaterialTheme.typography.bodySmall,
                color = tokens.secondaryText,
            )
            if (actionLabel != null && onAction != null) {
                Spacer(modifier = Modifier.height(4.dp))
                Surface(
                    shape = RoundedCornerShape(10.dp),
                    color = tokens.iconBadgeBg,
                    modifier = Modifier
                        .clip(RoundedCornerShape(10.dp))
                        .clickable(onClick = onAction),
                ) {
                    Text(
                        text = actionLabel,
                        style = MaterialTheme.typography.labelLarge,
                        color = tokens.iconBadgeTint,
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
                    )
                }
            }
        }
    }
}
