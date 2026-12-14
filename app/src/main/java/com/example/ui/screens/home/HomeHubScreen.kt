package com.example.ui.screens.home

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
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
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CardMembership
import androidx.compose.material.icons.rounded.Hub
import androidx.compose.material.icons.rounded.LocalOffer
import androidx.compose.material.icons.rounded.Public
import androidx.compose.material.icons.rounded.ReceiptLong
import androidx.compose.material.icons.rounded.School
import androidx.compose.material.icons.rounded.Speed
import androidx.compose.material.icons.rounded.Star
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
import androidx.compose.ui.graphics.Shape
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
import com.example.ui.components.IconBadgeCircle
import com.example.ui.components.glassBorder
import com.example.ui.components.glassSurfaceBrush
import com.example.ui.theme.Accent
import com.example.ui.theme.AppThemeTokens
import com.example.ui.theme.ExpressiveShapes

private val FeatureCardShape = RoundedCornerShape(14.dp)

private data class HomeFeatureEntry(
    val tabId: QuickTabId,
    val subtitle: String,
    val icon: ImageVector,
    val accent: Accent,
    val shape: Shape,
)

enum class HomeCategoryTarget(val label: String, val accent: Accent) {
    AI_SUBSCRIPTION("AI 订阅", Accent.BLUE),
    RELAY_COMPUTE("中转算力", Accent.RED),
    CLOUD_DRIVE("网盘会员", Accent.GREEN),
    MEDIA_OFFICE("影音办公", Accent.YELLOW),
    EDU_PERKS("教育权益", Accent.BLUE),
    OFFICIAL_MSRP("官方原价", Accent.GREEN),
}

private val FeatureRows = listOf(
    listOf(
        HomeFeatureEntry(QuickTabId.WATCHLIST, "收藏价差实时看", Icons.Rounded.Star, Accent.YELLOW, ExpressiveShapes.Clover),
        HomeFeatureEntry(QuickTabId.LOW_PRICE, "近30天史低精选", Icons.Rounded.LocalOffer, Accent.GREEN, ExpressiveShapes.Label),
    ),
    listOf(
        HomeFeatureEntry(QuickTabId.MEMBERSHIP, "订阅会员全量览", Icons.Rounded.CardMembership, Accent.BLUE, ExpressiveShapes.Member),
        HomeFeatureEntry(QuickTabId.RELAY, "倍率榜与换算器", Icons.Rounded.Hub, Accent.RED, ExpressiveShapes.Hexagon),
    ),
    listOf(
        HomeFeatureEntry(QuickTabId.OFFICIAL_PRICE, "官价原价与换算", Icons.Rounded.Public, Accent.BLUE, CircleShape),
        HomeFeatureEntry(QuickTabId.STUDENT, "高校教育权益库", Icons.Rounded.School, Accent.GREEN, ExpressiveShapes.Drop),
    ),
    listOf(
        HomeFeatureEntry(QuickTabId.ORDERS, "实付订单与质保", Icons.Rounded.ReceiptLong, Accent.YELLOW, ExpressiveShapes.Ticket),
        HomeFeatureEntry(QuickTabId.LATENCY, "数据源在线测速", Icons.Rounded.Speed, Accent.RED, ExpressiveShapes.Diamond),
    ),
)

