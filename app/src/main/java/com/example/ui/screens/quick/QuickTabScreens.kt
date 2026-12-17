@file:OptIn(ExperimentalMaterial3Api::class)

package com.example.ui.screens.quick

import android.os.Build
import android.widget.Toast
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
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
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.ArrowBack
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Schedule
import androidx.compose.material.icons.rounded.Speed
import androidx.compose.material.icons.rounded.TrendingDown
import androidx.compose.material.icons.rounded.TrendingUp
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.data.model.OfficialPriceBenchmark
import com.example.data.model.PurchasedOrderItem
import com.example.data.model.SourceLatencyItem
import com.example.ui.components.BrandBadge
import com.example.ui.components.CapsuleTone
import com.example.ui.components.EmptyStateCard
import com.example.ui.components.ExpressiveFilterChip
import com.example.ui.components.FinancialCard
import com.example.ui.components.GoogleBlue
import com.example.ui.components.GoogleGreen
import com.example.ui.components.GoogleRed
import com.example.ui.components.IconBadgeCircle
import com.example.ui.components.PriceAtlasChart
import com.example.ui.components.PriceNumberText
import com.example.ui.components.StatusCapsule
import com.example.ui.screens.compare.PriceCardItem
import com.example.ui.screens.compare.RelayCalculatorCard
import com.example.ui.screens.compare.RelayQuickFilterRow
import com.example.ui.screens.compare.RelaySiteCard
import com.example.ui.theme.Accent
import com.example.ui.theme.AppThemeTokens
import com.example.viewmodel.CompareViewModel
import com.example.viewmodel.QuickFeed
import com.example.viewmodel.QuickTabViewModel
import java.net.URI
import java.util.Locale
import kotlin.math.abs

@Composable
private fun QuickTabScaffold(
    title: String,
    subtitle: String,
    badgeText: String,
    onBack: (() -> Unit)? = null,
    trailingAction: (@Composable () -> Unit)? = null,
    errorMessage: String? = null,
    onRetry: (() -> Unit)? = null,
    content: LazyListScope.() -> Unit,
) {
    Box(modifier = Modifier.fillMaxSize()) {
        Box(
            modifier = Modifier.fillMaxSize(),
            contentAlignment = Alignment.TopCenter,
        ) {
            LazyColumn(
                modifier = Modifier
                    .widthIn(max = 680.dp)
                    .fillMaxSize()
                    .statusBarsPadding()
                    .navigationBarsPadding(),
                contentPadding = PaddingValues(
                    start = 16.dp,
                    end = 16.dp,
                    top = 12.dp,
                    bottom = 112.dp,
                ),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                item(key = "quick_header", contentType = "header") {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        if (onBack != null) {
                            IconButton(
                                onClick = onBack,
                                modifier = Modifier
                                    .size(36.dp)
                                    .clip(RoundedCornerShape(10.dp))
                                    .background(AppThemeTokens.colors.neutralBg)
                                    .testTag("subpage_back_button"),
                            ) {
                                Icon(
                                    imageVector = Icons.Rounded.ArrowBack,
                                    contentDescription = "返回",
                                    tint = AppThemeTokens.colors.primaryText,
                                    modifier = Modifier.size(18.dp),
                                )
                            }
                            Spacer(modifier = Modifier.width(10.dp))
                        }
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = title,
                                style = MaterialTheme.typography.headlineMedium,
                                color = AppThemeTokens.colors.primaryText,
                            )
                            Text(
                                text = subtitle,
                                style = MaterialTheme.typography.bodySmall,
                                color = AppThemeTokens.colors.secondaryText,
                                maxLines = 2,
                                overflow = TextOverflow.Ellipsis,
                            )
                        }
                        Spacer(modifier = Modifier.width(8.dp))
                        if (trailingAction != null) {
                            trailingAction()
                        } else {
                            StatusCapsule(text = badgeText, tone = CapsuleTone.BRAND)
                        }
                    }
                }
                if (errorMessage != null) {
                    item(key = "quick_error") {
                        Column {
                            EmptyStateCard(title = "加载未完成", subtitle = errorMessage)
                            if (onRetry != null) androidx.compose.material3.TextButton(onClick = onRetry) {
                                Text("重试")
                            }
                        }
                    }
                }
                content()
            }
        }
    }
}

