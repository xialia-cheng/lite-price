package com.example.ui.screens.compare

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Star
import androidx.compose.material.icons.rounded.StarBorder
import androidx.compose.material.icons.rounded.WarningAmber
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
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
import com.example.data.model.OfferSummary
import com.example.data.model.RiskLevel
import com.example.data.model.isNear30dLow
import com.example.data.model.isNonStandardOrRisky
import com.example.ui.components.BrandBadge
import com.example.ui.components.GoogleGreen
import com.example.ui.components.GoogleRed
import com.example.ui.components.GoogleYellow
import com.example.ui.components.PriceNumberText
import com.example.ui.components.solidCard
import com.example.ui.theme.AppThemeTokens
import java.util.Locale

private val CardShape = RoundedCornerShape(14.dp)
private val TagShape = RoundedCornerShape(6.dp)

/**
 * 165Hz PriceCardItem preserving every offer business field:
 * - Brand icon, title, independent favorite Star IconButton, spec/delivery & low-price/carpool tags,
 *   total price, daily equivalent price, in-stock channel count, median price, 30d low, verified time.
 * - Press animation keeps State<Float> and reads .value strictly inside lambda graphicsLayer { ... },
 *   with clickable(interactionSource = interactionSource, indication = null).
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun PriceCardItem(
    offer: OfferSummary,
    onClick: () -> Unit,
    onToggleFavorite: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val interactionSource = remember { MutableInteractionSource() }
    val isPressed by interactionSource.collectIsPressedAsState()
    val scaleState = animateFloatAsState(
        targetValue = if (isPressed) 0.972f else 1f,
        animationSpec = spring(
            dampingRatio = 0.65f,
            stiffness = 500f,
        ),
        label = "priceCardPressScale",
    )

    Column(
        modifier = modifier
            .fillMaxWidth()
            .graphicsLayer {
                val s = scaleState.value
                scaleX = s
                scaleY = s
            }
            .solidCard(CardShape)
            .testTag("offer_card_${offer.spuId}")
            .clickable(
                interactionSource = interactionSource,
                indication = null,
                onClick = onClick,
            )
            .padding(12.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.Top,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Row(
                modifier = Modifier.weight(1f),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalAlignment = Alignment.Top,
            ) {
                BrandBadge(offer.title)

                Column(
                    modifier = Modifier.weight(1f),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    // Product Title + Independent Star IconButton
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = offer.title,
                            style = MaterialTheme.typography.titleMedium.copy(
                                fontSize = 15.sp,
                                lineHeight = 20.sp,
                            ),
                            fontWeight = FontWeight.SemiBold,
                            color = AppThemeTokens.colors.primaryText,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f, fill = false),
                        )
                        IconButton(
                            onClick = onToggleFavorite,
                            modifier = Modifier
                                .size(44.dp)
                                .testTag("offer_star_${offer.spuId}"),
                        ) {
                            Icon(
                                imageVector = if (offer.isFavorite) Icons.Rounded.Star else Icons.Rounded.StarBorder,
                                contentDescription = if (offer.isFavorite) "取消收藏" else "加入收藏",
                                tint = if (offer.isFavorite) GoogleYellow else AppThemeTokens.colors.secondaryText,
                                modifier = Modifier.size(18.dp),
                            )
                        }
                    }
                }
            }

            Spacer(modifier = Modifier.width(8.dp))

            // Right Total Price + Daily Equivalent Price
            Column(horizontalAlignment = Alignment.End) {
                PriceNumberText(
                    text = if (offer.hasCurrentPrice) String.format(Locale.US, "¥%.2f", offer.lowestInStockPrice) else "—",
                    fontSize = 21.sp,
                    color = AppThemeTokens.colors.primaryText,
                )
                Spacer(modifier = Modifier.height(2.dp))
                PriceNumberText(
                    text = if (offer.hasDailyPrice) String.format(Locale.US, "日均 ¥%.2f", offer.dailyEquivalentPrice) else "日均 —",
                    fontSize = 12.sp,
                    color = AppThemeTokens.colors.secondaryText,
                    boldWeight = FontWeight.Medium,
                )
            }
        }

        Spacer(Modifier.height(6.dp))
        FlowRow(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            val specBg = when {
                offer.specBadge.contains("短质保") -> GoogleRed.copy(alpha = 0.18f)
                offer.isNonStandardOrRisky -> GoogleYellow.copy(alpha = 0.18f)
                else -> AppThemeTokens.colors.neutralBg
            }
            val specFg = when {
                offer.specBadge.contains("短质保") -> AppThemeTokens.colors.redText
                offer.isNonStandardOrRisky -> AppThemeTokens.colors.amberText
                else -> AppThemeTokens.colors.secondaryText
            }
            CardTagBadge(
                text = offer.specBadge,
                backgroundColor = specBg,
                contentColor = specFg,
            )

            if (offer.hasCurrentPrice) {
                offer.quoteLabel?.let { label ->
                    CardTagBadge(
                        text = label,
                        backgroundColor = AppThemeTokens.colors.iconBadgeBg,
                        contentColor = AppThemeTokens.colors.iconBadgeTint,
                    )
                }
                offer.deliveryType
                    ?.takeIf { delivery ->
                        delivery.isNotBlank() &&
                            !(delivery == "待核验" && (offer.quoteLabel == "官方基准" || offer.specBadge.contains("待核验")))
                    }
                    ?.let { delivery ->
                        CardTagBadge(
                            text = delivery,
                            backgroundColor = AppThemeTokens.colors.neutralBg,
                            contentColor = AppThemeTokens.colors.secondaryText,
                        )
                    }
            }
            val warningLabel = when {
                !offer.isNonStandardOrRisky -> null
                offer.riskLevel == RiskLevel.HIGH -> "高风险"
                offer.referenceOnly && offer.specBadge.contains("公开参考") -> null
                offer.referenceOnly -> "参考报价"
                else -> "非标/中风险"
            }
            if (warningLabel != null) {
                CardTagBadge(
                    text = warningLabel,
                    backgroundColor = GoogleRed.copy(alpha = 0.18f),
                    contentColor = AppThemeTokens.colors.redText,
                    leadingIcon = Icons.Rounded.WarningAmber,
                )
            } else if (!offer.isNonStandardOrRisky && offer.isNear30dLow) {
                CardTagBadge(
                    text = "接近30天低价",
                    backgroundColor = GoogleGreen.copy(alpha = 0.18f),
                    contentColor = AppThemeTokens.colors.greenText,
                )
            }
        }
        Spacer(Modifier.height(8.dp))

        // Bottom Metadata Strip: Channels · Median · 30d Low · Verified Time
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(12.dp))
                .background(AppThemeTokens.colors.segmentSurface)
                .padding(horizontal = 11.dp, vertical = 8.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = if (!offer.hasCurrentPrice) "不参与最低价推荐" else {
                    val low = offer.history30dLowPrice?.let { String.format(Locale.US, "¥%.2f", it) } ?: "—"
                    String.format(Locale.US, "在售 %d 渠道 · 中位 ¥%.2f · 30天低 %s",
                        offer.inStockChannelCount, offer.medianPrice, low)
                },
                style = MaterialTheme.typography.labelSmall,
                color = AppThemeTokens.colors.secondaryText,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f),
            )
            Spacer(modifier = Modifier.width(8.dp))
            Text(
                text = if (offer.hasCurrentPrice) "${verifiedAge(offer.verifiedMinutesAgo.toLong())}核验" else "仅观察",
                style = MaterialTheme.typography.labelSmall,
                color = AppThemeTokens.colors.greenText,
                maxLines = 1,
            )
        }
        offer.attribution?.let(::compactAttribution)?.takeIf { it.isNotBlank() }?.let { sourceSummary ->
            Spacer(Modifier.height(8.dp))
            Text(
                text = sourceSummary,
                modifier = Modifier.padding(horizontal = 2.dp),
                style = MaterialTheme.typography.labelSmall,
                color = AppThemeTokens.colors.secondaryText,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

@Composable
private fun CardTagBadge(
    text: String,
    backgroundColor: Color,
    contentColor: Color,
    leadingIcon: ImageVector? = null,
) {
    Row(
        modifier = Modifier
            .clip(TagShape)
            .background(backgroundColor)
            .padding(horizontal = 8.dp, vertical = 3.5.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(3.dp),
    ) {
        if (leadingIcon != null) {
            Icon(
                imageVector = leadingIcon,
                contentDescription = null,
                tint = contentColor,
                modifier = Modifier.size(12.dp),
            )
        }
        Text(
            text = text,
            style = MaterialTheme.typography.labelSmall,
            fontSize = 11.sp,
            color = contentColor,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

private val ATTRIBUTION_SOURCE_SEP = Regex("""\([A-Za-z0-9._-]+\)(\s*·\s*)""")
private val ATTRIBUTION_HOST_SUFFIX = Regex("""\s*\(([A-Za-z0-9.-]+)\)\s*$""")
private val ATTRIBUTION_EMAIL_PARENS = Regex("""[（(][^）)]*@[^）)]*[）)]""")
private val ATTRIBUTION_EMAIL = Regex("""\b[\w.%+-]+@[\w.-]+\.[A-Za-z]{2,}\b""")
private val ATTRIBUTION_URL = Regex("""https?://\S+""")
private val ATTRIBUTION_LICENSE = Regex("""(?i)\b(?:CC\s*BY|MIT|Apache|GPL|BSD)\b""")

private fun splitAttributionSources(text: String): List<String> {
    val parts = mutableListOf<String>()
    var start = 0
    for (match in ATTRIBUTION_SOURCE_SEP.findAll(text)) {
        val sep = match.groups[1] ?: continue
        parts.add(text.substring(start, sep.range.first))
        start = sep.range.last + 1
    }
    parts.add(text.substring(start))
    return parts
}

internal fun compactAttribution(raw: String): String {
    val trimmed = raw.trim()
    if (trimmed.isEmpty()) return ""
    val sources = splitAttributionSources(trimmed).mapNotNull { entry ->
        val entryTrimmed = entry.trim()
        if (entryTrimmed.isEmpty()) return@mapNotNull null
        val hostMatch = ATTRIBUTION_HOST_SUFFIX.find(entryTrimmed)
        val host = hostMatch?.groupValues?.get(1)
        val body = (hostMatch?.let { entryTrimmed.substring(0, it.range.first) } ?: entryTrimmed).trim()
        val cleanParts = body.split("·").mapNotNull { part ->
            val cleaned = part
                .replace(ATTRIBUTION_EMAIL_PARENS, "")
                .replace(ATTRIBUTION_EMAIL, "")
                .replace(ATTRIBUTION_URL, "")
                .trim()
                .trim('·', '，', ',')
                .trim()
            if (cleaned.isEmpty() || ATTRIBUTION_LICENSE.containsMatchIn(cleaned)) null else cleaned
        }
        Triple(host, cleanParts, entryTrimmed)
    }
    if (sources.isEmpty()) return trimmed
    if (sources.size == 1) {
        val (host, cleanParts, fallback) = sources.single()
        return when {
            cleanParts.isEmpty() -> host ?: fallback
            cleanParts.size == 1 && host != null && !cleanParts[0].contains(host, ignoreCase = true) ->
                "${cleanParts[0]} ($host)"
            else -> cleanParts.joinToString(" · ")
        }
    }
    return sources
        .mapNotNull { (host, cleanParts, _) -> cleanParts.firstOrNull() ?: host }
        .distinct()
        .joinToString(" · ")
}

internal fun verifiedAge(minutes: Long): String = when {
    minutes <= 0 -> "刚刚"
    minutes >= 1440 -> "${minutes / 1440}天前"
    minutes >= 60 -> "${minutes / 60}小时前"
    else -> "${minutes.coerceAtLeast(0)}分钟前"
}
