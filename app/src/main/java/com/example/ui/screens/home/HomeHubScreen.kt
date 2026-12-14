package com.example.ui.screens.home

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.LocalIndication
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CardMembership
import androidx.compose.material.icons.rounded.Cloud
import androidx.compose.material.icons.rounded.Hub
import androidx.compose.material.icons.rounded.LocalOffer
import androidx.compose.material.icons.rounded.Public
import androidx.compose.material.icons.rounded.ReceiptLong
import androidx.compose.material.icons.rounded.School
import androidx.compose.material.icons.rounded.Speed
import androidx.compose.material.icons.rounded.Star
import androidx.compose.material.icons.rounded.Subscriptions
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.compositeOver
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import com.example.data.model.QuickTabId
import com.example.data.repository.MAX_OPTIONAL_QUICK_TABS
import com.example.ui.components.GoogleBlue
import com.example.ui.components.GoogleGreen
import com.example.ui.components.GoogleRed
import com.example.ui.components.GoogleYellow
import com.example.ui.components.IconBadgeCircle
import com.example.ui.components.glassBorder
import com.example.ui.components.glassSurfaceBrush
import com.example.ui.theme.Accent
import com.example.ui.theme.AppThemeTokens

private val HomeTileShape = RoundedCornerShape(26.dp)

internal fun homeTileGradientStops(
    baseSurface: Color,
    isDark: Boolean,
): List<Color> = listOf(
    GoogleBlue to if (isDark) 0.07f else 0.04f,
    GoogleGreen to if (isDark) 0.07f else 0.04f,
    GoogleYellow to if (isDark) 0.07f else 0.025f,
    GoogleRed to if (isDark) 0.07f else 0.04f,
).map { (accent, alpha) ->
    accent.copy(alpha = alpha).compositeOver(baseSurface)
}

private data class HomeFeatureEntry(
    val tabId: QuickTabId,
    val subtitle: String,
    val icon: ImageVector,
    val accent: Accent,
)

enum class HomeCategoryTarget(val label: String, val accent: Accent) {
    AI_SUBSCRIPTION("AI 订阅", Accent.BLUE),
    RELAY_COMPUTE("中转算力", Accent.RED),
    CLOUD_DRIVE("网盘会员", Accent.GREEN),
    MEDIA_OFFICE("影音办公", Accent.YELLOW),
    EDU_PERKS("教育权益", Accent.BLUE),
    OFFICIAL_MSRP("官方原价", Accent.GREEN),
}

private val features = listOf(
    HomeFeatureEntry(QuickTabId.WATCHLIST, "收藏价差实时看", Icons.Rounded.Star, Accent.YELLOW),
    HomeFeatureEntry(QuickTabId.LOW_PRICE, "近30天史低精选", Icons.Rounded.LocalOffer, Accent.GREEN),
    HomeFeatureEntry(QuickTabId.MEMBERSHIP, "订阅会员全量览", Icons.Rounded.CardMembership, Accent.BLUE),
    HomeFeatureEntry(QuickTabId.RELAY, "倍率榜与换算器", Icons.Rounded.Hub, Accent.RED),
    HomeFeatureEntry(QuickTabId.OFFICIAL_PRICE, "官价原价与换算", Icons.Rounded.Public, Accent.BLUE),
    HomeFeatureEntry(QuickTabId.STUDENT, "高校教育权益库", Icons.Rounded.School, Accent.GREEN),
    HomeFeatureEntry(QuickTabId.ORDERS, "实付订单与质保", Icons.Rounded.ReceiptLong, Accent.YELLOW),
    HomeFeatureEntry(QuickTabId.LATENCY, "数据源在线测速", Icons.Rounded.Speed, Accent.RED),
)

private val HomeCategoryTarget.icon: ImageVector
    get() = when (this) {
        HomeCategoryTarget.AI_SUBSCRIPTION -> Icons.Rounded.CardMembership
        HomeCategoryTarget.RELAY_COMPUTE -> Icons.Rounded.Hub
        HomeCategoryTarget.CLOUD_DRIVE -> Icons.Rounded.Cloud
        HomeCategoryTarget.MEDIA_OFFICE -> Icons.Rounded.Subscriptions
        HomeCategoryTarget.EDU_PERKS -> Icons.Rounded.School
        HomeCategoryTarget.OFFICIAL_MSRP -> Icons.Rounded.Public
    }