@Composable
fun WatchlistQuickScreen(
    viewModel: QuickTabViewModel,
    onOfferClick: (String) -> Unit,
    onBack: (() -> Unit)? = null,
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()

    QuickTabScaffold(
        title = "关注清单",
        subtitle = "已收藏商品实时价差与涨跌追踪",
        badgeText = "共 ${uiState.favorites.size} 项",
        onBack = onBack,
        errorMessage = uiState.watchlistError,
        onRetry = { viewModel.retry(QuickFeed.WATCHLIST) },
    ) {
        if (uiState.favorites.isEmpty() && uiState.watchlistError == null) {
            item(key = "watch_empty", contentType = "empty") {
                EmptyStateCard(
                    title = "暂未关注商品",
                    subtitle = "在比价列表点击卡片星标 ★ 即可加入实时涨跌关注",
                )
            }
        } else {
            items(
                items = uiState.favorites,
                key = { it.summary.spuId },
                contentType = { "watchlist_card" },
            ) { fav ->
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    val delta = fav.priceDelta
                    val (deltaLabel, deltaTone, deltaIcon) = when {
                        delta == null -> Triple("暂无可比基准", CapsuleTone.NEUTRAL, null)
                        delta < -0.005 -> Triple(
                            String.format(Locale.US, "较${fav.baselineLabel}降 ¥%.2f", abs(delta)),
                            CapsuleTone.GREEN,
                            Icons.Rounded.TrendingDown,
                        )
                        delta > 0.005 -> Triple(
                            String.format(Locale.US, "较${fav.baselineLabel}涨 ¥%.2f", delta),
                            CapsuleTone.RED,
                            Icons.Rounded.TrendingUp,
                        )
                        else -> Triple(
                            String.format(Locale.US, "基准 ¥%.2f · 价格持平", fav.savedBaselinePrice),
                            CapsuleTone.NEUTRAL,
                            null,
                        )
                    }
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 4.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        StatusCapsule(text = deltaLabel, tone = deltaTone, leadingIcon = deltaIcon)
                        Text(
                            text = fav.savedBaselinePrice?.let { String.format(Locale.US, "${fav.baselineLabel} ¥%.2f", it) }.orEmpty(),
                            style = MaterialTheme.typography.labelSmall,
                            color = AppThemeTokens.colors.secondaryText,
                        )
                    }
                    PriceCardItem(
                        offer = fav.summary,
                        onClick = { onOfferClick(fav.summary.spuId) },
                        onToggleFavorite = { viewModel.toggleFavorite(fav.summary.spuId, QuickFeed.WATCHLIST) },
                    )
                }
            }
        }
    }
}

