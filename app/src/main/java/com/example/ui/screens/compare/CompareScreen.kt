@file:OptIn(ExperimentalMaterial3Api::class)

package com.example.ui.screens.compare

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Clear
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.Tune
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.ui.components.CapsuleTone
import com.example.ui.components.EmptyStateCard
import com.example.ui.components.ErrorRetryCard
import com.example.ui.components.GoogleBlue
import com.example.ui.components.StatusCapsule
import com.example.ui.components.glassBorder
import com.example.ui.components.glassSurfaceBrush
import com.example.ui.theme.AppThemeTokens
import com.example.viewmodel.CompareViewModel

private val ControlShape = RoundedCornerShape(10.dp)
private val CategoryPills = listOf("全部", "AI订阅", "网盘", "影音办公", "★ 收藏")

@Composable
fun CompareScreen(
    viewModel: CompareViewModel,
    onOfferClick: (String) -> Unit,
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val hasActiveDrawerFilters = uiState.filter.hasActiveDrawerFilters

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
                item(key = "header", contentType = "header") {
                    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        // Title + Subtitle + V1 Pill
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column {
                                Text(
                                    text = "比价看板",
                                    style = MaterialTheme.typography.headlineMedium,
                                    color = AppThemeTokens.colors.primaryText,
                                )
                                Text(
                                    text = "合规渠道实时核验 · 仅统计新鲜有效报价",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = AppThemeTokens.colors.secondaryText,
                                )
                            }
                            StatusCapsule(
                                text = "V1 自用版",
                                tone = CapsuleTone.BRAND,
                            )
                        }

                        // Translucent Glass Search Capsule + Filter Drawer Toggle
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(10.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Box(
                                modifier = Modifier
                                    .weight(1f)
                                    .height(52.dp)
                                    .clip(ControlShape)
                                    .background(glassSurfaceBrush())
                                    .glassBorder(cornerRadius = 10.dp),
                                contentAlignment = Alignment.CenterStart,
                            ) {
                                TextField(
                                    shape = ControlShape,
                                    value = uiState.searchQuery,
                                    onValueChange = viewModel::updateSearchQuery,
                                    singleLine = true,
                                    placeholder = {
                                        Text(
                                            text = if (uiState.selectedTabIndex == 0) {
                                                "搜索 AI订阅 / 网盘 / 影音办公..."
                                            } else {
                                                "切换上方分页可搜索商品..."
                                            },
                                            color = AppThemeTokens.colors.secondaryText,
                                            maxLines = 1,
                                            overflow = TextOverflow.Ellipsis,
                                        )
                                    },
                                    leadingIcon = {
                                        Icon(
                                            imageVector = Icons.Rounded.Search,
                                            contentDescription = "搜索",
                                            tint = AppThemeTokens.colors.secondaryText,
                                        )
                                    },
                                    trailingIcon = if (uiState.searchQuery.isNotEmpty()) {
                                        {
                                            IconButton(onClick = { viewModel.updateSearchQuery("") }) {
                                                Icon(
                                                    imageVector = Icons.Rounded.Clear,
                                                    contentDescription = "清空搜索",
                                                    tint = AppThemeTokens.colors.secondaryText,
                                                )
                                            }
                                        }
                                    } else {
                                        null
                                    },
                                    colors = TextFieldDefaults.colors(
                                        focusedContainerColor = Color.Transparent,
                                        unfocusedContainerColor = Color.Transparent,
                                        disabledContainerColor = Color.Transparent,
                                        focusedIndicatorColor = Color.Transparent,
                                        unfocusedIndicatorColor = Color.Transparent,
                                        focusedTextColor = AppThemeTokens.colors.primaryText,
                                        unfocusedTextColor = AppThemeTokens.colors.primaryText,
                                        cursorColor = GoogleBlue,
                                    ),
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .testTag("compare_search_input"),
                                )
                            }

                            if (uiState.selectedTabIndex == 0) {
                                val filterInteraction = remember { MutableInteractionSource() }
                                Box(
                                    modifier = Modifier
                                        .size(52.dp)
                                        .clip(RoundedCornerShape(10.dp))
                                        .background(glassSurfaceBrush())
                                        .glassBorder(cornerRadius = 10.dp)
                                        .testTag("compare_filter_button")
                                        .clickable(
                                            interactionSource = filterInteraction,
                                            indication = null,
                                            onClick = viewModel::toggleFilterDrawer,
                                        ),
                                    contentAlignment = Alignment.Center,
                                ) {
                                    Icon(
                                        imageVector = Icons.Rounded.Tune,
                                        contentDescription = "展开筛查收纳面板",
                                        tint = if (hasActiveDrawerFilters || uiState.isFilterDrawerExpanded) {
                                            GoogleBlue
                                        } else {
                                            AppThemeTokens.colors.primaryText
                                        },
                                        modifier = Modifier.size(22.dp),
                                    )
                                }
                            }
                        }

                        // Translucent Glass Segmented Switcher (50% Capsule)
                        GlassCapsuleSegmentedBar(
                            options = listOf("订阅与会员", "中转站倍率榜"),
                            selectedIndex = uiState.selectedTabIndex,
                            onSelected = viewModel::selectTab,
                            testTagPrefix = "compare_subtab",
                        )

                        // Category Quick-Filter Row + Lightweight Glass Drawer (Subscriptions Tab Only)
                        if (uiState.selectedTabIndex == 0) {
                            LazyRow(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .height(38.dp),
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                items(
                                    items = CategoryPills,
                                    key = { it },
                                ) { category ->
                                    val selected = uiState.filter.category == category
                                    val interaction = remember(category) { MutableInteractionSource() }
                                    Box(
                                        modifier = Modifier
                                            .height(34.dp)
                                            .clip(ControlShape)
                                            .background(
                                                if (selected) {
                                                    GoogleBlue.copy(alpha = 0.22f)
                                                } else {
                                                    AppThemeTokens.colors.neutralBg
                                                },
                                            )
                                            .testTag("compare_cat_$category")
                                            .clickable(
                                                interactionSource = interaction,
                                                indication = null,
                                                onClick = { viewModel.selectCategory(category) },
                                            )
                                            .padding(horizontal = 14.dp),
                                        contentAlignment = Alignment.Center,
                                    ) {
                                        Text(
                                            text = category,
                                            style = MaterialTheme.typography.labelLarge,
                                            fontSize = 13.sp,
                                            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium,
                                            color = if (selected) AppThemeTokens.colors.iconBadgeTint else AppThemeTokens.colors.secondaryText,
                                            maxLines = 1,
                                        )
                                    }
                                }
                            }

                            FilterDrawerPanel(
                                expanded = uiState.isFilterDrawerExpanded,
                                filter = uiState.filter,
                                onSelectDeliveryType = viewModel::selectDeliveryType,
                                onSelectSortMode = viewModel::selectSortMode,
                                onToggleHideNonStandard = viewModel::setHideNonStandard,
                                onToggleOnlyVerified24h = viewModel::setOnlyVerified24h,
                                onReset = viewModel::resetDrawerFilters,
                                onCollapse = viewModel::collapseFilterDrawer,
                            )
                        }
                    }
                }

                if (uiState.errorMessage != null) {
                    item(key = "error", contentType = "error") {
                        ErrorRetryCard(
                            message = uiState.errorMessage!!,
                            onRetry = viewModel::retry,
                        )
                    }
                } else if (uiState.isLoading) {
                    item(key = "loading", contentType = "loading") {
                        Box(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(vertical = 48.dp),
                            contentAlignment = Alignment.Center,
                        ) {
                            CircularProgressIndicator(color = GoogleBlue)
                        }
                    }
                } else if (uiState.selectedTabIndex == 0) {
                    if (uiState.offers.isEmpty()) {
                        item(key = "offers_empty", contentType = "empty") {
                            EmptyStateCard(
                                title = "暂无匹配的比价商品",
                                subtitle = "尝试切换分类胶囊、重置筛查条件或清空搜索词",
                                actionLabel = "清空全部条件",
                                onAction = viewModel::resetAllFilters,
                            )
                        }
                    } else {
                        items(
                            items = uiState.offers,
                            key = { it.spuId },
                            contentType = { "price_card" },
                        ) { offer ->
                            PriceCardItem(
                                offer = offer,
                                onClick = { onOfferClick(offer.spuId) },
                                onToggleFavorite = { viewModel.toggleFavorite(offer.spuId) },
                            )
                        }
                    }
                } else {
                    item(key = "relay_calculator", contentType = "relay_calculator") {
                        RelayCalculatorCard(
                            uiState = uiState,
                            onToggleExpanded = viewModel::toggleCalculatorExpanded,
                            onModeSelected = viewModel::setCalculatorMode,
                            onRechargeRateChange = viewModel::updateRechargeRateInput,
                            onGroupRatioChange = viewModel::updateGroupRatioInput,
                            onBudgetRmbChange = viewModel::updateBudgetRmbInput,
                            onMonthlyUsdChange = viewModel::updateMonthlyUsdInput,
                        )
                    }

                    item(key = "relay_filter_toggle", contentType = "relay_toggle") {
                        GlassCapsuleSegmentedBar(
                            options = listOf("精选可用 (99%+)", "全部站点"),
                            selectedIndex = if (uiState.onlyFeaturedRelays) 0 else 1,
                            onSelected = { idx -> viewModel.setOnlyFeaturedRelays(idx == 0) },
                            testTagPrefix = "relay_featured_toggle",
                        )
                    }

                    if (uiState.relaySites.isEmpty()) {
                        item(key = "relays_empty", contentType = "empty") {
                            EmptyStateCard(
                                title = "暂无符合条件的中转站",
                                subtitle = "切换到「全部站点」可查看未满 30 天或未核实汇率的收录站点",
                                actionLabel = "查看全部站点",
                                onAction = { viewModel.setOnlyFeaturedRelays(false) },
                            )
                        }
                    } else {
                        items(
                            items = uiState.relaySites,
                            key = { it.siteId },
                            contentType = { "relay_card" },
                        ) { site ->
                            RelaySiteCard(site = site)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun GlassCapsuleSegmentedBar(
    options: List<String>,
    selectedIndex: Int,
    onSelected: (Int) -> Unit,
    testTagPrefix: String,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .height(46.dp)
            .clip(ControlShape)
            .background(glassSurfaceBrush())
            .glassBorder(cornerRadius = 10.dp)
            .padding(4.dp),
        horizontalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        options.forEachIndexed { index, label ->
            val selected = index == selectedIndex
            val interaction = remember(label) { MutableInteractionSource() }
            Box(
                modifier = Modifier
                    .weight(1f)
                    .fillMaxSize()
                    .clip(RoundedCornerShape(8.dp))
                    .background(if (selected) AppThemeTokens.colors.selectedSegmentBg else Color.Transparent)
                    .testTag("${testTagPrefix}_$index")
                    .clickable(
                        interactionSource = interaction,
                        indication = null,
                        onClick = { onSelected(index) },
                    ),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    text = label,
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium,
                    color = if (selected) AppThemeTokens.colors.selectedSegmentText else AppThemeTokens.colors.secondaryText,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
    }
}
