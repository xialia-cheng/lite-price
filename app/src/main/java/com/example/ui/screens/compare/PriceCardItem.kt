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
import androidx.compose.ui.text.style.LineBreak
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

private val statusWords = listOf("待核验", "公开参考", "短质保", "拼车", "风险", "非标")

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
            verticalAlignment = Alignment.CenterVertically,
        ) {
            BrandBadge(offer.title, category = offer.category)
            Spacer(Modifier.width(8.dp))
            Text(
                text = offer.title,
                style = MaterialTheme.typography.titleMedium.copy(
                    fontSize = 15.sp,
                    lineHeight = 20.sp,
                    letterSpacing = 0.sp,
                    lineBreak = LineBreak.Heading,
                ),
                fontWeight = FontWeight.SemiBold,
                color = AppThemeTokens.colors.primaryText,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f),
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

            Column(horizontalAlignment = Alignment.End) {
                PriceNumberText(
                    text = if (offer.hasCurrentPrice) String.format(Locale.US, "¥%.2f", offer.lowestInStockPrice) else "—",
                    fontSize = 20.sp,
                    color = AppThemeTokens.colors.primaryText,
                )
                if (offer.hasDailyPrice) {
                    Spacer(Modifier.height(2.dp))
                    PriceNumberText(
                        text = String.format(Locale.US, "日均 ¥%.2f", offer.dailyEquivalentPrice),
                        fontSize = 12.sp,
                        color = AppThemeTokens.colors.secondaryText,
                        boldWeight = FontWeight.Medium,
                    )
                }
            }
        }

        OfferBadges(offer)
        Spacer(Modifier.height(8.dp))

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(12.dp))
                .background(AppThemeTokens.colors.segmentSurface)
                .padding(horizontal = 11.dp, vertical = 8.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            OfferStats(offer, Modifier.weight(1f))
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

// Keep the amount on the same line as its label when a narrow card needs two rows.
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun OfferStats(offer: OfferSummary, modifier: Modifier) {
    val stats = when {
        !offer.hasCurrentPrice -> listOf("不参与最低价推荐")
        offer.inStockChannelCount <= 1 -> listOf(if (offer.quoteLabel == "官方基准") "官方基准" else "1 渠道在售")
        else -> {
            val low = offer.history30dLowPrice?.let { String.format(Locale.US, "¥%.2f", it) } ?: "—"
            listOf(
                "在售 ${offer.inStockChannelCount} 渠道",
                String.format(Locale.US, "中位 ¥%.2f", offer.medianPrice),
                "30天低 $low",
            )
        }
    }
    FlowRow(
        modifier = modifier,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalArrangement = Arrangement.spacedBy(2.dp),
    ) {
        stats.forEach { stat ->
            Text(
                text = stat,
                style = MaterialTheme.typography.labelSmall,
                color = AppThemeTokens.colors.secondaryText,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun OfferBadges(offer: OfferSummary) {
    val label = offer.quoteLabel?.takeIf { offer.hasCurrentPrice && it.isNotBlank() }
    val delivery = offer.deliveryType?.takeIf {
        offer.hasCurrentPrice && it.isNotBlank() &&
            !(it == "待核验" && (label == "官方基准" || offer.specBadge.contains("待核验")))
    }
    val redundantCategory = offer.specBadge == offer.category &&
        (label != null || delivery != null) && statusWords.none(offer.specBadge::contains)
    val showSpec = offer.specBadge.isNotBlank() && !redundantCategory
    // A single official channel is already identified by the summary strip.
    val badge = label?.takeUnless { it == "官方基准" && offer.inStockChannelCount <= 1 }
    val warning = when {
        !offer.isNonStandardOrRisky -> null
        offer.riskLevel == RiskLevel.HIGH -> "高风险"
        offer.referenceOnly && offer.specBadge.contains("公开参考") -> null
        offer.referenceOnly -> "参考报价"
        else -> "非标/中风险"
    }
    if (!showSpec && badge == null && delivery == null && warning == null && !offer.isNear30dLow) return

    val colors = AppThemeTokens.colors
    Spacer(Modifier.height(6.dp))
    FlowRow(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        if (showSpec) {
            val (background, foreground) = when {
                offer.specBadge.contains("短质保") -> GoogleRed.copy(alpha = 0.18f) to colors.redText
                offer.isNonStandardOrRisky -> GoogleYellow.copy(alpha = 0.18f) to colors.amberText
                else -> colors.neutralBg to colors.secondaryText
            }
            CardTagBadge(offer.specBadge, background, foreground)
        }
        if (badge != null) CardTagBadge(badge, colors.iconBadgeBg, colors.iconBadgeTint)
        if (delivery != null && !(showSpec && delivery in offer.specBadge.split('·'))) {
            CardTagBadge(delivery, colors.neutralBg, colors.secondaryText)
        }
        if (warning != null) {
            CardTagBadge(warning, GoogleRed.copy(alpha = 0.18f), colors.redText, Icons.Rounded.WarningAmber)
        } else if (offer.isNear30dLow) {
            CardTagBadge("接近30天低价", GoogleGreen.copy(alpha = 0.18f), colors.greenText)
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
