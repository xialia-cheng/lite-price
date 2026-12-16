@file:OptIn(ExperimentalMaterial3Api::class)

package com.example.ui.screens.compare

import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Calculate
import androidx.compose.material.icons.rounded.ExpandLess
import androidx.compose.material.icons.rounded.ExpandMore
import androidx.compose.material.icons.rounded.Hub
import androidx.compose.material.icons.rounded.Info
import androidx.compose.material.icons.rounded.Schedule
import androidx.compose.material.icons.rounded.Verified
import androidx.compose.material.icons.rounded.WarningAmber
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.data.model.RelaySite
import com.example.ui.components.CapsuleTone
import com.example.ui.components.ExpressiveFilterChip
import com.example.ui.components.FilterChipGroup
import com.example.ui.components.FinancialCard
import com.example.ui.components.IconBadgeCircle
import com.example.ui.components.PriceNumberText
import com.example.ui.components.StatusCapsule
import com.example.ui.theme.Accent
import com.example.ui.theme.AppThemeTokens
import com.example.viewmodel.CompareUiState
import com.example.viewmodel.RelayCalcMode
import com.example.viewmodel.RelayQuickFilter
import java.util.Locale

@Composable
fun RelayQuickFilterRow(
    selected: RelayQuickFilter,
    onSelect: (RelayQuickFilter) -> Unit,
    modifier: Modifier = Modifier,
) {
    Row(
        modifier = modifier
            .fillMaxWidth()
            .horizontalScroll(rememberScrollState()),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        RelayQuickFilter.entries.forEach { option ->
            ExpressiveFilterChip(
                label = option.label,
                selected = option == selected,
                accent = Accent.RED,
                onClick = { onSelect(option) },
                testTag = "relay_quick_filter_${option.name}",
            )
        }
    }
}

