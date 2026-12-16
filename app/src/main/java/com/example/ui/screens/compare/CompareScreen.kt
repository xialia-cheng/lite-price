@file:OptIn(ExperimentalMaterial3Api::class)

package com.example.ui.screens.compare

import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Clear
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.SwapHoriz
import androidx.compose.material.icons.rounded.Tune
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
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
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.ui.components.CompactFilterMenu
import com.example.ui.components.EmptyStateCard
import com.example.ui.components.ErrorRetryCard
import com.example.ui.components.ExpressiveFilterChip
import com.example.ui.components.FilterChipGroup
import com.example.ui.components.GoogleBlue
import com.example.ui.components.glassBorder
import com.example.ui.components.glassSurfaceBrush
import com.example.ui.theme.Accent
import com.example.ui.theme.AppThemeTokens
import com.example.viewmodel.CompareViewModel

private val ControlShape = RoundedCornerShape(10.dp)

@Composable
fun CompareScreen(
    viewModel: CompareViewModel,
    onOfferClick: (String) -> Unit,
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val error = if (uiState.selectedTabIndex == 0) uiState.errorMessage else uiState.relayError
    val hasActiveDrawerFilters = uiState.filter.hasActiveDrawerFilters

    PullToRefreshBox(
        isRefreshing = uiState.isRefreshing,
        onRefresh = viewModel::refresh,
        modifier = Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding(),
    ) {
        Box(
            modifier = Modifier.fillMaxSize(),
            contentAlignment = Alignment.TopCenter,
        ) {
            LazyColumn(
                modifier = Modifier
                    .widthIn(max = 680.dp)
                    .fillMaxSize(),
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
                        val showOffers = uiState.selectedTabIndex == 0
                        Column {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Text(
                                    text = if (showOffers) "比价看板" else "中转站倍率榜",
                                    style = MaterialTheme.typography.headlineMedium,
                                    color = AppThemeTokens.colors.primaryText,
                                    modifier = Modifier.weight(1f),
                                )
                                val otherTab = if (showOffers) 1 else 0
                                TextButton(
                                    onClick = { viewModel.selectTab(otherTab) },
                                    modifier = Modifier.testTag("compare_subtab_$otherTab"),
                                ) {
                                    Icon(Icons.Rounded.SwapHoriz, contentDescription = null, modifier = Modifier.size(18.dp))
                                    Text(if (showOffers) "中转站倍率榜" else "订阅与会员", Modifier.padding(start = 4.dp))
                                }
                            }
                            Text(
                                text = if (viewModel.isDemo) "本地演示 · 价格与库存均为示例" else "仅展示有效报价 · 参考报价请核对规格",
                                style = MaterialTheme.typography.bodySmall,
                                color = AppThemeTokens.colors.secondaryText,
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
                                    .heightIn(min = 52.dp)
                                    .clip(ControlShape)
                                    .background(glassSurfaceBrush())
                                    .glassBorder(cornerRadius = 10.dp),
                                contentAlignment = Alignment.CenterStart,
                            ) {
                                TextField(
                                    shape = ControlShape,
                                    enabled = true,
                                    value = if (uiState.selectedTabIndex == 0) uiState.searchQuery else uiState.relaySearchQuery,
                                    onValueChange = { value ->
                                        if (uiState.selectedTabIndex == 0) {
                                            viewModel.updateSearchQuery(value)
                                        } else {
                                            viewModel.updateRelaySearchQuery(value)
                                        }
                                    },
                                    singleLine = true,
                                    placeholder = {
                                        Text(
                                            text = if (uiState.selectedTabIndex == 0) {
                                                "搜商品、品类或交付"
                                            } else {
                                                "搜索中转站名称或 ID"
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
                                    trailingIcon = if (
                                        (uiState.selectedTabIndex == 0 && uiState.searchQuery.isNotEmpty()) ||
                                        (uiState.selectedTabIndex == 1 && uiState.relaySearchQuery.isNotEmpty())
                                    ) {
                                        {
                                            IconButton(
                                                onClick = {
                                                    if (uiState.selectedTabIndex == 0) {
                                                        viewModel.updateSearchQuery("")
                                                    } else {
                                                        viewModel.updateRelaySearchQuery("")
                                                    }
                                                },
                                            ) {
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

                        if (showOffers) {
                            val filter = uiState.filter
                            val categories = remember(viewModel.isDemo, filter.category == "影音办公") {
                                buildMap {
                                    put("全部", "全部")
                                    put("AI 订阅", "AI订阅")
                                    for (name in listOf("影音", "网盘", "办公")) put(name, name)
                                    put("生活会员", "会员订阅")
                                    for (name in listOf("游戏", "域名", "云算力")) put(name, name)
                                    if (!viewModel.isDemo) {
                                        put("VPS", "VPS")
                                        put("风险观察", "风险观察")
                                    }
                                    // Preserve the combined category when arriving from Home.
                                    if (filter.category == "影音办公") put("影音办公", "影音办公")
                                }
                            }
                            Row(
                                modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                CompactFilterMenu(
                                    label = "品类",
                                    options = categories,
                                    selected = filter.category,
                                    onSelect = viewModel::selectCategory,
                                    modifier = Modifier.testTag("compare_category_menu"),
                                )
                                ExpressiveFilterChip(
                                    label = "★ 收藏",
                                    selected = uiState.favoritesOnly,
                                    accent = Accent.YELLOW,
                                    onClick = viewModel::toggleFavoritesOnly,
                                    testTag = "compare_cat_★ 收藏",
                                )
                                ExpressiveFilterChip(
                                    label = "隐藏非标",
                                    selected = filter.hideNonStandard,
                                    accent = Accent.GREEN,
                                    onClick = { viewModel.setHideNonStandard(!filter.hideNonStandard) },
                                    testTag = "compare_hide_non_standard",
                                )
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

                if (error != null) {
                    item(key = "error", contentType = "error") {
                        ErrorRetryCard(
                            message = error,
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
                                subtitle = "尝试切换品类、重置筛查条件或清空搜索词",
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
                        FilterChipGroup(
                            options = listOf("精选可用 (99%+)", "全部站点"),
                            selectedIndex = if (uiState.onlyFeaturedRelays) 0 else 1,
                            onSelected = { idx -> viewModel.setOnlyFeaturedRelays(idx == 0) },
                            testTagPrefix = "relay_featured_toggle",
                        )
                    }

                    item(key = "relay_quick_filters", contentType = "relay_quick_filters") {
                        RelayQuickFilterRow(
                            selected = uiState.relayQuickFilter,
                            onSelect = viewModel::selectRelayQuickFilter,
                        )
                    }

                    if (uiState.relaySites.isEmpty()) {
                        val hasRelayQueryOrFilter =
                            uiState.relaySearchQuery.isNotBlank() || uiState.relayQuickFilter != com.example.viewmodel.RelayQuickFilter.ALL
                        item(key = "relays_empty", contentType = "empty") {
                            EmptyStateCard(
                                title = "暂无符合条件的中转站",
                                subtitle = if (hasRelayQueryOrFilter) {
                                    "尝试清空搜索词或重置快捷筛选"
                                } else {
                                    "切换到「全部站点」可查看未满 30 天或未核实汇率的收录站点"
                                },
                                actionLabel = if (hasRelayQueryOrFilter) "重置搜索与筛选" else "查看全部站点",
                                onAction = {
                                    if (hasRelayQueryOrFilter) {
                                        viewModel.resetRelayFilters()
                                    }
                                    viewModel.setOnlyFeaturedRelays(false)
                                },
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
