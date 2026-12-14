package com.example.ui.screens.compare

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.Cloud
import androidx.compose.material.icons.rounded.Star
import androidx.compose.material.icons.rounded.StarBorder
import androidx.compose.material.icons.rounded.Subscriptions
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
import com.example.ui.components.GoogleBlue
import com.example.ui.components.GoogleGreen
import com.example.ui.components.GoogleRed
import com.example.ui.components.GoogleYellow
import com.example.ui.components.PriceNumberText
import com.example.ui.components.glassBorder
import java.util.Locale

private val CardShape24 = RoundedCornerShape(24.dp)
private val CardDarkSurface = Color(0xFF161A22).copy(alpha = 0.80f)
private val CardMetaStripBg = Color.White.copy(alpha = 0.05f)
private val TagPillShape = RoundedCornerShape(percent = 50)

/**
 * 165Hz PriceCardItem preserving every offer business field:
 * - Brand icon, title, independent favorite Star IconButton, spec/delivery & low-price/carpool tags,
 *   total price, daily equivalent price, in-stock channel count, median price, 30d low, verified time.
 * - Uses semi-transparent dark card surface (#161A22 alpha 0.80f) + Modifier.glassBorder(24.dp).
 * - Press animation keeps State<Float> and reads .value strictly inside lambda graphicsLayer { ... },
 *   with clickable(interactionSource = interactionSource, indication = null).
 */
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

    val (brandIcon, brandBg, brandTint) = remember(offer.category) {
        when (offer.category) {
            "AI订阅" -> Triple(Icons.Rounded.AutoAwesome, GoogleBlue.copy(alpha = 0.16f), Color(0xFF8AB4F8))
            "网盘会员" -> Triple(Icons.Rounded.Cloud, GoogleGreen.copy(alpha = 0.16f), Color(0xFF81C995))
            else -> Triple(Icons.Rounded.Subscriptions, GoogleYellow.copy(alpha = 0.16f), Color(0xFFFDE293))
        }
    }

    val isCarpoolOrShort = offer.isNonStandard ||
        offer.specBadge.contains("拼车") ||
        offer.specBadge.contains("短质保") ||
        offer.riskLevel == RiskLevel.MEDIUM

    val isNear30dLow = !isCarpoolOrShort && offer.lowestInStockPrice <= offer.history30dLowPrice * 1.05

    Column(
        modifier = modifier
            .fillMaxWidth()
            .graphicsLayer {
                val s = scaleState.value
                scaleX = s
                scaleY = s
            }
            .clip(CardShape24)
            .background(CardDarkSurface)
            .glassBorder(cornerRadius = 24.dp)
            .testTag("offer_card_${offer.spuId}")
            .clickable(
                interactionSource = interactionSource,
                indication = null,
                onClick = onClick,
            )
            .padding(16.dp),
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
                // Brand icon badge
                Box(
                    modifier = Modifier
                        .size(42.dp)
                        .clip(CircleShape)
                        .background(brandBg),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(
                        imageVector = brandIcon,
                        contentDescription = offer.category,
                        tint = brandTint,
                        modifier = Modifier.size(21.dp),
                    )
                }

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
                            color = Color(0xFFF1F4FA),
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f, fill = false),
                        )
                        IconButton(
                            onClick = onToggleFavorite,
                            modifier = Modifier
                                .size(30.dp)
                                .testTag("offer_star_${offer.spuId}"),
                        ) {
                            Icon(
                                imageVector = if (offer.isFavorite) Icons.Rounded.Star else Icons.Rounded.StarBorder,
                                contentDescription = if (offer.isFavorite) "取消收藏" else "加入收藏",
                                tint = if (offer.isFavorite) GoogleYellow else Color(0xFF7D869B),
                                modifier = Modifier.size(18.dp),
                            )
                        }
                    }

                    // Delivery / Spec / Risk / Low-Price Tags
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        val specBg = when {
                            offer.specBadge.contains("短质保") -> GoogleRed.copy(alpha = 0.18f)
                            isCarpoolOrShort -> GoogleYellow.copy(alpha = 0.18f)
                            else -> Color.White.copy(alpha = 0.08f)
                        }
                        val specFg = when {
                            offer.specBadge.contains("短质保") -> Color(0xFFF28B82)
                            isCarpoolOrShort -> Color(0xFFFDD663)
                            else -> Color(0xFFC5CCDC)
                        }
                        CardTagBadge(
                            text = offer.specBadge,
                            backgroundColor = specBg,
                            contentColor = specFg,
                        )

                        if (isCarpoolOrShort) {
                            CardTagBadge(
                                text = "非标/中风险",
                                backgroundColor = GoogleRed.copy(alpha = 0.18f),
                                contentColor = Color(0xFFF28B82),
                                leadingIcon = Icons.Rounded.WarningAmber,
                            )
                        } else if (isNear30dLow) {
                            CardTagBadge(
                                text = "接近30天低价",
                                backgroundColor = GoogleGreen.copy(alpha = 0.18f),
                                contentColor = Color(0xFF81C995),
                            )
                        }
                    }
                }
            }

            Spacer(modifier = Modifier.width(8.dp))

            // Right Total Price + Daily Equivalent Price
            Column(horizontalAlignment = Alignment.End) {
                PriceNumberText(
                    text = String.format(Locale.US, "¥%.2f", offer.lowestInStockPrice),
                    fontSize = 21.sp,
                    color = Color(0xFFF7F9FC),
                )
                Spacer(modifier = Modifier.height(2.dp))
                PriceNumberText(
                    text = String.format(Locale.US, "日均 ¥%.2f", offer.dailyEquivalentPrice),
                    fontSize = 12.sp,
                    color = Color(0xFF9EA6B8),
                    boldWeight = FontWeight.Medium,
                )
            }
        }

        Spacer(modifier = Modifier.height(12.dp))

        // Bottom Metadata Strip: Channels · Median · 30d Low · Verified Time
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(12.dp))
                .background(CardMetaStripBg)
                .padding(horizontal = 11.dp, vertical = 8.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = String.format(
                    Locale.US,
                    "在售 %d 渠道 · 中位 ¥%.0f · 30天低 ¥%.0f",
                    offer.inStockChannelCount,
                    offer.medianPrice,
                    offer.history30dLowPrice,
                ),
                style = MaterialTheme.typography.labelSmall,
                color = Color(0xFF9EA6B8),
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f),
            )
            Spacer(modifier = Modifier.width(8.dp))
            Text(
                text = "${offer.verifiedMinutesAgo}分钟前核验",
                style = MaterialTheme.typography.labelSmall,
                color = Color(0xFF81C995),
                maxLines = 1,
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
            .clip(TagPillShape)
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