@Composable
fun HomeHubScreen(
    enabledQuickTabs: List<QuickTabId>,
    onToggleTab: (QuickTabId) -> Unit,
    onReplaceTab: (QuickTabId, QuickTabId) -> Unit,
    onFeatureClick: (QuickTabId) -> Unit,
    onCategoryClick: (HomeCategoryTarget) -> Unit,
) {
    var editing by remember { mutableStateOf<HomeFeatureEntry?>(null) }
    val haptics = LocalHapticFeedback.current
    val tokens = AppThemeTokens.colors
    editing?.let { entry ->
        val tab = entry.tabId
        val palette = tokens[entry.accent]
        val actionColors = ButtonDefaults.textButtonColors(
            containerColor = palette.container,
            contentColor = palette.onContainer,
        )
        Dialog(onDismissRequest = { editing = null }) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(16.dp))
                    .background(glassSurfaceBrush())
                    .glassBorder(16.dp)
                    .padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Text(tab.label, style = MaterialTheme.typography.titleMedium, color = AppThemeTokens.colors.primaryText)
                if (tab in enabledQuickTabs || enabledQuickTabs.size < MAX_OPTIONAL_QUICK_TABS) {
                    TextButton(
                        colors = actionColors,
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(10.dp),
                        onClick = {
                            onToggleTab(tab)
                            editing = null
                        },
                    ) {
                        Text(if (tab in enabledQuickTabs) "从底部导航栏移除" else "固定到底部导航栏")
                    }
                } else {
                    enabledQuickTabs.forEach { old ->
                        TextButton(
                            colors = actionColors,
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(10.dp),
                            onClick = {
                                onReplaceTab(old, tab)
                                editing = null
                            },
                        ) { Text("替换 ${old.label}") }
                    }
                }
                TextButton(
                    colors = actionColors,
                    onClick = { editing = null },
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(10.dp),
                ) { Text("取消") }
            }
        }
    }
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
        LazyVerticalGrid(
            columns = GridCells.Fixed(2),
            modifier = Modifier.widthIn(max = 680.dp).fillMaxSize()
                .statusBarsPadding().navigationBarsPadding(),
            contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 112.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            item(span = { GridItemSpan(maxLineSpan) }) {
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text("简比价", style = MaterialTheme.typography.headlineMedium, color = tokens.primaryText)
                    Text("全站功能导航与分类直达", style = MaterialTheme.typography.bodySmall, color = tokens.secondaryText)
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        Text("全部功能", Modifier.weight(1f), style = MaterialTheme.typography.titleSmall, color = tokens.primaryText)
                        Text("长按可固定至底栏", style = MaterialTheme.typography.labelSmall, color = tokens.secondaryText)
                    }
                }
            }
            items(features, key = { it.tabId.name }) { entry ->
                HomeTile(
                    entry.tabId.label, entry.icon, entry.accent, "home_feature_${entry.tabId.name}",
                    subtitle = entry.subtitle,
                    pinned = entry.tabId in enabledQuickTabs,
                    onLongClick = {
                        haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                        editing = entry
                    },
                    onClick = { onFeatureClick(entry.tabId) },
                )
            }
            item(span = { GridItemSpan(maxLineSpan) }) {
                Text("品类直达", style = MaterialTheme.typography.titleSmall, color = tokens.primaryText)
            }
            items(HomeCategoryTarget.entries, key = { "category_${it.name}" }) { target ->
                HomeTile(
                    target.label, target.icon, target.accent, "home_category_${target.name}",
                    onClick = { onCategoryClick(target) },
                )
            }
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun HomeTile(
    title: String,
    icon: ImageVector,
    accent: Accent,
    tag: String,
    subtitle: String? = null,
    pinned: Boolean = false,
    onLongClick: (() -> Unit)? = null,
    onClick: () -> Unit,
) {
    val interaction = remember { MutableInteractionSource() }
    val pressed by interaction.collectIsPressedAsState()
    val scale = animateFloatAsState(if (pressed) 0.968f else 1f, spring(0.65f, 500f), label = "tileScale")
    val scheme = MaterialTheme.colorScheme
    val tokens = AppThemeTokens.colors
    val palette = tokens[accent]
    val gradientColors = remember(scheme.surfaceContainerLowest, tokens.isDark) {
        homeTileGradientStops(scheme.surfaceContainerLowest, tokens.isDark)
    }
    val tileBrush = remember(gradientColors) {
        Brush.linearGradient(
            colors = gradientColors,
            start = Offset.Zero,
            end = Offset.Infinite,
        )
    }
    val borderColor = if (tokens.isDark) {
        Color.White.copy(alpha = 0.14f)
    } else {
        scheme.outlineVariant.copy(alpha = 0.45f)
    }
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .height(118.dp)
            .graphicsLayer {
                scaleX = scale.value
                scaleY = scale.value
            }
            .shadow(
                elevation = if (tokens.isDark) 3.dp else 2.5.dp,
                shape = HomeTileShape,
                clip = false,
            )
            .clip(HomeTileShape)
            .background(tileBrush)
            .border(1.dp, borderColor, HomeTileShape)
            .testTag(tag)
            .semantics {
                if (onLongClick != null) stateDescription = if (pinned) "已固定至底栏" else "未固定"
            }
            .combinedClickable(
                interactionSource = interaction,
                indication = LocalIndication.current,
                onLongClickLabel = if (onLongClick != null) "设置底部导航栏" else null,
                onLongClick = onLongClick,
                onClick = onClick,
            )
            .padding(horizontal = 14.dp, vertical = 10.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(4.dp, Alignment.CenterVertically),
    ) {
        Box {
            IconBadgeCircle(icon = icon, contentDescription = null, containerColor = palette.container,
                tintColor = palette.onContainer, size = 36.dp)
            if (pinned) {
                Box(Modifier.align(Alignment.TopEnd).size(8.dp).background(palette.tint, CircleShape))
            }
        }
        Text(title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold,
            color = scheme.onSurface, maxLines = 1, overflow = TextOverflow.Ellipsis)
        if (subtitle != null) {
            Text(subtitle, style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant,
                maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
    }
}
