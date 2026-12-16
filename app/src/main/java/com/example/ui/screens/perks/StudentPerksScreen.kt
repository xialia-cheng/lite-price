@file:OptIn(ExperimentalMaterial3Api::class)

package com.example.ui.screens.perks

import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.foundation.background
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
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.ArrowBack
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.LibraryBooks
import androidx.compose.material.icons.rounded.OpenInNew
import androidx.compose.material.icons.rounded.PendingActions
import androidx.compose.material.icons.rounded.RemoveCircleOutline
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.data.model.EligibilityStatus
import com.example.data.model.StudentPerk
import com.example.ui.components.BrandBadge
import com.example.ui.components.CapsuleTone
import com.example.ui.components.CompactFilterMenu
import com.example.ui.components.EmptyStateCard
import com.example.ui.components.ErrorRetryCard
import com.example.ui.components.ExpressiveFilterChip
import com.example.ui.components.FinancialCard
import com.example.ui.components.StatusCapsule
import com.example.ui.components.ThemedGlassSnackbarHost
import com.example.ui.theme.Accent
import com.example.ui.theme.AppThemeTokens
import com.example.viewmodel.StudentPerksViewModel
import kotlinx.coroutines.launch

@Composable
fun StudentPerksScreen(
    viewModel: StudentPerksViewModel,
    onBack: (() -> Unit)? = null,
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val tokens = AppThemeTokens.colors
    val uriHandler = LocalUriHandler.current
    val snackbarHostState = remember { SnackbarHostState() }
    val coroutineScope = rememberCoroutineScope()

    val statusOptions = remember {
        mapOf(
            "全部条件" to null,
            "可直接领" to EligibilityStatus.ELIGIBLE,
            "待补材料" to EligibilityStatus.ONE_STEP_AWAY,
            "暂不符合" to EligibilityStatus.NOT_ELIGIBLE,
            "待核验" to EligibilityStatus.UNVERIFIED,
        )
    }
    val categoryOptions = remember {
        listOf(
            "全部" to "全部品类",
            "开发工具" to "开发工具",
            "AI 算力" to "AI 算力",
            "云服务" to "云服务",
            "办公效率" to "办公效率",
            "影音娱乐" to "影音娱乐",
            "设计创作" to "设计创作",
            "硬件" to "硬件",
            "校园生活" to "校园生活",
        )
    }

    fun openOfficialVerification(perk: StudentPerk) {
        try {
            uriHandler.openUri(perk.officialUrl)
        } catch (_: Throwable) {
            coroutineScope.launch {
                snackbarHostState.showSnackbar("官方认证地址：${perk.officialUrl}")
            }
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
                    item(key = "perks_header", contentType = "header") {
                        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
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
                                            .testTag("student_back_button"),
                                    ) {
                                        Icon(
                                            imageVector = Icons.Rounded.ArrowBack,
                                            contentDescription = "返回",
                                            tint = tokens.primaryText,
                                            modifier = Modifier.size(18.dp),
                                        )
                                    }
                                    Spacer(modifier = Modifier.width(10.dp))
                                }
                                Text(
                                    text = "学生优惠",
                                    style = MaterialTheme.typography.headlineMedium,
                                    color = tokens.primaryText,
                                    modifier = Modifier.weight(1f),
                                )
                                Spacer(modifier = Modifier.width(8.dp))
                                StatusCapsule(
                                    text = "静态权益库 · 共 ${uiState.totalCatalogCount} 项",
                                    tone = CapsuleTone.BRAND,
                                    leadingIcon = Icons.Rounded.LibraryBooks,
                                )
                            }

                            if (uiState.perks.any { it.isCatalogNotice() }) {
                                Text(
                                    text = "部分日期沿用客户端样本，资格和有效期以官方复核为准。",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = tokens.secondaryText,
                                )
                            }
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                CompactFilterMenu(
                                    label = "条件",
                                    options = statusOptions,
                                    selected = uiState.selectedStatus,
                                    onSelect = viewModel::selectStatus,
                                    modifier = Modifier.testTag("perk_status_menu"),
                                )
                                LazyRow(
                                    modifier = Modifier.weight(1f).testTag("perk_categories"),
                                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                                ) {
                                    items(categoryOptions, key = { it.first }) { (value, label) ->
                                        ExpressiveFilterChip(
                                            label = label,
                                            selected = uiState.selectedCategory == value,
                                            onClick = { viewModel.selectCategory(value) },
                                            accent = perkAccent(value),
                                            testTag = "perk_category_$label",
                                        )
                                    }
                                }
                            }
                        }
                    }

                    when {
                        uiState.errorMessage != null -> {
                            item(key = "perks_error", contentType = "error") {
                                ErrorRetryCard(
                                    message = uiState.errorMessage!!,
                                    onRetry = viewModel::retry,
                                )
                            }
                        }

                        uiState.isLoading -> {
                            item(key = "perks_loading", contentType = "loading") {
                                Box(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .padding(vertical = 48.dp),
                                    contentAlignment = Alignment.Center,
                                ) {
                                    CircularProgressIndicator(color = tokens.brandPrimary)
                                }
                            }
                        }

                        uiState.perks.isEmpty() -> {
                            item(key = "perks_empty", contentType = "empty") {
                                EmptyStateCard(
                                    title = "该条件下暂无匹配学生优惠",
                                    subtitle = "可切换个人资格状态或品类标签查看其他权益",
                                    actionLabel = "查看全部权益",
                                    onAction = viewModel::resetFilters,
                                )
                            }
                        }

                        else -> {
                            items(
                                items = uiState.perks,
                                key = { it.perkId },
                                contentType = { "perk_card" },
                            ) { perk ->
                                StudentPerkCard(
                                    perk = perk,
                                    onOpenOfficial = { openOfficialVerification(perk) },
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

private fun perkAccent(category: String) = when (category) {
    "开发工具" -> Accent.BLUE
    "AI 算力" -> Accent.RED
    "云服务" -> Accent.GREEN
    "办公效率" -> Accent.YELLOW
    "影音娱乐" -> Accent.BLUE
    else -> Accent.BLUE
}

// The catalog can repeat the same note for every entry. Keep individual exceptions on the card.
private fun StudentPerk.isCatalogNotice(): Boolean = when (missingCondition?.trim()?.removeSuffix("。")) {
    "日期沿用客户端样本，待官方复核，实际资格和有效期以官方为准",
    "待官方复核，实际资格和有效期以官方为准" -> true
    else -> false
}

@Composable
private fun StudentPerkCard(
    perk: StudentPerk,
    onOpenOfficial: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val tokens = AppThemeTokens.colors
    val palette = tokens[perkAccent(perk.category)]
    val (statusLabel, statusTone, statusIcon) = when (perk.eligibilityStatus) {
        EligibilityStatus.ELIGIBLE -> Triple("可直接领", CapsuleTone.GREEN, Icons.Rounded.CheckCircle)
        EligibilityStatus.ONE_STEP_AWAY -> Triple("待补材料", CapsuleTone.AMBER, Icons.Rounded.PendingActions)
        EligibilityStatus.NOT_ELIGIBLE -> Triple("暂不符合", CapsuleTone.NEUTRAL, Icons.Rounded.RemoveCircleOutline)
        EligibilityStatus.UNVERIFIED -> Triple(if (perk.stale) "信息待复核" else "资格待核验", CapsuleTone.AMBER, Icons.Rounded.PendingActions)
    }

    val missing = perk.missingCondition?.trim()?.removePrefix("差一个条件：")
        ?.takeUnless { it.isBlank() || perk.isCatalogNotice() }
    val requirement = missing ?: perk.requirementDesc.trim().ifBlank { perk.verificationMethod.trim() }
    val benefit = perk.highlightBenefit.trim()
    val timing = listOfNotNull(
        perk.expiryRemindLabel.takeUnless { it == statusLabel || it == "资格以官方审核为准" || it.isBlank() },
        perk.verifiedDate.takeUnless { it.isBlank() || it == "暂无记录" }
            ?.let { if (perk.stale) "记录 $it" else "核验 $it" },
    ).joinToString("\n")

    FinancialCard(
        modifier = modifier
            .fillMaxWidth()
            .testTag("perk_card_${perk.perkId}"),
        contentPadding = PaddingValues(12.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
            verticalAlignment = Alignment.Top,
        ) {
            BrandBadge(perk.title, category = perk.category)

            Column(
                modifier = Modifier.weight(1f),
                verticalArrangement = Arrangement.spacedBy(5.dp),
            ) {
                Text(
                    text = perk.title,
                    style = MaterialTheme.typography.titleMedium,
                    color = tokens.primaryText,
                )
                StatusCapsule(text = statusLabel, tone = statusTone, leadingIcon = statusIcon)
                if (benefit.isNotEmpty() && benefit != requirement && benefit != perk.requirementDesc.trim()) {
                    Text(
                        text = benefit,
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.Bold,
                        color = tokens.secondaryText,
                    )
                }
            }
        }

        Spacer(modifier = Modifier.height(6.dp))

        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.Top) {
            Text(
                text = perk.category,
                style = MaterialTheme.typography.labelSmall,
                color = palette.onContainer,
                modifier = Modifier
                    .background(palette.container, RoundedCornerShape(6.dp))
                    .padding(horizontal = 6.dp, vertical = 2.dp),
            )
            if (requirement.isNotBlank()) {
                Text(
                    text = requirement,
                    style = MaterialTheme.typography.bodySmall,
                    color = if (missing != null && perk.eligibilityStatus == EligibilityStatus.ONE_STEP_AWAY) {
                        tokens.amberText
                    } else {
                        tokens.secondaryText
                    },
                    modifier = Modifier.weight(1f),
                )
            }
        }

        Spacer(modifier = Modifier.height(6.dp))

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = timing,
                style = MaterialTheme.typography.labelSmall,
                color = AppThemeTokens.colors.secondaryText,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f),
            )

            Spacer(modifier = Modifier.width(10.dp))

            val btnInteraction = remember { MutableInteractionSource() }
            Surface(
                shape = CircleShape,
                color = palette.container,
                modifier = Modifier
                    .clip(CircleShape)
                    .testTag("perk_open_${perk.perkId}")
                    .clickable(
                        enabled = perk.officialUrl.startsWith("https://"),
                        interactionSource = btnInteraction,
                        indication = null,
                        onClick = onOpenOfficial,
                    ),
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    Icon(
                        imageVector = Icons.Rounded.OpenInNew,
                        contentDescription = "前往官方认证",
                        tint = palette.onContainer,
                        modifier = Modifier.size(14.dp),
                    )
                    Text(
                        text = "前往官方认证",
                        style = MaterialTheme.typography.labelMedium,
                        color = palette.onContainer,
                        fontWeight = FontWeight.SemiBold,
                        maxLines = 1,
                    )
                }
            }
        }
    }
}
