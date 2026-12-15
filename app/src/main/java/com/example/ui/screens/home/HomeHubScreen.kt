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
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.fillMaxHeight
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
import androidx.compose.material.icons.rounded.Redeem
import androidx.compose.material.icons.rounded.School
import androidx.compose.material.icons.rounded.Speed
import androidx.compose.material.icons.rounded.Star
import androidx.compose.material.icons.rounded.Subscriptions
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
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
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import com.example.data.model.QuickTabId
import com.example.data.repository.MAX_OPTIONAL_QUICK_TABS
import com.example.ui.components.BrandBadge
import com.example.ui.components.IconBadgeCircle
import com.example.ui.components.PriceSparkline
import com.example.ui.components.glassBorder
import com.example.ui.components.glassSurfaceBrush
import com.example.ui.theme.Accent
import com.example.ui.theme.AppThemeTokens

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
    HomeFeatureEntry(QuickTabId.MEMBERSHIP, "订阅全量览", Icons.Rounded.CardMembership, Accent.BLUE),
    HomeFeatureEntry(QuickTabId.LOW_PRICE, "30天史低与价格图谱", Icons.Rounded.LocalOffer, Accent.GREEN),
    HomeFeatureEntry(QuickTabId.WATCHLIST, "收藏价差实时看", Icons.Rounded.Star, Accent.YELLOW),
    HomeFeatureEntry(QuickTabId.RELAY, "倍率榜与换算器", Icons.Rounded.Hub, Accent.RED),
    HomeFeatureEntry(QuickTabId.OFFICIAL_PRICE, "官价原价与换算", Icons.Rounded.Public, Accent.BLUE),
    HomeFeatureEntry(QuickTabId.STUDENT, "高校教育权益库", Icons.Rounded.School, Accent.GREEN),
    HomeFeatureEntry(QuickTabId.ORDERS, "实付订单与质保", Icons.Rounded.ReceiptLong, Accent.YELLOW),
    HomeFeatureEntry(QuickTabId.LATENCY, "数据源在线测速", Icons.Rounded.Speed, Accent.RED),
    HomeFeatureEntry(QuickTabId.LIFE_DEALS, "生活优惠与限时活动", Icons.Rounded.Redeem, Accent.BLUE),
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

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun HomeHubScreen(
    enabledQuickTabs: List<QuickTabId>,
    onToggleTab: (QuickTabId) -> Unit,
    onReplaceTab: (QuickTabId, QuickTabId) -> Unit,
    onFeatureClick: (QuickTabId) -> Unit,
    onCategoryClick: (HomeCategoryTarget) -> Unit,
    membershipCount: Int = 18,
    isRefreshing: Boolean = false,
    onRefresh: () -> Unit = {},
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
    PullToRefreshBox(
        isRefreshing = isRefreshing,
        onRefresh = onRefresh,
        modifier = Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding(),
        contentAlignment = Alignment.TopCenter,
    ) {
        LazyVerticalGrid(
            columns = GridCells.Fixed(2),
            modifier = Modifier.widthIn(max = 680.dp).fillMaxSize(),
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
            items(features.chunked(2), key = { it.first().tabId.name }, span = { GridItemSpan(maxLineSpan) }) { pair ->
                Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    pair.forEach { entry ->
                HomeTile(
                    entry.tabId.label, entry.icon, entry.accent, "home_feature_${entry.tabId.name}",
                    modifier = Modifier.weight(1f).fillMaxHeight(),
                    subtitle = entry.subtitle,
                    feature = entry.tabId,
                    membershipCount = membershipCount,
                    pinned = entry.tabId in enabledQuickTabs,
                    onLongClick = {
                        haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                        editing = entry
                    },
                    onClick = { onFeatureClick(entry.tabId) },
                )
                    }
                }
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
    modifier: Modifier = Modifier,
    subtitle: String? = null,
    feature: QuickTabId? = null,
    membershipCount: Int = 0,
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
    val hero = feature == QuickTabId.MEMBERSHIP || feature == QuickTabId.LOW_PRICE
    val compact = feature != null && !hero
    val shape = RoundedCornerShape(if (hero) 24.dp else 22.dp)
    val borderColor = if (tokens.isDark) {
        Color.White.copy(alpha = 0.08f)
    } else {
        Color(0xFFE3E7EE)
    }
    Column(
        modifier = modifier
            .fillMaxWidth()
            .heightIn(min = if (hero) 138.dp else if (compact) 90.dp else 118.dp)
            .graphicsLayer {
                scaleX = scale.value
                scaleY = scale.value
            }
            .clip(shape)
            .background(scheme.surfaceContainerLowest)
            .border(1.dp, borderColor, shape)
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
            .padding(horizontal = if (hero) 9.dp else 8.dp, vertical = if (compact) 5.dp else 10.dp),
        horizontalAlignment = if (hero) Alignment.Start else Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(if (compact) 2.dp else 4.dp, Alignment.CenterVertically),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Box {
                IconBadgeCircle(
                    icon = icon, contentDescription = null, containerColor = palette.container,
                    tintColor = palette.onContainer, size = if (compact) 28.dp else 34.dp,
                )
            }
            if (hero) Text(title, style = MaterialTheme.typography.titleLarge, color = scheme.onSurface)
        }
        if (!hero) {
            Text(title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold,
                color = scheme.onSurface, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        if (subtitle != null) {
            Text(subtitle, style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant,
                maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        if (hero) {
            Spacer(Modifier.weight(1f))
            if (feature == QuickTabId.MEMBERSHIP) {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically) {
                    Row(horizontalArrangement = Arrangement.spacedBy((-13).dp)) {
                        listOf("ChatGPT Plus", "Claude Pro", "Gemini").forEach { brand ->
                            Box(Modifier.border(2.dp, scheme.surfaceContainerLowest, CircleShape)) {
                                BrandBadge(brand, 28.dp, 16.dp, CircleShape)
                            }
                        }
                    }
                    Text(
                        "$membershipCount 款在售",
                        Modifier.background(palette.container, CircleShape).padding(horizontal = 5.dp, vertical = 4.dp),
                        color = palette.onContainer, style = MaterialTheme.typography.labelSmall,
                        fontSize = 10.sp, maxLines = 1,
                    )
                }
            } else {
                PriceSparkline(Modifier.fillMaxWidth().height(36.dp))
            }
        }
    }
}
