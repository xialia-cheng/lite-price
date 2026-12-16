@file:OptIn(ExperimentalMaterial3Api::class)

package com.example.ui.screens.detail

import android.os.Build
import android.widget.Toast
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.ArrowBack
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material.icons.rounded.ExpandLess
import androidx.compose.material.icons.rounded.ExpandMore
import androidx.compose.material.icons.rounded.OpenInNew
import androidx.compose.material.icons.rounded.Shield
import androidx.compose.material.icons.rounded.Star
import androidx.compose.material.icons.rounded.StarBorder
import androidx.compose.material.icons.rounded.Storefront
import androidx.compose.material.icons.rounded.Verified
import androidx.compose.material.icons.rounded.WarningAmber
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.data.model.OfferDetail
import com.example.data.model.PriceHistorySeries
import com.example.data.model.QuoteItem
import com.example.data.model.RiskLevel
import com.example.data.model.StockStatus
import com.example.ui.components.CapsuleTone
import com.example.ui.components.ElectricBluePillButton
import com.example.ui.components.EmptyStateCard
import com.example.ui.components.ErrorRetryCard
import com.example.ui.components.ExpressiveFilterChip
import com.example.ui.components.FinancialCard
import com.example.ui.components.IconBadgeCircle
import com.example.ui.components.PriceAtlasChart
import com.example.ui.components.PriceNumberText
import com.example.ui.components.StatusCapsule
import com.example.ui.screens.compare.verifiedAge
import com.example.ui.components.ThemedGlassSnackbarHost
import com.example.ui.theme.Accent
import com.example.ui.theme.AppThemeTokens
import com.example.viewmodel.OfferDetailViewModel
import java.net.URI
import java.util.Locale
import kotlinx.coroutines.launch

