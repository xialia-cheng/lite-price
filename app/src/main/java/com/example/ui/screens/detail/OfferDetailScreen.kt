@file:OptIn(ExperimentalMaterial3Api::class)

package com.example.ui.screens.detail

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.ArrowBack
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
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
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
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.data.model.OfferDetail
import com.example.data.model.QuoteItem
import com.example.data.model.StockStatus
import com.example.ui.components.CapsuleTone
import com.example.ui.components.ElectricBluePillButton
import com.example.ui.components.ErrorRetryCard
import com.example.ui.components.FinancialCard
import com.example.ui.components.IconBadgeCircle
import com.example.ui.components.LiquidGlassBackdrop
import com.example.ui.components.PriceNumberText
import com.example.ui.components.StatusCapsule
import com.example.ui.theme.AppThemeTokens
import com.example.viewmodel.OfferDetailViewModel
import kotlinx.coroutines.launch
import java.util.Locale

@Composable
fun OfferDetailScreen(
    viewModel: OfferDetailViewModel,
    onBack: () -> Unit,
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val tokens = AppThemeTokens.colors
    val uriHandler = LocalUriHandler.current
    val snackbarHostState = remember { SnackbarHostState() }
    val coroutineScope = rememberCoroutineScope()

    fun openExternalSafe(url: String, label: String) {
        try {
            uriHandler.openUri(url)
        } catch (_: Throwable) {
            coroutineScope.launch {
                snackbarHostState.showSnackbar("已尝试打开「$label」原站链接：$url")
            }
        }
    }

    Scaffold(
        containerColor = Color.Transparent,
        snackbarHost = {
            SnackbarHost(
                hostState = snackbarHostState,
                modifier = Modifier
                    .navigationBarsPadding()
                    .padding(bottom = 86.dp),
            )
        },
    ) { _ ->
        LiquidGlassBackdrop {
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
                                .clip(CircleShape)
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
                                .clip(CircleShape)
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
                                onOpenChannel = ::openExternalSafe,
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
    onOpenChannel: (String, String) -> Unit,
) {
    val tokens = AppThemeTokens.colors
    val sortedQuotes = remember(detail.quotes) {
        detail.quotes.sortedWith(
            compareBy<QuoteItem> { it.stockStatus != StockStatus.IN_STOCK }
                .thenBy { it.totalPrice },
        )
    }
    val lowestInStockQuote = remember(sortedQuotes) {
        sortedQuotes.firstOrNull { it.stockStatus == StockStatus.IN_STOCK }
    }
    var highRiskExpanded by rememberSaveable(detail.summary.spuId) { mutableStateOf(false) }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 6.dp, bottom = 112.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        // Hero 60.sp Price Focus + Full-width Electric Blue CTA
        item(key = "hero_price") {
            FinancialCard(
                liquidGlass = true,
                contentPadding = PaddingValues(20.dp),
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
                        StatusCapsule(
                            text = "${detail.summary.verifiedMinutesAgo}分钟前核验",
                            tone = CapsuleTone.GREEN,
                            leadingIcon = Icons.Rounded.Verified,
                        )
                    }

                    Spacer(modifier = Modifier.height(14.dp))

                    Text(
                        text = "当前有货最低到手价",
                        style = MaterialTheme.typography.labelLarge,
                        color = tokens.secondaryText,
                    )

                    Spacer(modifier = Modifier.height(4.dp))

                    PriceNumberText(
                        text = String.format(Locale.US, "¥%.2f", detail.summary.lowestInStockPrice),
                        fontSize = 60.sp,
                        color = tokens.primaryText,
                        style = MaterialTheme.typography.displayLarge,
                    )

                    Spacer(modifier = Modifier.height(4.dp))

                    PriceNumberText(
                        text = String.format(
                            Locale.US,
                            "折合日价 ¥%.2f / 天 · 质保 %d 天",
                            detail.summary.dailyEquivalentPrice,
                            detail.summary.warrantyDays,
                        ),
                        fontSize = 14.sp,
                        color = tokens.secondaryText,
                        boldWeight = FontWeight.Medium,
                    )

                    Spacer(modifier = Modifier.height(18.dp))

                    ElectricBluePillButton(
                        text = if (lowestInStockQuote != null) {
                            "直达最低价渠道"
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

        // Three-Column Multi-Metric Price Board
        item(key = "three_metric_board") {
            FinancialCard(contentPadding = PaddingValues(16.dp)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    MetricTile(
                        label = "有货最低",
                        value = String.format(Locale.US, "¥%.2f", detail.summary.lowestInStockPrice),
                        highlight = true,
                        modifier = Modifier.weight(1f),
                    )
                    MetricTile(
                        label = "当前中位",
                        value = String.format(Locale.US, "¥%.2f", detail.summary.medianPrice),
                        highlight = false,
                        modifier = Modifier.weight(1f),
                    )
                    MetricTile(
                        label = "30天历史低",
                        value = String.format(Locale.US, "¥%.2f", detail.summary.history30dLowPrice),
                        highlight = false,
                        modifier = Modifier.weight(1f),
                    )
                }
                Spacer(modifier = Modifier.height(10.dp))
                Text(
                    text = "统计口径说明：仅统计有货、同规格、24h 内新鲜且非引流（≥0.1x 基准价）的合规渠道报价；合作/自营渠道不计入最低价与中位数。",
                    style = MaterialTheme.typography.bodySmall,
                    color = tokens.secondaryText,
                )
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
                    text = "共 ${sortedQuotes.size} 条",
                    style = MaterialTheme.typography.labelMedium,
                    color = tokens.secondaryText,
                )
            }
        }

        // Connected Vertical Dashed Timeline Quote Cards
        itemsIndexed(sortedQuotes, key = { _, q -> q.quoteId }) { index, quote ->
            QuoteTimelineRow(
                quote = quote,
                isLast = index == sortedQuotes.lastIndex,
                onOpen = { onOpenChannel(quote.sourceUrl, quote.channelName) },
            )
        }

        // Physical Isolation: Collapsed Gray High-Risk Credential Observation Bar at the Bottom
        item(key = "high_risk_credential_bar") {
            Spacer(modifier = Modifier.height(4.dp))
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(20.dp))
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

@Composable
private fun MetricTile(
    label: String,
    value: String,
    highlight: Boolean,
    modifier: Modifier = Modifier,
) {
    val tokens = AppThemeTokens.colors
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(16.dp))
            .background(if (highlight) tokens.iconBadgeBg else tokens.segmentSurface)
            .padding(horizontal = 10.dp, vertical = 12.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelSmall,
            color = if (highlight) tokens.iconBadgeTint else tokens.secondaryText,
            textAlign = TextAlign.Center,
            maxLines = 1,
        )
        PriceNumberText(
            text = value,
            fontSize = 17.sp,
            color = if (highlight) tokens.iconBadgeTint else tokens.primaryText,
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun QuoteTimelineRow(
    quote: QuoteItem,
    isLast: Boolean,
    onOpen: () -> Unit,
) {
    val tokens = AppThemeTokens.colors
    val isActionable = quote.stockStatus == StockStatus.IN_STOCK
    val dashColor = tokens.secondaryText.copy(alpha = 0.28f)

    val (statusLabel, statusTone) = when (quote.stockStatus) {
        StockStatus.IN_STOCK -> "有货" to CapsuleTone.GREEN
        StockStatus.OUT_OF_STOCK -> "缺货" to CapsuleTone.NEUTRAL
        StockStatus.STALE_14D_DOWNGRADED -> "14天未核对降级" to CapsuleTone.AMBER
        StockStatus.FETCH_FAILED -> "采集失败" to CapsuleTone.RED
    }

    Row(
        modifier = Modifier
            .fillMaxWidth()
            .height(IntrinsicSize.Min),
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        // Left 44.dp Circle Node + Dashed Vertical Connector Line
        Column(
            modifier = Modifier.fillMaxHeight(),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            IconBadgeCircle(
                icon = Icons.Rounded.Storefront,
                contentDescription = quote.channelName,
                size = 44.dp,
                containerColor = if (isActionable) tokens.iconBadgeBg else tokens.neutralBg,
                tintColor = if (isActionable) tokens.iconBadgeTint else tokens.neutralText,
            )
            if (!isLast) {
                Canvas(
                    modifier = Modifier
                        .width(2.dp)
                        .weight(1f)
                        .padding(vertical = 4.dp),
                ) {
                    drawLine(
                        color = dashColor,
                        start = Offset(size.width / 2f, 0f),
                        end = Offset(size.width / 2f, size.height),
                        strokeWidth = 2.dp.toPx(),
                        pathEffect = PathEffect.dashPathEffect(floatArrayOf(10f, 8f), 0f),
                    )
                }
            }
        }

        // Right Quote Details Card displaying all 6 Trust Fields explicitly
        FinancialCard(
            modifier = Modifier
                .weight(1f)
                .testTag("quote_card_${quote.quoteId}"),
            contentPadding = PaddingValues(14.dp),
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
                    Text(
                        text = quote.channelName,
                        style = MaterialTheme.typography.titleSmall,
                        color = tokens.primaryText,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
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
                StatusCapsule(text = "交付：${quote.deliveryType}", tone = CapsuleTone.NEUTRAL)
                StatusCapsule(
                    text = "质保 ${quote.warrantyDays} 天",
                    tone = CapsuleTone.NEUTRAL,
                    leadingIcon = Icons.Rounded.Shield,
                )
                if (quote.sponsored) {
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
                        text = "采集 ${quote.collectedAt} · 核验 ${quote.verifiedAt}",
                        style = MaterialTheme.typography.labelSmall,
                        color = tokens.secondaryText.copy(alpha = 0.85f),
                    )
                }

                Spacer(modifier = Modifier.width(8.dp))

                Surface(
                    shape = CircleShape,
                    color = if (isActionable) tokens.iconBadgeBg else tokens.neutralBg,
                    modifier = Modifier
                        .clip(CircleShape)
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