@Composable
fun RelayCalculatorCard(
    uiState: CompareUiState,
    onToggleExpanded: () -> Unit,
    onModeSelected: (RelayCalcMode) -> Unit,
    onRechargeRateChange: (String) -> Unit,
    onGroupRatioChange: (String) -> Unit,
    onBudgetRmbChange: (String) -> Unit,
    onMonthlyUsdChange: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val tokens = AppThemeTokens.colors
    FinancialCard(
        modifier = modifier.fillMaxWidth(),
        liquidGlass = true,
        contentPadding = PaddingValues(12.dp),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(14.dp))
                .testTag("relay_calculator_header")
                .clickable(onClick = onToggleExpanded),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                IconBadgeCircle(
                    icon = Icons.Rounded.Calculate,
                    contentDescription = "倍率计算器",
                    size = 36.dp,
                    iconSize = 18.dp,
                )
                Column {
                    Text(
                        text = "中转实际倍率双向计算器",
                        style = MaterialTheme.typography.titleMedium,
                        color = tokens.primaryText,
                    )
                    Text(
                        text = "实际倍率 = 充值价 × 分组倍率",
                        style = MaterialTheme.typography.bodySmall,
                        color = tokens.secondaryText,
                    )
                }
            }
            Icon(
                imageVector = if (uiState.calculatorExpanded) Icons.Rounded.ExpandLess else Icons.Rounded.ExpandMore,
                contentDescription = if (uiState.calculatorExpanded) "收起计算器" else "展开计算器",
                tint = tokens.secondaryText,
            )
        }

        AnimatedVisibility(visible = uiState.calculatorExpanded) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 14.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                FilterChipGroup(
                    options = listOf("正向算单价", "反向算目标倍率"),
                    selectedIndex = if (uiState.calcMode == RelayCalcMode.FORWARD_UNIT_PRICE) 0 else 1,
                    onSelected = { idx ->
                        onModeSelected(
                            if (idx == 0) RelayCalcMode.FORWARD_UNIT_PRICE else RelayCalcMode.REVERSE_TARGET_RATIO,
                        )
                    },
                    testTagPrefix = "relay_calc_mode",
                )

                if (uiState.calcMode == RelayCalcMode.FORWARD_UNIT_PRICE) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        CalcNumberField(
                            value = uiState.rechargeRateInput,
                            onValueChange = onRechargeRateChange,
                            label = "充值价 (¥/1$)",
                            modifier = Modifier.weight(1f),
                            testTag = "calc_recharge_rate_input",
                        )
                        CalcNumberField(
                            value = uiState.groupRatioInput,
                            onValueChange = onGroupRatioChange,
                            label = "分组倍率 (0按1算)",
                            modifier = Modifier.weight(1f),
                            testTag = "calc_group_ratio_input",
                        )
                    }

                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(12.dp))
                            .background(tokens.segmentSurface)
                            .padding(horizontal = 14.dp, vertical = 12.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = "折合实际倍率",
                            style = MaterialTheme.typography.labelLarge,
                            color = tokens.secondaryText,
                        )
                        PriceNumberText(
                            text = String.format(Locale.US, "¥%.2f / $1", uiState.computedForwardEffectiveRatio),
                            fontSize = 20.sp,
                            color = tokens.brandPrimary,
                        )
                    }

                    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text(
                            text = "百万 Token 折合人民币单价（输入 / 输出）",
                            style = MaterialTheme.typography.labelMedium,
                            color = tokens.secondaryText,
                        )
                        uiState.forwardModelEstimates.forEach { item ->
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clip(RoundedCornerShape(12.dp))
                                    .background(tokens.elevatedSurface.copy(alpha = 0.72f))
                                    .padding(horizontal = 12.dp, vertical = 8.dp),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Text(
                                    text = item.modelName,
                                    style = MaterialTheme.typography.bodyMedium,
                                    fontWeight = FontWeight.Medium,
                                    color = tokens.primaryText,
                                )
                                PriceNumberText(
                                    text = String.format(
                                        Locale.US,
                                        "¥%.2f / ¥%.2f",
                                        item.inputRmbPerMillion,
                                        item.outputRmbPerMillion,
                                    ),
                                    fontSize = 14.sp,
                                    color = tokens.primaryText,
                                    boldWeight = FontWeight.SemiBold,
                                )
                            }
                        }
                    }
                } else {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        CalcNumberField(
                            value = uiState.budgetRmbInput,
                            onValueChange = onBudgetRmbChange,
                            label = "预期月预算 (¥)",
                            modifier = Modifier.weight(1f),
                            testTag = "calc_budget_rmb_input",
                        )
                        CalcNumberField(
                            value = uiState.monthlyUsdInput,
                            onValueChange = onMonthlyUsdChange,
                            label = "预估月消耗 ($)",
                            modifier = Modifier.weight(1f),
                            testTag = "calc_monthly_usd_input",
                        )
                    }

                    val targetMax = uiState.computedReverseMaxRatio
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(12.dp))
                            .background(tokens.segmentSurface)
                            .padding(horizontal = 14.dp, vertical = 14.dp),
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column {
                                Text(
                                    text = "目标最高实际倍率上限",
                                    style = MaterialTheme.typography.labelLarge,
                                    color = tokens.secondaryText,
                                )
                                Text(
                                    text = "公式：budgetRmb / monthlyUsd",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = tokens.secondaryText.copy(alpha = 0.8f),
                                )
                            }
                            PriceNumberText(
                                text = if (targetMax != null) {
                                    String.format(Locale.US, "≤ ¥%.2f / $1", targetMax)
                                } else {
                                    "--"
                                },
                                fontSize = 20.sp,
                                color = tokens.brandPrimary,
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun CalcNumberField(
    value: String,
    onValueChange: (String) -> Unit,
    label: String,
    modifier: Modifier = Modifier,
    testTag: String,
) {
    val tokens = AppThemeTokens.colors
    TextField(
        value = value,
        onValueChange = onValueChange,
        singleLine = true,
        label = {
            Text(
                text = label,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        },
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
        shape = RoundedCornerShape(10.dp),
        colors = TextFieldDefaults.colors(
            focusedContainerColor = tokens.segmentSurface,
            unfocusedContainerColor = tokens.segmentSurface,
            focusedIndicatorColor = Color.Transparent,
            unfocusedIndicatorColor = Color.Transparent,
            focusedTextColor = tokens.primaryText,
            unfocusedTextColor = tokens.primaryText,
            focusedLabelColor = tokens.brandPrimary,
            unfocusedLabelColor = tokens.secondaryText,
            cursorColor = tokens.brandPrimary,
        ),
        modifier = modifier.testTag(testTag),
    )
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun RelaySiteCard(
    site: RelaySite,
    modifier: Modifier = Modifier,
) {
    val tokens = AppThemeTokens.colors
    val normalizedGroup = site.minGroupRatio?.let { if (it <= 0.0) 1.0 else it }

    FinancialCard(
        modifier = modifier
            .fillMaxWidth()
            .testTag("relay_card_${site.siteId}"),
        contentPadding = PaddingValues(12.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.Top,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Row(
                modifier = Modifier.weight(1f),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                IconBadgeCircle(
                    icon = Icons.Rounded.Hub,
                    contentDescription = site.name,
                    size = 36.dp,
                )
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        Box(
                            modifier = Modifier
                                .size(8.dp)
                                .clip(CircleShape)
                                .background(if (site.isAvailable) tokens.greenText else tokens.redText),
                        )
                        Text(
                            text = site.name,
                            style = MaterialTheme.typography.titleMedium,
                            color = tokens.primaryText,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                    Text(
                        text = if (site.uptimePercent == null || site.listedDays == null) "服务端有效报价" else String.format(
                            Locale.US,
                            "可用率 %.1f%% · 已收录 %d 天",
                            site.uptimePercent,
                            site.listedDays,
                        ),
                        style = MaterialTheme.typography.bodySmall,
                        color = tokens.secondaryText,
                    )
                }
            }

            Spacer(modifier = Modifier.width(8.dp))

            Column(horizontalAlignment = Alignment.End) {
                PriceNumberText(
                    text = String.format(Locale.US, "¥%.2f", site.effectiveRatio),
                    fontSize = 22.sp,
                    color = if (site.isDefaultRateUnverified) tokens.amberText else tokens.primaryText,
                )
                Text(
                    text = "实际倍率 / $1",
                    style = MaterialTheme.typography.labelSmall,
                    color = tokens.secondaryText,
                )
            }
        }

        Spacer(modifier = Modifier.height(10.dp))

        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            StatusCapsule(
                text = if (site.rechargeRate == null) {
                    if (site.isDefaultRateUnverified) "充值倍率未核实" else "充值倍率已核实"
                } else if (site.isDefaultRateUnverified) {
                    String.format(Locale.US, "充值 ¥%.2f · 未核实", site.rechargeRate)
                } else {
                    String.format(Locale.US, "充值 ¥%.2f/$1 · 已核实", site.rechargeRate)
                },
                tone = if (site.isDefaultRateUnverified) CapsuleTone.AMBER else CapsuleTone.GREEN,
                leadingIcon = if (site.isDefaultRateUnverified) Icons.Rounded.WarningAmber else Icons.Rounded.Verified,
            )

            if (site.minGroupRatio != null) StatusCapsule(
                text = String.format(
                    Locale.US,
                    "最低分组 %.2fx%s",
                    normalizedGroup,
                    if (site.minGroupRatio <= 0.0) " (按1.0)" else "",
                ),
                tone = CapsuleTone.NEUTRAL,
            )

            if (site.hasInvalidModelRatio375) {
                StatusCapsule(
                    text = "按直给美元单价换算",
                    tone = CapsuleTone.AMBER,
                    leadingIcon = Icons.Rounded.Info,
                )
            }

            if (site.isSponsoredOrSelfOperated) {
                StatusCapsule(
                    text = "合作/自营 · 不计入最低/中位",
                    tone = CapsuleTone.NEUTRAL,
                )
            }
        }

        Spacer(modifier = Modifier.height(10.dp))

        if (site.supportedModelCount != null && site.updatedMinutesAgo != null) Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = "支持 ${site.supportedModelCount} 个模型",
                style = MaterialTheme.typography.bodySmall,
                color = tokens.secondaryText,
            )
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                Icon(
                    imageVector = Icons.Rounded.Schedule,
                    contentDescription = null,
                    tint = tokens.secondaryText,
                    modifier = Modifier.size(13.dp),
                )
                Text(
                    text = "${site.updatedMinutesAgo} 分钟前更新",
                    style = MaterialTheme.typography.bodySmall,
                    color = tokens.secondaryText,
                )
            }
        }
    }
}