@Composable
fun LowPriceQuickScreen(
    viewModel: QuickTabViewModel,
    onOfferClick: (String) -> Unit,
    onBack: (() -> Unit)? = null,
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()

    QuickTabScaffold(
        title = "低价 · 价格图谱",
        subtitle = "选择商品，查看最低价与均价走势",
        badgeText = "低价 ${uiState.lowPriceOffers.size} 项",
        onBack = onBack,
        errorMessage = uiState.offersError ?: uiState.historyError,
        onRetry = { viewModel.retry(if (uiState.offersError != null) QuickFeed.OFFERS else QuickFeed.HISTORY) },
    ) {
        if (uiState.membershipOffers.isEmpty()) {
            if (uiState.offersError == null && uiState.historyError == null) item {
                EmptyStateCard(title = "暂无数据", subtitle = "有可用数据后将在此显示")
            }
            return@QuickTabScaffold
        }
        item(key = "atlas_products") {
            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                items(uiState.membershipOffers, key = { it.spuId }) { offer ->
                    val selected = offer.spuId == uiState.atlasId
                    val scheme = MaterialTheme.colorScheme
                    Row(
                        Modifier.clip(CircleShape)
                            .background(if (selected) scheme.primaryContainer else scheme.surfaceContainerLowest)
                            .testTag("atlas_product_${offer.spuId}")
                            .selectable(selected) { viewModel.selectAtlas(offer.spuId) }
                            .padding(start = 5.dp, end = 12.dp, top = 6.dp, bottom = 6.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        BrandBadge(offer.title, 28.dp, 16.dp, CircleShape)
                        Text(offer.title, style = MaterialTheme.typography.labelLarge,
                            color = if (selected) AppThemeTokens.colors.blue.onContainer else scheme.onSurface)
                    }
                }
            }
        }
        uiState.history?.let { history ->
            val product = uiState.membershipOffers.firstOrNull { it.spuId == history.spuId }
            if (product != null) {
                item(key = "atlas_chart") {
                    PriceAtlasChart(history, product.inStockChannelCount)
                }
            }
        }
        item(key = "low_heading") {
            Text("近30天破史低精选", style = MaterialTheme.typography.titleMedium,
                color = MaterialTheme.colorScheme.onSurface)
        }
        if (uiState.lowPriceOffers.isEmpty() && uiState.offersError == null && uiState.historyError == null) {
            item(key = "low_empty", contentType = "empty") {
                EmptyStateCard(
                    title = "当前暂无近 30 天低价提醒",
                    subtitle = "系统将自动筛选合规且接近 30 天史低的渠道报价",
                )
            }
        } else {
            items(
                items = uiState.lowPriceOffers,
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
    }
}

@Composable
fun MembershipQuickScreen(
    viewModel: QuickTabViewModel,
    onOfferClick: (String) -> Unit,
    onBack: (() -> Unit)? = null,
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()

    QuickTabScaffold(
        title = "订阅与会员",
        subtitle = "AI 订阅、网盘会员与影音办公全量比价",
        badgeText = "在售 ${uiState.membershipOffers.size} 项",
        onBack = onBack,
        errorMessage = uiState.offersError,
        onRetry = { viewModel.retry(QuickFeed.OFFERS) },
    ) {
        if (uiState.membershipOffers.isEmpty() && uiState.offersError == null) item {
            EmptyStateCard(title = "暂无数据", subtitle = "有可用数据后将在此显示")
        }
        items(
            items = uiState.membershipOffers,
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
}

@Composable
fun RelayQuickScreen(
    compareViewModel: CompareViewModel,
    onBack: (() -> Unit)? = null,
) {
    val uiState by compareViewModel.uiState.collectAsStateWithLifecycle()

    QuickTabScaffold(
        title = "中转倍率榜",
        subtitle = "双向实际倍率计算器与三坑校验榜单",
        badgeText = "站点 ${uiState.relaySites.size} 个",
        onBack = onBack,
        errorMessage = uiState.relayError,
        onRetry = compareViewModel::retry,
    ) {
        item(key = "quick_relay_calc", contentType = "relay_calc") {
            RelayCalculatorCard(
                uiState = uiState,
                onToggleExpanded = compareViewModel::toggleCalculatorExpanded,
                onModeSelected = compareViewModel::setCalculatorMode,
                onRechargeRateChange = compareViewModel::updateRechargeRateInput,
                onGroupRatioChange = compareViewModel::updateGroupRatioInput,
                onBudgetRmbChange = compareViewModel::updateBudgetRmbInput,
                onMonthlyUsdChange = compareViewModel::updateMonthlyUsdInput,
            )
        }

        item(key = "quick_relay_filters", contentType = "relay_quick_filters") {
            RelayQuickFilterRow(
                selected = uiState.relayQuickFilter,
                onSelect = compareViewModel::selectRelayQuickFilter,
            )
        }

        if (uiState.relaySites.isEmpty() && uiState.relayError == null) {
            item(key = "quick_relays_empty", contentType = "empty") {
                EmptyStateCard(
                    title = "暂无符合条件的中转站",
                    subtitle = "尝试切换其他快捷筛选条件",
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

@Composable
fun OfficialPriceQuickScreen(
    viewModel: QuickTabViewModel,
    onBack: (() -> Unit)? = null,
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()

    LaunchedEffect(viewModel) { viewModel.loadBenchmarks() }
    QuickTabScaffold(
        title = "定价对照",
        subtitle = if (viewModel.isDemo) "官方地区订阅价、API 原价与中转倍率换算" else "美区订阅月付与模型输入价分列，币种不混算",
        badgeText = "定价 ${uiState.officialBenchmarks.size} 项",
        onBack = onBack,
        errorMessage = uiState.benchmarksError,
        onRetry = { viewModel.retry(QuickFeed.BENCHMARKS) },
    ) {
        if (!viewModel.isDemo && uiState.officialBenchmarks.isEmpty() && uiState.benchmarksError == null) {
            item { EmptyStateCard(title = "暂无参考价", subtitle = "数据由服务端提供，不自行推算汇率") }
        }
        items(
            items = uiState.officialBenchmarks,
            key = { it.id },
            contentType = { "official_card" },
        ) { item ->
            OfficialBenchmarkCard(item = item)
        }
    }
}

@Composable
private fun OfficialBenchmarkCard(item: OfficialPriceBenchmark) {
    FinancialCard(contentPadding = PaddingValues(12.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.Top,
        ) {
            Row(
                modifier = Modifier.weight(1f),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                BrandBadge(item.serviceName)
                Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    Text(
                        text = item.serviceName,
                        style = MaterialTheme.typography.titleMedium,
                        color = AppThemeTokens.colors.primaryText,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                    )
                    Text(
                        text = item.regionLabel,
                        style = MaterialTheme.typography.labelSmall,
                        color = AppThemeTokens.colors.secondaryText,
                    )
                }
            }
            Spacer(modifier = Modifier.width(8.dp))
            PriceNumberText(
                text = item.officialPriceText,
                fontSize = 16.sp,
                color = AppThemeTokens.colors.iconBadgeTint,
            )
        }
        Spacer(modifier = Modifier.height(8.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            StatusCapsule(text = item.tagText, tone = CapsuleTone.BRAND)
        }
        Spacer(modifier = Modifier.height(8.dp))
        Text(
            text = item.rmbReferenceText,
            style = MaterialTheme.typography.bodySmall,
            color = AppThemeTokens.colors.primaryText,
        )
        Spacer(modifier = Modifier.height(4.dp))
        Text(
            text = item.billingNote,
            style = MaterialTheme.typography.labelSmall,
            color = AppThemeTokens.colors.secondaryText,
        )
        item.sourceUrl?.let { SourceLink(it) }
    }
}

@Composable
fun OrdersQuickScreen(
    viewModel: QuickTabViewModel,
    onBack: (() -> Unit)? = null,
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()

    LaunchedEffect(viewModel) { viewModel.loadOrders() }
    QuickTabScaffold(
        title = "已购订单",
        subtitle = "个人实付记录、购买渠道与剩余质保周期",
        badgeText = "订单 ${uiState.purchasedOrders.size} 笔",
        onBack = onBack,
        errorMessage = uiState.ordersError,
        onRetry = { viewModel.retry(QuickFeed.ORDERS) },
    ) {
        if (uiState.purchasedOrders.isEmpty() && uiState.ordersError == null) item {
            EmptyStateCard(title = "暂无数据", subtitle = "有可用数据后将在此显示")
        }
        items(
            items = uiState.purchasedOrders,
            key = { it.orderId },
            contentType = { "order_card" },
        ) { order ->
            PurchasedOrderCard(order = order)
        }
    }
}

@Composable
private fun PurchasedOrderCard(order: PurchasedOrderItem) {
    val isSoonExpiring = order.remainingDays != null && order.remainingDays <= 25
    FinancialCard(contentPadding = PaddingValues(12.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            BrandBadge(order.productTitle)
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Text(
                    text = order.productTitle,
                    style = MaterialTheme.typography.titleMedium.copy(
                        lineBreak = androidx.compose.ui.text.style.LineBreak.Heading,
                    ),
                    color = AppThemeTokens.colors.primaryText,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        text = "渠道：${order.channelName}",
                        modifier = Modifier.weight(1f),
                        style = MaterialTheme.typography.bodySmall,
                        color = AppThemeTokens.colors.secondaryText,
                    )
                    PriceNumberText(
                        text = String.format(Locale.US, "实付 ¥%.2f", order.paidPrice),
                        fontSize = 16.sp,
                        color = AppThemeTokens.colors.primaryText,
                    )
                }
            }
        }
        Spacer(modifier = Modifier.height(8.dp))
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(12.dp))
                .background(AppThemeTokens.colors.neutralBg)
                .padding(horizontal = 12.dp, vertical = 8.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            StatusCapsule(
                text = order.statusLabel,
                tone = if (isSoonExpiring) CapsuleTone.AMBER else CapsuleTone.GREEN,
            )
            PriceNumberText(
                text = order.remainingDays?.let { "质保/到期剩余 $it 天" } ?: "未记录到期时间",
                fontSize = 12.5.sp,
                color = if (isSoonExpiring) AppThemeTokens.colors.amberText else AppThemeTokens.colors.greenText,
                boldWeight = FontWeight.SemiBold,
            )
        }
    }
}

@Composable
fun LatencyQuickScreen(
    viewModel: QuickTabViewModel,
    onBack: (() -> Unit)? = null,
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val pingInteraction = remember { MutableInteractionSource() }

    LaunchedEffect(viewModel) { viewModel.loadSources() }
    val refreshLabel = if (viewModel.isDemo) "重新测速" else "刷新状态"
    QuickTabScaffold(
        title = if (viewModel.isDemo) "节点测速" else "数据源状态",
        subtitle = if (viewModel.isDemo) "中转节点与合规报价源在线状态及延迟" else "由服务器报告；服务连接延迟可在「我的」测试",
        badgeText = "在线",
        onBack = onBack,
        errorMessage = uiState.sourcesError,
        onRetry = { viewModel.retry(QuickFeed.SOURCES) },
        trailingAction = {
            Row(
                modifier = Modifier
                    .clip(RoundedCornerShape(10.dp))
                    .background(GoogleBlue.copy(alpha = 0.22f))
                    .testTag("latency_ping_all_button")
                    .clickable(
                        enabled = !uiState.isPingingSources,
                        interactionSource = pingInteraction,
                        indication = null,
                        onClick = viewModel::pingAllSources,
                    )
                    .padding(horizontal = 12.dp, vertical = 7.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                Icon(
                    imageVector = Icons.Rounded.Refresh,
                    contentDescription = refreshLabel,
                    tint = AppThemeTokens.colors.iconBadgeTint,
                    modifier = Modifier.size(15.dp),
                )
                Text(
                    text = if (uiState.isPingingSources) "刷新中" else refreshLabel,
                    style = MaterialTheme.typography.labelMedium,
                    color = AppThemeTokens.colors.iconBadgeTint,
                    fontWeight = FontWeight.SemiBold,
                )
            }
        },
    ) {
        if (uiState.sourceLatencies.isEmpty() && uiState.sourcesError == null) item {
            EmptyStateCard(title = "暂无数据", subtitle = "有可用数据后将在此显示")
        }
        items(
            items = uiState.sourceLatencies,
            key = { it.sourceId },
            contentType = { "latency_card" },
        ) { item ->
            SourceLatencyCard(item = item)
        }
    }
}

@Composable
private fun SourceLatencyCard(item: SourceLatencyItem) {
    val latencyColor = when {
        !item.isOnline -> AppThemeTokens.colors.redText
        item.latencyMs == null -> AppThemeTokens.colors.secondaryText
        item.latencyMs <= 60 -> AppThemeTokens.colors.greenText
        item.latencyMs <= 120 -> AppThemeTokens.colors.amberText
        else -> AppThemeTokens.colors.redText
    }

    FinancialCard(contentPadding = PaddingValues(12.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Row(
                modifier = Modifier.weight(1f),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                IconBadgeCircle(
                    icon = Icons.Rounded.Speed,
                    contentDescription = item.sourceName,
                    size = 36.dp,
                    containerColor = latencyColor.copy(alpha = 0.16f),
                    tintColor = latencyColor,
                )
                Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        Box(
                            modifier = Modifier
                                .size(8.dp)
                                .clip(CircleShape)
                                .background(if (item.isOnline) GoogleGreen else GoogleRed),
                        )
                        Text(
                            text = item.sourceName,
                            style = MaterialTheme.typography.titleMedium,
                            color = AppThemeTokens.colors.primaryText,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                    Text(
                        text = item.categoryLabel,
                        style = MaterialTheme.typography.bodySmall,
                        color = AppThemeTokens.colors.secondaryText,
                    )
                }
            }
            Spacer(modifier = Modifier.width(8.dp))
            PriceNumberText(
                text = item.latencyMs?.let { "$it ms" }.orEmpty(),
                fontSize = 18.sp,
                color = latencyColor,
            )
        }
        Spacer(modifier = Modifier.height(8.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            StatusCapsule(
                text = item.uptimeText,
                tone = if (item.isOnline) CapsuleTone.GREEN else CapsuleTone.RED,
            )
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                Icon(
                    imageVector = Icons.Rounded.Schedule,
                    contentDescription = null,
                    tint = AppThemeTokens.colors.secondaryText,
                    modifier = Modifier.size(13.dp),
                )
                Text(
                    text = item.checkedAtLabel,
                    style = MaterialTheme.typography.labelSmall,
                    color = AppThemeTokens.colors.secondaryText,
                )
            }
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun LifeDealsQuickScreen(
    viewModel: QuickTabViewModel,
    onBack: (() -> Unit)? = null,
) {
    val state by viewModel.lifeDeals.collectAsStateWithLifecycle()
    val context = LocalContext.current
    val clipboard = LocalClipboardManager.current
    var selectedSource by rememberSaveable { mutableStateOf<String?>(null) }
    val sources = remember(state.items) { state.items.map { it.source }.distinct().sorted() }
    val activeSource = selectedSource?.takeIf { it in sources }
    LaunchedEffect(sources, state.loading, state.error) {
        if (!state.loading && state.error == null && activeSource == null) selectedSource = null
    }
    val visibleDeals = remember(state.items, activeSource) {
        if (activeSource == null) state.items else state.items.filter { it.source == activeSource }
    }
    QuickTabScaffold(
        title = "生活优惠",
        subtitle = "点按或长按标题复制 · 活动以原站为准",
        badgeText = "共 ${visibleDeals.size} 项",
        onBack = onBack,
        trailingAction = {
            IconButton(enabled = !state.loading, onClick = viewModel::refreshLifeDeals) {
                Icon(Icons.Rounded.Refresh, contentDescription = "刷新生活优惠")
            }
        },
        errorMessage = state.error,
        onRetry = viewModel::refreshLifeDeals,
    ) {
        if (state.loading) {
            item { Text("正在加载生活优惠…", color = AppThemeTokens.colors.secondaryText) }
        } else if (state.items.isEmpty() && state.error == null) {
            item {
                EmptyStateCard(
                    title = "暂无生活优惠",
                    subtitle = if (viewModel.isDemo) "连接服务后可查看公开活动" else "稍后可点击右上角刷新",
                )
            }
        }
        if (sources.isNotEmpty()) {
            item(key = "life_sources") {
                LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    item(key = "all") {
                        ExpressiveFilterChip(
                            label = "全部", selected = activeSource == null, accent = Accent.BLUE,
                            onClick = { selectedSource = null }, testTag = "life_source_all",
                        )
                    }
                    items(sources, key = { "source:$it" }) { source ->
                        ExpressiveFilterChip(
                            label = source, selected = source == activeSource, accent = Accent.BLUE,
                            onClick = { selectedSource = source }, testTag = "life_source_$source",
                        )
                    }
                }
            }
        }
        items(visibleDeals, key = { "life:${it.id}" }) { deal ->
            FinancialCard(contentPadding = PaddingValues(14.dp)) {
                Text(
                    text = listOfNotNull(deal.source, deal.publishedAt).joinToString(" · "),
                    style = MaterialTheme.typography.labelMedium,
                    color = AppThemeTokens.colors.secondaryText,
                )
                Spacer(Modifier.height(6.dp))
                val copyTitle: () -> Unit = {
                    clipboard.setText(AnnotatedString(deal.title))
                    if (Build.VERSION.SDK_INT < 33) {
                        Toast.makeText(context, "已复制标题", Toast.LENGTH_SHORT).show()
                    }
                }
                Row(
                    modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
                        .testTag("life_copy_${deal.id}")
                        .combinedClickable(
                            onClickLabel = "复制标题", onClick = copyTitle,
                            onLongClickLabel = "复制标题", onLongClick = copyTitle,
                        ),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    Text(
                        text = deal.title, modifier = Modifier.weight(1f),
                        style = MaterialTheme.typography.titleMedium, color = AppThemeTokens.colors.primaryText,
                    )
                    Icon(
                        imageVector = Icons.Rounded.ContentCopy, contentDescription = null,
                        tint = AppThemeTokens.colors.secondaryText, modifier = Modifier.size(18.dp),
                    )
                }
                SourceLink(deal.sourceUrl)
            }
        }
    }
}

@Composable
private fun SourceLink(url: String) {
    val handler = LocalUriHandler.current
    val host = remember(url) { runCatching { URI(url) }.getOrNull() }
        ?.takeIf { it.scheme == "https" && it.rawUserInfo == null }?.host ?: return
    var failed by remember(url) { androidx.compose.runtime.mutableStateOf(false) }
    TextButton(onClick = {
        failed = try {
            handler.openUri(url)
            false
        } catch (_: IllegalArgumentException) {
            true
        } catch (_: SecurityException) {
            true
        }
    }) {
        Text(if (failed) "无法打开原站 · $host" else "查看原站 · $host")
    }
}