private val CategoryRows = listOf(
    listOf(
        HomeCategoryTarget.AI_SUBSCRIPTION,
        HomeCategoryTarget.RELAY_COMPUTE,
        HomeCategoryTarget.CLOUD_DRIVE,
    ),
    listOf(
        HomeCategoryTarget.MEDIA_OFFICE,
        HomeCategoryTarget.EDU_PERKS,
        HomeCategoryTarget.OFFICIAL_MSRP,
    ),
)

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
    Box(modifier = Modifier.fillMaxSize()) {
        Box(
            modifier = Modifier.fillMaxSize(),
            contentAlignment = Alignment.TopCenter,
        ) {
            LazyColumn(
                modifier = Modifier
                    .widthIn(max = 680.dp)
                    .fillMaxSize()
                    .statusBarsPadding(),
                contentPadding = PaddingValues(
                    start = 16.dp,
                    end = 16.dp,
                    top = 12.dp,
                    bottom = 112.dp,
                ),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                item(key = "home_header", contentType = "header") {
                    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        Text(
                            text = "简比价",
                            style = MaterialTheme.typography.headlineMedium,
                            color = AppThemeTokens.colors.primaryText,
                        )
                        Text(
                            text = "全站功能导航与分类直达",
                            style = MaterialTheme.typography.bodySmall,
                            color = AppThemeTokens.colors.secondaryText,
                        )
                    }
                }

                // Module 1: 2x4 All-Features Frosted Glass Cards
                item(key = "home_features_section", contentType = "features_grid") {
                    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                            Text(
                                text = "全部功能",
                                modifier = Modifier.weight(1f),
                                style = MaterialTheme.typography.titleSmall,
                                color = AppThemeTokens.colors.primaryText,
                            )
                            Text(
                                text = "长按可固定至底栏",
                                style = MaterialTheme.typography.labelSmall,
                                color = AppThemeTokens.colors.secondaryText,
                            )
                        }
                        FeatureRows.forEach { rowItems ->
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.spacedBy(10.dp),
                            ) {
                                rowItems.forEach { entry ->
                                    HomeFeatureCard(
                                        entry = entry,
                                        pinned = entry.tabId in enabledQuickTabs,
                                        onLongClick = {
                                            haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                                            editing = entry
                                        },
                                        onClick = { onFeatureClick(entry.tabId) },
                                        modifier = Modifier.weight(1f),
                                    )
                                }
                            }
                        }
                    }
                }

                // Category shortcuts
                item(key = "home_categories_section", contentType = "categories_grid") {
                    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Text(
                            text = "品类直达",
                            style = MaterialTheme.typography.titleSmall,
                            color = AppThemeTokens.colors.secondaryText,
                        )
                        CategoryRows.forEach { rowItems ->
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                rowItems.forEach { target ->
                                    HomeCategoryCapsule(
                                        target = target,
                                        onClick = { onCategoryClick(target) },
                                        modifier = Modifier.weight(1f),
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun HomeFeatureCard(
    pinned: Boolean,
    onLongClick: () -> Unit,
    entry: HomeFeatureEntry,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val interactionSource = remember(entry.tabId) { MutableInteractionSource() }
    val isPressed by interactionSource.collectIsPressedAsState()
    val scaleState = animateFloatAsState(
        targetValue = if (isPressed) 0.968f else 1f,
        animationSpec = spring(dampingRatio = 0.65f, stiffness = 500f),
        label = "homeFeatureScale_${entry.tabId.name}",
    )

    Column(
        modifier = modifier
            .graphicsLayer {
                val s = scaleState.value
                scaleX = s
                scaleY = s
            }
            .clip(FeatureCardShape)
            .background(AppThemeTokens.colors.cardSurface.copy(alpha = 0.86f))
            .glassBorder(cornerRadius = 14.dp)
            .testTag("home_feature_${entry.tabId.name}")
            .semantics { stateDescription = if (pinned) "已固定至底栏" else "未固定" }
            .combinedClickable(
                onLongClick = onLongClick,
                onLongClickLabel = "设置底部导航栏",
                interactionSource = interactionSource,
                indication = null,
                onClick = onClick,
            )
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            val palette = AppThemeTokens.colors[entry.accent]
            IconBadgeCircle(
                icon = entry.icon,
                contentDescription = entry.tabId.label,
                containerColor = palette.container,
                tintColor = palette.tint,
                shape = entry.shape,
            )
            Text(
                text = entry.tabId.label,
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold,
                color = AppThemeTokens.colors.primaryText,
                maxLines = 1,
                softWrap = false,
            )
            if (pinned) {
                Spacer(Modifier.weight(1f))
                Box(
                    Modifier.align(Alignment.Top).size(7.dp).clip(CircleShape)
                        .background(palette.tint),
                )
            }
        }
        Text(
            text = entry.subtitle,
            style = MaterialTheme.typography.bodySmall,
            fontSize = 12.sp,
            color = AppThemeTokens.colors.secondaryText,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

@Composable
private fun HomeCategoryCapsule(
    target: HomeCategoryTarget,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val interactionSource = remember(target) { MutableInteractionSource() }
    val isPressed by interactionSource.collectIsPressedAsState()
    val scaleState = animateFloatAsState(
        targetValue = if (isPressed) 0.96f else 1f,
        animationSpec = spring(dampingRatio = 0.65f, stiffness = 500f),
        label = "homeCategoryScale_${target.name}",
    )

    Row(
        modifier = modifier
            .height(46.dp)
            .graphicsLayer {
                val s = scaleState.value
                scaleX = s
                scaleY = s
            }
            .clip(ExpressiveShapes.Category)
            .background(AppThemeTokens.colors.cardSurface.copy(alpha = 0.86f))
            .border(1.dp, AppThemeTokens.colors.glassHighlightEdge.copy(alpha = 0.25f), ExpressiveShapes.Category)
            .testTag("home_category_${target.name}")
            .clickable(
                interactionSource = interactionSource,
                indication = null,
                onClick = onClick,
            )
            .padding(horizontal = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.Center,
    ) {
        Box(
            modifier = Modifier
                .size(6.dp)
                .clip(CircleShape)
                .background(AppThemeTokens.colors[target.accent].tint),
        )
        Spacer(modifier = Modifier.size(6.dp))
        Text(
            text = target.label,
            style = MaterialTheme.typography.labelLarge,
            fontSize = 12.5.sp,
            fontWeight = FontWeight.Medium,
            color = AppThemeTokens.colors.primaryText,
            maxLines = 1,
            softWrap = false,
            overflow = TextOverflow.Ellipsis,
        )
    }
}
