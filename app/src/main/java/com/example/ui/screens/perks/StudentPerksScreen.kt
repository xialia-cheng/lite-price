@file:OptIn(ExperimentalMaterial3Api::class)

package com.example.ui.screens.perks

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
import androidx.compose.material.icons.rounded.School
import androidx.compose.material.icons.rounded.VerifiedUser
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.data.model.EligibilityStatus
import com.example.data.model.StudentPerk
import com.example.ui.components.CapsuleTone
import com.example.ui.components.EmptyStateCard
import com.example.ui.components.ErrorRetryCard
import com.example.ui.components.ExpressiveFilterChip
import com.example.ui.components.FinancialCard
import com.example.ui.components.IconBadgeCircle
import com.example.ui.components.StatusCapsule
import com.example.ui.components.ThemedGlassSnackbarHost
import com.example.ui.theme.Accent
import com.example.ui.theme.AppThemeTokens
import com.example.ui.theme.ExpressiveShapes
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
        listOf(
            null to "全部条件",
            EligibilityStatus.ELIGIBLE to "可直接领",
            EligibilityStatus.ONE_STEP_AWAY to "差一个条件",
            EligibilityStatus.NOT_ELIGIBLE to "不适合",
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
        Box(modifier = Modifier.fillMaxSize()) {
            Box(
                modifier = Modifier.fillMaxSize(),
                contentAlignment = Alignment.TopCenter,
            ) {
                LazyColumn(
                    modifier = Modifier
                        .widthIn(max = 680.dp)
                        .fillMaxSize()
                        .statusBarsPadding(),
                    contentPadding = PaddingValues(
                        top = 12.dp,
                        bottom = 112.dp,
                    ),
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    item(key = "perks_header", contentType = "header") {
                        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(horizontal = 16.dp),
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
                                Column(modifier = Modifier.weight(1f)) {
                                    Text(
                                        text = "学生优惠",
                                        style = MaterialTheme.typography.headlineMedium,
                                        color = tokens.primaryText,
                                    )
                                    Text(
                                        text = "高校教育权益核验清单 · 官方直达",
                                        style = MaterialTheme.typography.bodySmall,
                                        color = tokens.secondaryText,
                                    )
                                }
                                Spacer(modifier = Modifier.width(8.dp))
                                StatusCapsule(
                                    text = "静态权益库 · 共 ${uiState.totalCatalogCount} 项",
                                    tone = CapsuleTone.BRAND,
                                    leadingIcon = Icons.Rounded.LibraryBooks,
                                )
                            }

                            // Row 1: Personal Eligibility Filter (full-bleed horizontal padding 16.dp)
                            LazyRow(
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                                contentPadding = PaddingValues(horizontal = 16.dp),
                            ) {
                                items(statusOptions, key = { it.second }) { (status, label) ->
                                    val selected = uiState.selectedStatus == status
                                    ExpressiveFilterChip(
                                        label = label,
                                        selected = selected,
                                        accent = when (status) {
                                            null -> Accent.BLUE
                                            EligibilityStatus.ELIGIBLE -> Accent.GREEN
                                            EligibilityStatus.ONE_STEP_AWAY -> Accent.YELLOW
                                            EligibilityStatus.NOT_ELIGIBLE -> Accent.RED
                                        },
                                        onClick = { viewModel.selectStatus(status) },
                                        testTag = "perk_status_$label",
                                    )
                                }
                            }

                            // Row 2: Category Filter (full-bleed horizontal padding 16.dp)
                            LazyRow(
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                                contentPadding = PaddingValues(horizontal = 16.dp),
                            ) {
                                items(categoryOptions, key = { it.first }) { (value, label) ->
                                    val selected = uiState.selectedCategory == value
                                    ExpressiveFilterChip(
                                        label = label,
                                        selected = selected,
                                        onClick = { viewModel.selectCategory(value) },
                                        accent = perkStyle(value).accent,
                                        testTag = "perk_category_$label",
                                    )
                                }
                            }
                        }
                    }

                    when {
                        uiState.errorMessage != null -> {
                            item(key = "perks_error", contentType = "error") {
                                Box(modifier = Modifier.padding(horizontal = 16.dp)) {
                                    ErrorRetryCard(
                                        message = uiState.errorMessage!!,
                                        onRetry = viewModel::retry,
                                    )
                                }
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
                                Box(modifier = Modifier.padding(horizontal = 16.dp)) {
                                    EmptyStateCard(
                                        title = "该条件下暂无匹配学生优惠",
                                        subtitle = "可切换个人资格状态或品类标签查看其他权益",
                                        actionLabel = "查看全部权益",
                                        onAction = viewModel::resetFilters,
                                    )
                                }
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
                                    modifier = Modifier.padding(horizontal = 16.dp),
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

private enum class PerkStyle(val accent: Accent, val shape: Shape) {
    DEVELOPMENT(Accent.BLUE, ExpressiveShapes.Hexagon),
    COMPUTE(Accent.RED, ExpressiveShapes.Diamond),
    CLOUD(Accent.GREEN, ExpressiveShapes.Clover),
    OFFICE(Accent.YELLOW, ExpressiveShapes.Label),
    MEDIA(Accent.BLUE, ExpressiveShapes.Drop),
    DEFAULT(Accent.BLUE, CircleShape),
}

private fun perkStyle(category: String) = when (category) {
    "开发工具" -> PerkStyle.DEVELOPMENT
    "AI 算力" -> PerkStyle.COMPUTE
    "云服务" -> PerkStyle.CLOUD
    "办公效率" -> PerkStyle.OFFICE
    "影音娱乐" -> PerkStyle.MEDIA
    else -> PerkStyle.DEFAULT
}

@Composable
private fun StudentPerkCard(
    perk: StudentPerk,
    onOpenOfficial: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val tokens = AppThemeTokens.colors
    val style = perkStyle(perk.category)
    val palette = tokens[style.accent]
    val (statusLabel, statusTone, statusIcon) = when (perk.eligibilityStatus) {
        EligibilityStatus.ELIGIBLE -> Triple("可直接领", CapsuleTone.GREEN, Icons.Rounded.CheckCircle)
        EligibilityStatus.ONE_STEP_AWAY -> Triple("差一个条件", CapsuleTone.AMBER, Icons.Rounded.PendingActions)
        EligibilityStatus.NOT_ELIGIBLE -> Triple("不适合", CapsuleTone.NEUTRAL, Icons.Rounded.RemoveCircleOutline)
    }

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
            IconBadgeCircle(
                icon = Icons.Rounded.School,
                contentDescription = perk.title,
                containerColor = palette.container,
                tintColor = palette.tint,
                shape = style.shape,
                size = 36.dp,
            )

            Column(
                modifier = Modifier.weight(1f),
                verticalArrangement = Arrangement.spacedBy(5.dp),
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.Top,
                ) {
                    Text(
                        text = perk.title,
                        style = MaterialTheme.typography.titleMedium,
                        color = tokens.primaryText,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f),
                    )
                    Spacer(modifier = Modifier.width(6.dp))
                    StatusCapsule(
                        text = statusLabel,
                        tone = statusTone,
                        leadingIcon = statusIcon,
                    )
                }

                Text(
                    text = perk.highlightBenefit,
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.Bold,
                    color = tokens.secondaryText,
                )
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
            Text(
                text = "门槛：${perk.requirementDesc}",
                style = MaterialTheme.typography.bodySmall,
                color = tokens.secondaryText,
                modifier = Modifier.weight(1f),
            )
        }

        if (!perk.missingCondition.isNullOrBlank()) {
            Spacer(modifier = Modifier.height(6.dp))
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(12.dp))
                    .background(
                        if (perk.eligibilityStatus == EligibilityStatus.ONE_STEP_AWAY) {
                            tokens.amberBg
                        } else {
                            tokens.neutralBg
                        },
                    )
                    .padding(horizontal = 8.dp, vertical = 4.dp),
            ) {
                Text(
                    text = perk.missingCondition,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    style = MaterialTheme.typography.labelMedium,
                    color = if (perk.eligibilityStatus == EligibilityStatus.ONE_STEP_AWAY) {
                        tokens.amberText
                    } else {
                        tokens.neutralText
                    },
                )
            }
        }

        Spacer(modifier = Modifier.height(6.dp))

        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Icon(
                imageVector = Icons.Rounded.VerifiedUser,
                contentDescription = null,
                tint = tokens.secondaryText,
                modifier = Modifier.size(14.dp),
            )
            Text(
                text = "核验方式：${perk.verificationMethod}",
                style = MaterialTheme.typography.bodySmall,
                color = tokens.secondaryText,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }

        Spacer(modifier = Modifier.height(6.dp))

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = "${perk.expiryRemindLabel}\n实查 ${perk.verifiedDate}",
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
