package com.example.ui.screens.compare

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.data.model.OfferFilterState
import com.example.data.model.OfferSortMode
import com.example.ui.components.GoogleBlue
import com.example.ui.components.glassBorder

private val DrawerShape = RoundedCornerShape(24.dp)
private val FlatChipShape = RoundedCornerShape(percent = 50)
private val FlatSwitchRowShape = RoundedCornerShape(16.dp)
private val DrawerGlassBrush = Brush.verticalGradient(
    colors = listOf(
        Color(0xFF1B202C).copy(alpha = 0.72f),
        Color(0xFF121620).copy(alpha = 0.80f),
    ),
)
private val FlatUnselectedBg = Color.White.copy(alpha = 0.07f)
private val FlatSelectedBg = GoogleBlue.copy(alpha = 0.22f)

private val DeliveryOptions = listOf(
    null to "全部",
    "官方直充" to "官方直充",
    "官方卡密" to "官方卡密",
    "独享代充" to "独享代充",
)

/**
 * Lightweight glass filter drawer panel shown only in the "订阅与会员" tab.
 * - Uses native default AnimatedVisibility(visible = expanded).
 * - Outer container has translucent glass fill + Modifier.glassBorder(24.dp).
 * - Inner items strictly avoid FlowRow and nested glass borders, using flat translucent blocks only.
 */
@Composable
fun FilterDrawerPanel(
    expanded: Boolean,
    filter: OfferFilterState,
    onSelectDeliveryType: (String?) -> Unit,
    onSelectSortMode: (OfferSortMode) -> Unit,
    onToggleHideNonStandard: (Boolean) -> Unit,
    onToggleOnlyVerified24h: (Boolean) -> Unit,
    onReset: () -> Unit,
    onCollapse: () -> Unit,
    modifier: Modifier = Modifier,
) {
    AnimatedVisibility(
        visible = expanded,
        modifier = modifier.fillMaxWidth(),
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .clip(DrawerShape)
                .background(DrawerGlassBrush)
                .glassBorder(cornerRadius = 24.dp)
                .padding(16.dp)
                .testTag("filter_drawer_panel"),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            // 1. 交付方式 (Single-row LazyRow)
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(
                    text = "交付方式",
                    style = MaterialTheme.typography.labelMedium,
                    color = Color(0xFF9EA6B8),
                )
                LazyRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    contentPadding = PaddingValues(end = 4.dp),
                ) {
                    items(
                        items = DeliveryOptions,
                        key = { it.second },
                    ) { (value, label) ->
                        FlatFilterChip(
                            label = label,
                            selected = filter.deliveryType == value,
                            onClick = { onSelectDeliveryType(value) },
                            testTag = "drawer_delivery_$label",
                        )
                    }
                }
            }

            // 2. 排序方式 (Single-row LazyRow)
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(
                    text = "排序方式",
                    style = MaterialTheme.typography.labelMedium,
                    color = Color(0xFF9EA6B8),
                )
                LazyRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    contentPadding = PaddingValues(end = 4.dp),
                ) {
                    items(
                        items = OfferSortMode.entries,
                        key = { it.name },
                    ) { mode ->
                        FlatFilterChip(
                            label = mode.label,
                            selected = filter.sortMode == mode,
                            onClick = { onSelectSortMode(mode) },
                            testTag = "drawer_sort_${mode.name}",
                        )
                    }
                }
            }

            // 3. 防坑开关 (Two independent full-width compact rows)
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                CompactPitfallSwitchRow(
                    label = "剔除拼车 / 日抛非标",
                    checked = filter.hideNonStandard,
                    onCheckedChange = onToggleHideNonStandard,
                    testTag = "drawer_switch_hide_non_standard",
                )
                CompactPitfallSwitchRow(
                    label = "仅看 24h 内已核验",
                    checked = filter.onlyVerified24h,
                    onCheckedChange = onToggleOnlyVerified24h,
                    testTag = "drawer_switch_verified_24h",
                )
            }

            // 4. Bottom right-aligned Reset & Collapse buttons
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.End,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                FlatActionPill(
                    text = "重置",
                    backgroundColor = FlatUnselectedBg,
                    contentColor = Color(0xFFB4BCD0),
                    onClick = onReset,
                    testTag = "drawer_reset_button",
                )
                Spacer(modifier = Modifier.width(8.dp))
                FlatActionPill(
                    text = "收起",
                    backgroundColor = FlatSelectedBg,
                    contentColor = Color(0xFF8AB4F8),
                    onClick = onCollapse,
                    testTag = "drawer_collapse_button",
                )
            }
        }
    }
}

@Composable
private fun FlatFilterChip(
    label: String,
    selected: Boolean,
    onClick: () -> Unit,
    testTag: String,
) {
    val interactionSource = remember { MutableInteractionSource() }
    Box(
        modifier = Modifier
            .height(34.dp)
            .clip(FlatChipShape)
            .background(if (selected) FlatSelectedBg else FlatUnselectedBg)
            .testTag(testTag)
            .clickable(
                interactionSource = interactionSource,
                indication = null,
                onClick = onClick,
            )
            .padding(horizontal = 14.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            fontSize = 12.5.sp,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium,
            color = if (selected) Color(0xFF8AB4F8) else Color(0xFFC5CCDC),
            maxLines = 1,
        )
    }
}

@Composable
private fun CompactPitfallSwitchRow(
    label: String,
    checked: Boolean,
    onCheckedChange: (Boolean) -> Unit,
    testTag: String,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(FlatSwitchRowShape)
            .background(if (checked) FlatSelectedBg else FlatUnselectedBg)
            .padding(horizontal = 14.dp, vertical = 4.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.bodyMedium,
            fontWeight = FontWeight.Medium,
            color = Color(0xFFE8ECF5),
            maxLines = 1,
        )
        Switch(
            checked = checked,
            onCheckedChange = onCheckedChange,
            colors = SwitchDefaults.colors(
                checkedThumbColor = Color.White,
                checkedTrackColor = GoogleBlue,
                uncheckedThumbColor = Color(0xFF9EA6B8),
                uncheckedTrackColor = Color.White.copy(alpha = 0.12f),
                uncheckedBorderColor = Color.Transparent,
                checkedBorderColor = Color.Transparent,
            ),
            modifier = Modifier.testTag(testTag),
        )
    }
}

@Composable
private fun FlatActionPill(
    text: String,
    backgroundColor: Color,
    contentColor: Color,
    onClick: () -> Unit,
    testTag: String,
) {
    val interactionSource = remember { MutableInteractionSource() }
    Box(
        modifier = Modifier
            .height(34.dp)
            .clip(FlatChipShape)
            .background(backgroundColor)
            .testTag(testTag)
            .clickable(
                interactionSource = interactionSource,
                indication = null,
                onClick = onClick,
            )
            .padding(horizontal = 16.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            text = text,
            style = MaterialTheme.typography.labelLarge,
            fontSize = 13.sp,
            fontWeight = FontWeight.SemiBold,
            color = contentColor,
            maxLines = 1,
        )
    }
}