@Composable
fun OfferDetailScreen(
    viewModel: OfferDetailViewModel,
    onBack: () -> Unit,
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val tokens = AppThemeTokens.colors
    val uriHandler = LocalUriHandler.current
    val clipboard = LocalClipboardManager.current
    val context = LocalContext.current
    val snackbarHostState = remember { SnackbarHostState() }
    val coroutineScope = rememberCoroutineScope()
    LaunchedEffect(uiState.snackbarMessage) {
        val message = uiState.snackbarMessage ?: return@LaunchedEffect
        snackbarHostState.showSnackbar(message)
        viewModel.clearSnackbar(message)
    }

    fun openExternalSafe(url: String, label: String) {
        if (!url.startsWith("https://")) return
        try {
            uriHandler.openUri(url)
        } catch (_: Throwable) {
            coroutineScope.launch {
                snackbarHostState.showSnackbar("已尝试打开「$label」原站链接：$url")
            }
        }
    }

    fun copyChannelSafe(quote: QuoteItem) {
        val copyText = formatQuoteCopyText(quote)
        clipboard.setText(AnnotatedString(copyText))
        val tip = if (copyText.contains("https://")) {
            "已复制「${quote.channelName}」渠道与链接"
        } else {
            "已复制渠道名「${quote.channelName}」"
        }
        if (Build.VERSION.SDK_INT < 33) {
            Toast.makeText(context, tip, Toast.LENGTH_SHORT).show()
        }
        coroutineScope.launch {
            snackbarHostState.showSnackbar(tip)
        }
    }

    Scaffold(
        containerColor = Color.Transparent,
        snackbarHost = {
            ThemedGlassSnackbarHost(
                hostState = snackbarHostState,
                modifier = Modifier
                    .navigationBarsPadding()
                    .padding(bottom = 86.dp),
            )
        },
    ) { _ ->
        Box(modifier = Modifier.fillMaxSize()) {
            Box(
                modifier = Modifier.fillMaxSize(),
                contentAlignment = Alignment.TopCenter,
            ) {
                Column(
                    modifier = Modifier
                        .widthIn(max = 680.dp)
                        .fillMaxSize()
                        .statusBarsPadding(),
                ) {
                    // Top bar: Back Arrow + Title + Favorite Star
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 16.dp, vertical = 10.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        IconButton(
                            onClick = onBack,
                            modifier = Modifier
                                .size(48.dp)
                                .clip(RoundedCornerShape(10.dp))
                                .background(tokens.cardSurface)
                                .testTag("detail_back_button"),
                        ) {
                            Icon(
                                imageVector = Icons.Rounded.ArrowBack,
                                contentDescription = "返回",
                                tint = tokens.primaryText,
                            )
                        }

                        Text(
                            text = uiState.detail?.summary?.title ?: "商品详情",
                            style = MaterialTheme.typography.titleLarge,
                            color = tokens.primaryText,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f),
                        )

                        val isFavorite = uiState.detail?.summary?.isFavorite == true
                        IconButton(
                            onClick = { viewModel.toggleFavorite() },
                            enabled = uiState.detail != null && !uiState.isTogglingFavorite,
                            modifier = Modifier
                                .size(48.dp)
                                .clip(RoundedCornerShape(10.dp))
                                .background(if (isFavorite) tokens.amberBg else tokens.cardSurface)
                                .testTag("detail_favorite_button"),
                        ) {
                            Icon(
                                imageVector = if (isFavorite) Icons.Rounded.Star else Icons.Rounded.StarBorder,
                                contentDescription = if (isFavorite) "取消收藏" else "收藏",
                                tint = if (isFavorite) tokens.amberText else tokens.secondaryText,
                            )
                        }
                    }

                    when {
                        uiState.errorMessage != null -> {
                            Box(modifier = Modifier.padding(16.dp)) {
                                ErrorRetryCard(
                                    message = uiState.errorMessage!!,
                                    onRetry = viewModel::loadDetail,
                                )
                            }
                        }

                        uiState.isLoading || uiState.detail == null -> {
                            Box(
                                modifier = Modifier.fillMaxSize(),
                                contentAlignment = Alignment.Center,
                            ) {
                                CircularProgressIndicator(color = tokens.brandPrimary)
                            }
                        }

                        else -> {
                            OfferDetailContent(
                                detail = uiState.detail!!,
                                history = uiState.history,
                                onOpenChannel = ::openExternalSafe,
                                onCopyChannel = ::copyChannelSafe,
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun OfferDetailContent(
    detail: OfferDetail,
    history: PriceHistorySeries?,
    onOpenChannel: (String, String) -> Unit,
    onCopyChannel: (QuoteItem) -> Unit,
) {
    val tokens = AppThemeTokens.colors
    val sortedQuotes = remember(detail.quotes) {
        detail.quotes.sortedWith(DetailQuoteOrder)
    }
    var selectedDelivery by rememberSaveable(detail.summary.spuId) { mutableStateOf("全部") }
    val filteredQuotes = remember(sortedQuotes, selectedDelivery) {
        filterDetailQuotes(sortedQuotes, selectedDelivery)
    }
    val lowestInStockQuote = sortedQuotes.firstOrNull { it.canRecommend }
        ?.takeIf { detail.summary.hasCurrentPrice && detail.summary.riskLevel != RiskLevel.HIGH }
    var attributionExpanded by remember(detail.summary.spuId) { mutableStateOf(false) }
    var highRiskExpanded by rememberSaveable(detail.summary.spuId) { mutableStateOf(detail.summary.riskLevel == RiskLevel.HIGH) }

    LazyColumn(
        modifier = Modifier.fillMaxSize().navigationBarsPadding(),
        contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 6.dp, bottom = 24.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        // Hero 60.sp Price Focus + Full-width Electric Blue CTA
        item(key = "hero_price") {
            FinancialCard(
                liquidGlass = true,
                contentPadding = PaddingValues(12.dp),
            ) {
                Column(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        StatusCapsule(
                            text = detail.summary.specBadge,
                            tone = if (detail.summary.isNonStandard) CapsuleTone.AMBER else CapsuleTone.BRAND,
                        )
                        if (detail.summary.hasCurrentPrice) StatusCapsule(
                            text = "${verifiedAge(detail.summary.verifiedMinutesAgo.toLong())}核验",
                            tone = if (detail.summary.referenceOnly) CapsuleTone.AMBER else CapsuleTone.GREEN,
                            leadingIcon = Icons.Rounded.Verified,
                        )
                    }

                    Spacer(modifier = Modifier.height(14.dp))

                    Text(
                        text = when {
                            !detail.summary.hasCurrentPrice -> "不参与最低价推荐"
                            detail.summary.referenceOnly -> "公开参考价，规格待核验"
                            else -> "当前有货最低到手价"
                        },
                        style = MaterialTheme.typography.labelLarge,
                        color = tokens.secondaryText,
                    )

                    Spacer(modifier = Modifier.height(4.dp))

                    PriceNumberText(
                        text = if (detail.summary.hasCurrentPrice) String.format(Locale.US, "¥%.2f", detail.summary.lowestInStockPrice) else "—",
                        fontSize = 60.sp,
                        color = tokens.primaryText,
                        style = MaterialTheme.typography.displayLarge,
                    )

                    Spacer(modifier = Modifier.height(4.dp))

                    PriceNumberText(
                        text = listOfNotNull(
                            if (detail.summary.hasDailyPrice) String.format(Locale.US, "折合日价 ¥%.2f / 天",
                                detail.summary.dailyEquivalentPrice) else null,
                            detail.summary.warrantyDays?.let { "质保 $it 天" },
                        ).joinToString(" · "),
                        fontSize = 14.sp,
                        color = tokens.secondaryText,
                        boldWeight = FontWeight.Medium,
                    )

                    if (detail.summary.attribution == null) {
                        Spacer(Modifier.height(18.dp))
                    }
                    detail.summary.attribution?.let { attribution ->
                        var clipped by remember(attribution) { mutableStateOf(false) }
                        Spacer(Modifier.height(14.dp))
                        Text(
                            text = attribution,
                            modifier = Modifier.fillMaxWidth().testTag("detail_attribution"),
                            style = MaterialTheme.typography.labelSmall,
                            color = tokens.secondaryText,
                            textAlign = TextAlign.Center,
                            maxLines = if (attributionExpanded) Int.MAX_VALUE else 2,
                            overflow = TextOverflow.Ellipsis,
                            onTextLayout = { clipped = it.hasVisualOverflow },
                        )
                        if (clipped || attributionExpanded) {
                            Text(
                                text = if (attributionExpanded) "收起 ▴" else "展开全部来源 ▾",
                                modifier = Modifier.fillMaxWidth()
                                    .clickable { attributionExpanded = !attributionExpanded }
                                    .padding(vertical = 6.dp),
                                style = MaterialTheme.typography.labelMedium,
                                color = tokens.brandPrimary,
                                textAlign = TextAlign.Center,
                            )
                        }
                        Spacer(Modifier.height(10.dp))
                    }
                    if (detail.summary.riskLevel != RiskLevel.HIGH) ElectricBluePillButton(
                        text = if (lowestInStockQuote != null) {
                            if (detail.summary.referenceOnly) "查看报价来源" else "直达最低价渠道"
                        } else {
                            "当前暂无有货渠道"
                        },
                        enabled = lowestInStockQuote != null,
                        leadingIcon = Icons.Rounded.OpenInNew,
                        onClick = {
                            lowestInStockQuote?.let {
                                onOpenChannel(it.sourceUrl, it.channelName)
                            }
                        },
                        modifier = Modifier.fillMaxWidth(),
                        testTag = "detail_lowest_cta_button",
                    )
                }
            }
        }

        history?.takeIf { detail.summary.riskLevel != RiskLevel.HIGH }?.let { series ->
            item(key = "price_history") {
                PriceAtlasChart(series, detail.summary.inStockChannelCount)
            }
        }

        // Section Header for Compliant Quote List
        item(key = "quotes_section_title") {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    text = "合规渠道报价（按到手价升序）",
                    style = MaterialTheme.typography.titleMedium,
                    color = tokens.primaryText,
                )
                Text(
                    text = "共 ${filteredQuotes.size} 条",
                    style = MaterialTheme.typography.labelMedium,
                    color = tokens.secondaryText,
                )
            }
        }

        item(key = "quotes_delivery_filter") {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                DETAIL_DELIVERY_FILTERS.forEach { option ->
                    ExpressiveFilterChip(
                        label = option,
                        selected = selectedDelivery == option,
                        accent = Accent.BLUE,
                        onClick = { selectedDelivery = option },
                        testTag = "detail_delivery_$option",
                    )
                }
            }
        }

        if (filteredQuotes.isEmpty() && sortedQuotes.isNotEmpty()) {
            item(key = "quotes_filtered_empty") {
                EmptyStateCard(
                    title = "暂无该交付方式报价",
                    subtitle = "点击下方按钮可重新查看全部 ${sortedQuotes.size} 条渠道报价",
                    actionLabel = "查看全部渠道",
                    onAction = { selectedDelivery = "全部" },
                )
            }
        } else {
            // Connected Vertical Dashed Timeline Quote Cards
            itemsIndexed(filteredQuotes, key = { _, q -> q.quoteId }) { index, quote ->
                QuoteTimelineRow(
                    quote = quote,
                    isLast = index == filteredQuotes.lastIndex,
                    onOpen = { onOpenChannel(quote.sourceUrl, quote.channelName) },
                    onCopy = { onCopyChannel(quote) },
                )
            }
        }

        // Physical Isolation: Collapsed Gray High-Risk Credential Observation Bar at the Bottom
        item(key = "high_risk_credential_bar") {
            Spacer(modifier = Modifier.height(4.dp))
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(14.dp))
                    .background(tokens.neutralBg)
                    .padding(16.dp),
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(12.dp))
                        .testTag("high_risk_observation_toggle")
                        .clickable { highRiskExpanded = !highRiskExpanded },
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    Icon(
                        imageVector = Icons.Rounded.WarningAmber,
                        contentDescription = null,
                        tint = tokens.neutralText,
                        modifier = Modifier.size(20.dp),
                    )
                    Text(
                        text = "高风险凭据类价格观察：成品号/共享账号/邮箱/令牌仅作行情参考，不进推荐位、不提供购买指引与跳转",
                        style = MaterialTheme.typography.bodySmall,
                        fontWeight = FontWeight.Medium,
                        color = tokens.neutralText,
                        modifier = Modifier.weight(1f),
                    )
                    Icon(
                        imageVector = if (highRiskExpanded) Icons.Rounded.ExpandLess else Icons.Rounded.ExpandMore,
                        contentDescription = if (highRiskExpanded) "收起高风险观察" else "展开高风险观察",
                        tint = tokens.neutralText,
                    )
                }

                // Pure plain-text range & notice ONLY — zero action buttons or links!
                AnimatedVisibility(visible = highRiskExpanded) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(top = 12.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        Text(
                            text = "观察区间（仅供参考，非推荐价格）：${detail.highRiskCredentialRange ?: "暂无异常低价凭据记录"}",
                            style = MaterialTheme.typography.labelLarge,
                            color = tokens.primaryText,
                        )
                        Text(
                            text = detail.highRiskCredentialNotice,
                            style = MaterialTheme.typography.bodySmall,
                            color = tokens.neutralText,
                        )
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class, ExperimentalFoundationApi::class)
@Composable
private fun QuoteTimelineRow(
    quote: QuoteItem,
    isLast: Boolean,
    onOpen: () -> Unit,
    onCopy: () -> Unit,
) {
    val tokens = AppThemeTokens.colors
    val isActionable = quote.canOpen
    val dashColor = tokens.secondaryText.copy(alpha = 0.28f)

    val (statusLabel, statusTone) = when (quote.stockStatus) {
        StockStatus.IN_STOCK -> "有货" to CapsuleTone.GREEN
        StockStatus.OUT_OF_STOCK -> "缺货" to CapsuleTone.NEUTRAL
        StockStatus.STALE_14D_DOWNGRADED -> "14天未核对降级" to CapsuleTone.AMBER
        StockStatus.FETCH_FAILED -> "采集失败" to CapsuleTone.RED
        StockStatus.UNKNOWN -> "库存未知" to CapsuleTone.NEUTRAL
        StockStatus.EXPIRED -> "已过期" to CapsuleTone.NEUTRAL
    }

    Row(
        modifier = Modifier.fillMaxWidth().drawBehind {
            if (!isLast && size.height > 44.dp.toPx()) {
                val x = if (layoutDirection == androidx.compose.ui.unit.LayoutDirection.Ltr) {
                    18.dp.toPx()
                } else {
                    size.width - 18.dp.toPx()
                }
                drawLine(
                    color = dashColor,
                    start = Offset(x, 40.dp.toPx()),
                    end = Offset(x, size.height - 4.dp.toPx()),
                    strokeWidth = 2.dp.toPx(),
                    pathEffect = QuoteTimelineDash,
                )
            }
        },
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        IconBadgeCircle(
            icon = Icons.Rounded.Storefront,
            contentDescription = quote.channelName,
            containerColor = if (isActionable) tokens.iconBadgeBg else tokens.neutralBg,
            tintColor = if (isActionable) tokens.iconBadgeTint else tokens.neutralText,
        )

        // Right Quote Details Card displaying all 6 Trust Fields explicitly
        FinancialCard(
            modifier = Modifier
                .weight(1f)
                .testTag("quote_card_${quote.quoteId}"),
            contentPadding = PaddingValues(12.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.Top,
            ) {
                Column(
                    modifier = Modifier.weight(1f),
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    Row(
                        modifier = Modifier
                            .clip(RoundedCornerShape(6.dp))
                            .testTag("quote_copy_${quote.quoteId}")
                            .combinedClickable(
                                onClickLabel = "复制渠道与链接",
                                onClick = onCopy,
                                onLongClickLabel = "复制渠道与链接",
                                onLongClick = onCopy,
                            )
                            .padding(vertical = 2.dp, horizontal = 2.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        Text(
                            text = quote.channelName,
                            style = MaterialTheme.typography.titleSmall,
                            color = tokens.primaryText,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f, fill = false),
                        )
                        Icon(
                            imageVector = Icons.Rounded.ContentCopy,
                            contentDescription = "复制渠道与链接",
                            tint = tokens.secondaryText,
                            modifier = Modifier.size(14.dp),
                        )
                    }
                    // Trust Field 1: Base price + fee breakdown
                    Text(
                        text = String.format(
                            Locale.US,
                            "基准 ¥%.2f · %s",
                            quote.basePrice,
                            quote.feeDescription,
                        ),
                        style = MaterialTheme.typography.bodySmall,
                        color = tokens.secondaryText,
                    )
                }

                Spacer(modifier = Modifier.width(8.dp))

                PriceNumberText(
                    text = String.format(Locale.US, "¥%.2f", quote.totalPrice),
                    fontSize = 20.sp,
                    color = if (isActionable) tokens.primaryText else tokens.neutralText,
                )
            }

            Spacer(modifier = Modifier.height(10.dp))

            // Trust Fields 2, 3, 4, 6: Delivery Type, Warranty, Stock Status, Sponsored/Self-Operated
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                StatusCapsule(text = statusLabel, tone = statusTone)
                quote.quoteLabel?.let { StatusCapsule(text = it, tone = CapsuleTone.BRAND) }
                StatusCapsule(text = "交付：${quote.deliveryType}", tone = CapsuleTone.NEUTRAL)
                StatusCapsule(
                    text = quote.warrantyDays?.let { "质保 $it 天" } ?: "质保未知",
                    tone = CapsuleTone.NEUTRAL,
                    leadingIcon = Icons.Rounded.Shield,
                )
                if (quote.degraded || !quote.comparable) {
                    StatusCapsule(text = "信息待核验", tone = CapsuleTone.AMBER)
                } else if (quote.sponsored) {
                    StatusCapsule(text = "合作渠道", tone = CapsuleTone.AMBER)
                } else if (quote.selfOperated) {
                    StatusCapsule(text = "自营渠道", tone = CapsuleTone.BRAND)
                } else {
                    StatusCapsule(text = "中立核验", tone = CapsuleTone.GREEN)
                }
            }

            Spacer(modifier = Modifier.height(10.dp))

            // Trust Field 5: Source Platform + Collected Time + Verified Time + External Jump Button
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(
                    modifier = Modifier.weight(1f),
                    verticalArrangement = Arrangement.spacedBy(2.dp),
                ) {
                    Text(
                        text = "来源：${quote.sourcePlatform}",
                        style = MaterialTheme.typography.labelSmall,
                        color = tokens.secondaryText,
                    )
                    Text(
                        text = quote.verifiedMinutesAgo?.let {
                            "${verifiedAge(it.toLong())}核验 · 采集 ${quote.collectedAt}"
                        } ?: "采集 ${quote.collectedAt} · 核验 ${quote.verifiedAt}",
                        style = MaterialTheme.typography.labelSmall,
                        color = tokens.secondaryText.copy(alpha = 0.85f),
                    )
                }

                Spacer(modifier = Modifier.width(8.dp))

                Surface(
                    shape = RoundedCornerShape(10.dp),
                    color = if (isActionable) tokens.iconBadgeBg else tokens.neutralBg,
                    modifier = Modifier
                        .clip(RoundedCornerShape(10.dp))
                        .testTag("quote_open_${quote.quoteId}")
                        .clickable(enabled = isActionable, onClick = onOpen),
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 9.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.OpenInNew,
                            contentDescription = "跳转原站",
                            tint = if (isActionable) tokens.iconBadgeTint else tokens.neutralText,
                            modifier = Modifier.size(15.dp),
                        )
                        Text(
                            text = if (isActionable) "跳转原站" else "暂不可用",
                            style = MaterialTheme.typography.labelMedium,
                            color = if (isActionable) tokens.iconBadgeTint else tokens.neutralText,
                            fontWeight = FontWeight.SemiBold,
                        )
                    }
                }
            }
        }
    }
}

private val QuoteTimelineDash by lazy { PathEffect.dashPathEffect(floatArrayOf(10f, 8f)) }
private val DETAIL_DELIVERY_FILTERS = listOf("全部", "直充", "卡密")

internal fun filterDetailQuotes(quotes: List<QuoteItem>, deliveryFilter: String): List<QuoteItem> = when (deliveryFilter) {
    "直充" -> quotes.filter { it.deliveryType.contains("直充") }
    "卡密" -> quotes.filter { it.deliveryType.contains("卡密") }
    else -> quotes
}

internal fun formatQuoteCopyText(quote: QuoteItem): String {
    val safeUrl = quote.sourceUrl.trim().takeIf { url ->
        runCatching {
            val uri = URI(url)
            uri.scheme == "https" && !uri.host.isNullOrBlank() && uri.rawUserInfo == null
        }.getOrDefault(false)
    }
    return if (safeUrl != null) "${quote.channelName} $safeUrl" else quote.channelName
}

internal val DetailQuoteOrder = compareBy<QuoteItem> { !it.canRecommend }
    .thenBy { it.stockStatus != StockStatus.IN_STOCK }
    .thenBy { it.totalPrice }
    .thenBy { it.degraded }
