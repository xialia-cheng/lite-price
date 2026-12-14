package com.example.ui.screens.home

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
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
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.data.model.QuickTabId
import com.example.ui.components.AmbientBackground
import com.example.ui.components.GoogleBlue
import com.example.ui.components.GoogleGreen
import com.example.ui.components.GoogleRed
import com.example.ui.components.GoogleYellow
import com.example.ui.components.glassBorder

private val FeatureCardShape = RoundedCornerShape(22.dp)
private val CategoryStripShape = RoundedCornerShape(percent = 50)
private val CardDarkSurface = Color(0xFF161A22).copy(alpha = 0.80f)

private data class HomeFeatureEntry(
    val tabId: QuickTabId,
    val subtitle: String,
    val icon: ImageVector,
    val accentColor: Color,
)

enum class HomeCategoryTarget(val label: String, val accentColor: Color) {
    AI_SUBSCRIPTION("AI 订阅", GoogleBlue),
    RELAY_COMPUTE("中转算力", GoogleRed),
    CLOUD_DRIVE("网盘会员", GoogleGreen),
    MEDIA_OFFICE("影音办公", GoogleYellow),
    EDU_PERKS("教育权益", GoogleBlue),
    OFFICIAL_MSRP("官方原价", GoogleGreen),
}

private val FeatureRows = listOf(
    listOf(
        HomeFeatureEntry(QuickTabId.WATCHLIST, "收藏价差实时看", Icons.Rounded.Star, GoogleYellow),
        HomeFeatureEntry(QuickTabId.LOW_PRICE, "近30天史低精选", Icons.Rounded.LocalOffer, GoogleGreen),
    ),
    listOf(
        HomeFeatureEntry(QuickTabId.MEMBERSHIP, "订阅会员全量览", Icons.Rounded.CardMembership, GoogleBlue),
        HomeFeatureEntry(QuickTabId.RELAY, "倍率榜与换算器", Icons.Rounded.Hub, GoogleRed),
    ),
    listOf(
        HomeFeatureEntry(QuickTabId.OFFICIAL_PRICE, "官价原价与换算", Icons.Rounded.Public, GoogleBlue),
        HomeFeatureEntry(QuickTabId.STUDENT, "高校教育权益库", Icons.Rounded.School, GoogleGreen),
    ),
    listOf(
        HomeFeatureEntry(QuickTabId.ORDERS, "实付台账与质保", Icons.Rounded.ReceiptLong, GoogleYellow),
        HomeFeatureEntry(QuickTabId.LATENCY, "数据源在线测速", Icons.Rounded.Speed, GoogleRed),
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

/**
 * Pure navigation Home screen ("简比价") with no offer list.
 * Visual rhythm contrast:
 * 1) 2 columns x 4 rows dark frosted glass feature cards for all 8 core functions.
 * 2) 3 columns x 2 rows compact 46.dp capsule category strips below.
 */
@Composable
fun HomeHubScreen(
    onFeatureClick: (QuickTabId) -> Unit,
    onCategoryClick: (HomeCategoryTarget) -> Unit,
) {
    AmbientBackground {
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
                verticalArrangement = Arrangement.spacedBy(18.dp),
            ) {
                item(key = "home_header", contentType = "header") {
                    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        Text(
                            text = "简比价",
                            style = MaterialTheme.typography.headlineMedium,
                            color = Color(0xFFF5F7FC),
                        )
                        Text(
                            text = "全站功能导航与分类直达",
                            style = MaterialTheme.typography.bodySmall,
                            color = Color(0xFF9EA6B8),
                        )
                    }
                }

                // Module 1: 2x4 All-Features Frosted Glass Cards
                item(key = "home_features_section", contentType = "features_grid") {
                    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Text(
                            text = "全部功能",
                            style = MaterialTheme.typography.titleSmall,
                            color = Color(0xFFC5CCDC),
                        )
                        FeatureRows.forEach { rowItems ->
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.spacedBy(10.dp),
                            ) {
                                rowItems.forEach { entry ->
                                    HomeFeatureCard(
                                        entry = entry,
                                        onClick = { onFeatureClick(entry.tabId) },
                                        modifier = Modifier.weight(1f),
                                    )
                                }
                            }
                        }
                    }
                }

                // Module 2: 3x2 Compact 46.dp Category Capsule Strips
                item(key = "home_categories_section", contentType = "categories_grid") {
                    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Text(
                            text = "品类直达",
                            style = MaterialTheme.typography.titleSmall,
                            color = Color(0xFFC5CCDC),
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

@Composable
private fun HomeFeatureCard(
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
            .background(CardDarkSurface)
            .glassBorder(cornerRadius = 22.dp)
            .testTag("home_feature_${entry.tabId.name}")
            .clickable(
                interactionSource = interactionSource,
                indication = null,
                onClick = onClick,
            )
            .padding(horizontal = 14.dp, vertical = 14.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Box(
                modifier = Modifier
                    .size(36.dp)
                    .clip(CircleShape)
                    .background(entry.accentColor.copy(alpha = 0.16f)),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = entry.icon,
                    contentDescription = entry.tabId.label,
                    tint = entry.accentColor,
                    modifier = Modifier.size(19.dp),
                )
            }
            Text(
                text = entry.tabId.label,
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold,
                color = Color(0xFFF3F6FC),
                maxLines = 1,
                softWrap = false,
            )
        }
        Text(
            text = entry.subtitle,
            style = MaterialTheme.typography.bodySmall,
            fontSize = 12.sp,
            color = Color(0xFF9EA6B8),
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
            .clip(CategoryStripShape)
            .background(CardDarkSurface)
            .glassBorder(isCapsule = true)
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
                .background(target.accentColor),
        )
        Spacer(modifier = Modifier.size(6.dp))
        Text(
            text = target.label,
            style = MaterialTheme.typography.labelLarge,
            fontSize = 12.5.sp,
            fontWeight = FontWeight.Medium,
            color = Color(0xFFE6EBF5),
            maxLines = 1,
            softWrap = false,
            overflow = TextOverflow.Ellipsis,
        )
    }
}
