@file:OptIn(ExperimentalMaterial3Api::class)

package com.example.ui.screens.profile

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AccountCircle
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.CloudDone
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material.icons.rounded.DeleteForever
import androidx.compose.material.icons.rounded.DeleteOutline
import androidx.compose.material.icons.rounded.Dns
import androidx.compose.material.icons.rounded.Edit
import androidx.compose.material.icons.rounded.Key
import androidx.compose.material.icons.rounded.Lock
import androidx.compose.material.icons.rounded.Logout
import androidx.compose.material.icons.rounded.Password
import androidx.compose.material.icons.rounded.Restore
import androidx.compose.material.icons.rounded.Save
import androidx.compose.material.icons.rounded.Speed
import androidx.compose.material.icons.rounded.SystemUpdate
import androidx.compose.material.icons.rounded.TextFields
import androidx.compose.material.icons.rounded.ViewCarousel
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.BuildConfig
import com.example.data.model.AppFontMode
import com.example.data.model.LocalRelayKey
import com.example.data.model.QuickTabId
import com.example.data.repository.UpdateSettings
import com.example.data.repository.mirrorPrefix
import com.example.data.repository.updateMirrors
import com.example.ui.components.CapsuleSegmentedControl
import com.example.ui.components.CapsuleTone
import com.example.ui.components.FinancialCard
import com.example.ui.components.GoogleBlue
import com.example.ui.components.GoogleRed
import com.example.ui.components.IconBadgeCircle
import com.example.ui.components.PriceNumberText
import com.example.ui.components.StatusCapsule
import com.example.ui.theme.AppThemeTokens
import com.example.viewmodel.ProfileViewModel
import kotlinx.coroutines.launch

private val QuickTabRow1 = listOf(
    QuickTabId.WATCHLIST,
    QuickTabId.LOW_PRICE,
    QuickTabId.MEMBERSHIP,
    QuickTabId.RELAY,
)
private val QuickTabRow2 = listOf(
    QuickTabId.OFFICIAL_PRICE,
    QuickTabId.STUDENT,
    QuickTabId.ORDERS,
    QuickTabId.LATENCY,
)

@Composable
fun ProfileScreen(
    viewModel: ProfileViewModel,
    onSignedOut: () -> Unit,
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val tokens = AppThemeTokens.colors
    val clipboard = LocalClipboardManager.current
    val snackbarHostState = remember { SnackbarHostState() }
    val coroutineScope = rememberCoroutineScope()

    var showChangePasswordDialog by remember { mutableStateOf(false) }
    var showKeyDialog by remember { mutableStateOf(false) }
    var editingKey by remember { mutableStateOf<LocalRelayKey?>(null) }
    var showDeleteAccountDialog by remember { mutableStateOf(false) }

    LaunchedEffect(uiState.snackbarMessage) {
        val message = uiState.snackbarMessage
        if (message != null) {
            snackbarHostState.showSnackbar(message)
            viewModel.consumeSnackbar()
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
                        start = 16.dp,
                        end = 16.dp,
                        top = 12.dp,
                        bottom = 112.dp,
                    ),
                    verticalArrangement = Arrangement.spacedBy(14.dp),
                ) {
                        // Unified Large Header matching Compare & Student screens
                        item(key = "profile_header", contentType = "header") {
                            Column {
                                Text(
                                    text = "个人中心",
                                    style = MaterialTheme.typography.headlineMedium,
                                    color = tokens.primaryText,
                                )
                                Text(
                                    text = "导航定制、本地密钥与服务配置",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = tokens.secondaryText,
                                )
                            }
                        }

                        // Card 1: Bottom Quick Navigation Customization (right below header, above Font Settings)
                        item(key = "quick_nav_customizer", contentType = "quick_nav_card") {
                            QuickNavCustomizerCard(
                                enabledQuickTabs = uiState.enabledQuickTabs,
                                onToggleQuickTab = viewModel::toggleQuickTab,
                                onResetQuickTabs = viewModel::resetQuickTabs,
                            )
                        }

                        // Card 2: Appearance & Dual Font Mode Switcher
                        item(key = "font_settings_card", contentType = "font_card") {
                            FinancialCard(contentPadding = PaddingValues(16.dp)) {
                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                                ) {
                                    IconBadgeCircle(
                                        icon = Icons.Rounded.TextFields,
                                        contentDescription = "外观与字体设置",
                                        size = 36.dp,
                                        iconSize = 18.dp,
                                    )
                                    Column {
                                        Text(
                                            text = "字体排版设置",
                                            style = MaterialTheme.typography.titleMedium,
                                            color = tokens.primaryText,
                                        )
                                        Text(
                                            text = "切换后全站即时生效，无需重启应用",
                                            style = MaterialTheme.typography.bodySmall,
                                            color = tokens.secondaryText,
                                        )
                                    }
                                }

                                Spacer(modifier = Modifier.height(12.dp))

                                CapsuleSegmentedControl(
                                    options = listOf("跟随系统默认字体", "精细金融数字排版"),
                                    selectedIndex = if (uiState.fontMode == AppFontMode.SYSTEM_DEFAULT) 0 else 1,
                                    onSelected = { idx ->
                                        viewModel.setFontMode(
                                            if (idx == 0) AppFontMode.SYSTEM_DEFAULT else AppFontMode.FINANCE_REFINED,
                                        )
                                    },
                                    testTagPrefix = "profile_font_mode",
                                )

                                Spacer(modifier = Modifier.height(10.dp))

                                Row(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clip(RoundedCornerShape(14.dp))
                                        .background(tokens.segmentSurface)
                                        .padding(horizontal = 14.dp, vertical = 10.dp),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Text(
                                        text = if (uiState.fontMode == AppFontMode.SYSTEM_DEFAULT) {
                                            "当前：系统默认字体 + 等宽数字"
                                        } else {
                                            "当前：紧凑字距 (-0.04sp) + 高对比粗体"
                                        },
                                        style = MaterialTheme.typography.labelSmall,
                                        color = tokens.secondaryText,
                                    )
                                    PriceNumberText(
                                        text = "¥146.00 · 1.85x",
                                        fontSize = 15.sp,
                                        color = tokens.brandPrimary,
                                    )
                                }
                            }
                        }

                        // Card 3: Local Encrypted Third-Party Relay API Key Management
                        item(key = "local_keys_card", contentType = "keys_card") {
                            FinancialCard(contentPadding = PaddingValues(16.dp)) {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Row(
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                                    ) {
                                        IconBadgeCircle(
                                            icon = Icons.Rounded.Key,
                                            contentDescription = "中转 API Key",
                                            size = 36.dp,
                                            iconSize = 18.dp,
                                        )
                                        Text(
                                            text = "第三方中转 API Key 管理",
                                            style = MaterialTheme.typography.titleMedium,
                                            color = tokens.primaryText,
                                        )
                                    }

                                    Surface(
                                        shape = CircleShape,
                                        color = tokens.iconBadgeBg,
                                        modifier = Modifier
                                            .clip(CircleShape)
                                            .testTag("profile_add_key_button")
                                            .clickable {
                                                editingKey = null
                                                showKeyDialog = true
                                            },
                                    ) {
                                        Row(
                                            modifier = Modifier.padding(horizontal = 10.dp, vertical = 7.dp),
                                            verticalAlignment = Alignment.CenterVertically,
                                            horizontalArrangement = Arrangement.spacedBy(3.dp),
                                        ) {
                                            Icon(
                                                imageVector = Icons.Rounded.Add,
                                                contentDescription = "新增 Key",
                                                tint = tokens.iconBadgeTint,
                                                modifier = Modifier.size(16.dp),
                                            )
                                            Text(
                                                text = "新增",
                                                style = MaterialTheme.typography.labelMedium,
                                                color = tokens.iconBadgeTint,
                                            )
                                        }
                                    }
                                }

                                Spacer(modifier = Modifier.height(10.dp))

                                Row(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clip(RoundedCornerShape(14.dp))
                                        .background(tokens.greenBg)
                                        .padding(horizontal = 12.dp, vertical = 10.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                                ) {
                                    Icon(
                                        imageVector = Icons.Rounded.Lock,
                                        contentDescription = null,
                                        tint = tokens.greenText,
                                        modifier = Modifier.size(18.dp),
                                    )
                                    Text(
                                        text = "仅加密保存在手机本地（EncryptedSharedPreferences），绝不上传至中心服务器",
                                        style = MaterialTheme.typography.labelSmall,
                                        color = tokens.greenText,
                                    )
                                }

                                Spacer(modifier = Modifier.height(10.dp))

                                if (uiState.localKeys.isEmpty()) {
                                    Text(
                                        text = "暂未录入本地中转 API Key，点击右上角「新增」录入并自动脱敏展示。",
                                        style = MaterialTheme.typography.bodySmall,
                                        color = tokens.secondaryText,
                                    )
                                } else {
                                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                        uiState.localKeys.forEach { keyItem ->
                                            LocalKeyRow(
                                                item = keyItem,
                                                onCopy = {
                                                    clipboard.setText(AnnotatedString(keyItem.maskedKey))
                                                    coroutineScope.launch {
                                                        snackbarHostState.showSnackbar("已复制脱敏 Key：${keyItem.maskedKey}")
                                                    }
                                                },
                                                onEdit = {
                                                    editingKey = keyItem
                                                    showKeyDialog = true
                                                },
                                                onDelete = { viewModel.deleteLocalRelayKey(keyItem.id) },
                                            )
                                        }
                                    }
                                }
                            }
                        }

                        // Card 4: Remote Service BaseURL (Editable) & Version Update
                        item(key = "remote_config_card", contentType = "remote_card") {
                            FinancialCard(contentPadding = PaddingValues(16.dp)) {
                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                                ) {
                                    IconBadgeCircle(
                                        icon = Icons.Rounded.Dns,
                                        contentDescription = "远程服务与版本",
                                        size = 36.dp,
                                        iconSize = 18.dp,
                                    )
                                    Column {
                                        Text(
                                            text = "远程服务与版本",
                                            style = MaterialTheme.typography.titleMedium,
                                            color = tokens.primaryText,
                                        )
                                        Text(
                                            text = "当前客户端版本 v${BuildConfig.VERSION_NAME}",
                                            style = MaterialTheme.typography.bodySmall,
                                            color = tokens.secondaryText,
                                        )
                                    }
                                }

                                Spacer(modifier = Modifier.height(12.dp))

                                TextField(
                                    value = uiState.remoteBaseUrlInput,
                                    onValueChange = viewModel::updateBaseUrlInput,
                                    singleLine = true,
                                    label = { Text("远程 FastAPI BaseURL") },
                                    placeholder = { Text("https://price-api.local.example.com") },
                                    shape = RoundedCornerShape(14.dp),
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
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .testTag("profile_base_url_input"),
                                )

                                if (uiState.latencyResult != null) {
                                    val result = uiState.latencyResult!!
                                    Spacer(modifier = Modifier.height(8.dp))
                                    StatusCapsule(
                                        text = if (result.isReachable) {
                                            "已连通 · ${result.latencyMs}ms · ${result.serverVersion}"
                                        } else {
                                            "服务不可达 · 请检查地址"
                                        },
                                        tone = if (result.isReachable) CapsuleTone.GREEN else CapsuleTone.RED,
                                        leadingIcon = Icons.Rounded.CloudDone,
                                    )
                                }

                                Spacer(modifier = Modifier.height(10.dp))

                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                                ) {
                                    SoftActionPill(
                                        text = if (uiState.isTestingLatency) "测速中..." else "测速连通",
                                        icon = Icons.Rounded.Speed,
                                        containerColor = tokens.segmentSurface,
                                        contentColor = tokens.primaryText,
                                        enabled = !uiState.isTestingLatency,
                                        onClick = viewModel::testBaseUrlLatency,
                                        modifier = Modifier
                                            .weight(1f)
                                            .testTag("profile_test_latency_button"),
                                    )
                                    SoftActionPill(
                                        text = if (uiState.isSavingConfig) "保存中..." else "保存配置",
                                        icon = Icons.Rounded.Save,
                                        containerColor = tokens.iconBadgeBg,
                                        contentColor = tokens.iconBadgeTint,
                                        enabled = !uiState.isSavingConfig,
                                        onClick = viewModel::saveRemoteBaseUrl,
                                        modifier = Modifier
                                            .weight(1f)
                                            .testTag("profile_save_url_button"),
                                    )
                                }

                                Spacer(modifier = Modifier.height(8.dp))

                                UpdatePreferences(uiState.settings, viewModel::saveSettings)

                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    TextButton(
                                        onClick = viewModel::resetDefaultBaseUrl,
                                        enabled = !uiState.isSavingConfig,
                                        modifier = Modifier.testTag("profile_reset_url_button"),
                                    ) {
                                        Icon(
                                            imageVector = Icons.Rounded.Restore,
                                            contentDescription = null,
                                            tint = tokens.secondaryText,
                                            modifier = Modifier.size(16.dp),
                                        )
                                        Spacer(modifier = Modifier.width(4.dp))
                                        Text("恢复默认", color = tokens.secondaryText)
                                    }

                                    TextButton(
                                        onClick = { viewModel.checkAppUpdate() },
                                        enabled = !uiState.isCheckingUpdate,
                                        modifier = Modifier.testTag("profile_check_update_button"),
                                    ) {
                                        Icon(
                                            imageVector = Icons.Rounded.SystemUpdate,
                                            contentDescription = null,
                                            tint = tokens.brandPrimary,
                                            modifier = Modifier.size(16.dp),
                                        )
                                        Spacer(modifier = Modifier.width(4.dp))
                                        Text(
                                            text = if (uiState.isCheckingUpdate) "正在检查..." else "检查版本更新",
                                            color = tokens.brandPrimary,
                                        )
                                    }
                                }
                            }
                        }

                        // Preserved Account Session Card (Strict Zero-Privilege Admin UI Red Line)
                        item(key = "account_card", contentType = "account_card") {
                            val email = uiState.user?.email ?: "lin@example.com"
                            val role = uiState.user?.role ?: "user"
                            val daysLeft = uiState.user?.sessionDaysRemaining ?: 29

                            FinancialCard(contentPadding = PaddingValues(16.dp)) {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                                ) {
                                    IconBadgeCircle(
                                        icon = Icons.Rounded.AccountCircle,
                                        contentDescription = "个人账号",
                                        size = 44.dp,
                                        iconSize = 24.dp,
                                    )
                                    Column(
                                        modifier = Modifier.weight(1f),
                                        verticalArrangement = Arrangement.spacedBy(4.dp),
                                    ) {
                                        Row(
                                            verticalAlignment = Alignment.CenterVertically,
                                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                                        ) {
                                            Text(
                                                text = email,
                                                style = MaterialTheme.typography.titleMedium,
                                                color = tokens.primaryText,
                                                maxLines = 1,
                                                overflow = TextOverflow.Ellipsis,
                                                modifier = Modifier.weight(1f, fill = false),
                                            )
                                            StatusCapsule(text = role, tone = CapsuleTone.BRAND)
                                        }
                                        Text(
                                            text = "30 天单令牌会话有效 · 剩余 $daysLeft 天",
                                            style = MaterialTheme.typography.bodySmall,
                                            color = tokens.secondaryText,
                                        )
                                    }
                                }

                                Spacer(modifier = Modifier.height(14.dp))

                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                                ) {
                                    SoftActionPill(
                                        text = "修改密码",
                                        icon = Icons.Rounded.Password,
                                        containerColor = tokens.segmentSurface,
                                        contentColor = tokens.primaryText,
                                        onClick = { showChangePasswordDialog = true },
                                        modifier = Modifier
                                            .weight(1f)
                                            .testTag("profile_change_password_button"),
                                    )
                                    SoftActionPill(
                                        text = "退出登录",
                                        icon = Icons.Rounded.Logout,
                                        containerColor = tokens.segmentSurface,
                                        contentColor = tokens.secondaryText,
                                        enabled = !uiState.isSubmittingAccountAction,
                                        onClick = { viewModel.logout(onSignedOut) },
                                        modifier = Modifier
                                            .weight(1f)
                                            .testTag("profile_logout_button"),
                                    )
                                }
                            }
                        }

                        // Bottom High-Risk Action: Lightweight Dark-Red Outlined Transparent Pill Far Above Dock
                        item(key = "delete_account_action", contentType = "delete_action") {
                            Spacer(modifier = Modifier.height(8.dp))
                            Surface(
                                shape = CircleShape,
                                color = Color.Transparent,
                                border = BorderStroke(1.dp, GoogleRed.copy(alpha = 0.50f)),
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .height(48.dp)
                                    .clip(CircleShape)
                                    .testTag("profile_delete_account_button")
                                    .clickable(enabled = !uiState.isSubmittingAccountAction) {
                                        showDeleteAccountDialog = true
                                    },
                            ) {
                                Row(
                                    modifier = Modifier.fillMaxSize(),
                                    horizontalArrangement = Arrangement.Center,
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Icon(
                                        imageVector = Icons.Rounded.DeleteForever,
                                        contentDescription = null,
                                        tint = Color(0xFFF28B82),
                                        modifier = Modifier.size(18.dp),
                                    )
                                    Spacer(modifier = Modifier.width(6.dp))
                                    Text(
                                        text = "一键永久注销账号",
                                        style = MaterialTheme.typography.labelLarge,
                                        fontWeight = FontWeight.Medium,
                                        color = Color(0xFFF28B82),
                                    )
                                }
                            }
                            Spacer(modifier = Modifier.height(12.dp))
                        }
                    }
            }
        }
    }

    if (showChangePasswordDialog) {
        ChangePasswordDialog(
            isSubmitting = uiState.isSubmittingPassword,
            onDismiss = { showChangePasswordDialog = false },
            onSubmit = { oldPwd, newPwd ->
                viewModel.changePassword(oldPwd, newPwd) {
                    showChangePasswordDialog = false
                }
            },
        )
    }

    if (showKeyDialog) {
        LocalRelayKeyDialog(
            editingKey = editingKey,
            isSaving = uiState.isSavingConfig,
            onDismiss = { showKeyDialog = false },
            onSave = { name, rawKey ->
                val target = editingKey
                if (target == null) {
                    viewModel.addLocalRelayKey(name, rawKey) { showKeyDialog = false }
                } else {
                    viewModel.updateLocalRelayKey(target.id, name, rawKey.ifBlank { null }) {
                        showKeyDialog = false
                    }
                }
            },
        )
    }

    if (showDeleteAccountDialog) {
        DeleteAccountConfirmDialog(
            isSubmitting = uiState.isSubmittingAccountAction,
            onDismiss = { showDeleteAccountDialog = false },
            onConfirmDelete = {
                viewModel.deleteAccount {
                    showDeleteAccountDialog = false
                    onSignedOut()
                }
            },
        )
    }
}

@Composable
private fun QuickNavCustomizerCard(
    enabledQuickTabs: List<QuickTabId>,
    onToggleQuickTab: (QuickTabId) -> Unit,
    onResetQuickTabs: () -> Unit,
) {
    val tokens = AppThemeTokens.colors
    val totalCount = 3 + enabledQuickTabs.size
    val isAtMax = totalCount >= 5

    FinancialCard(
        liquidGlass = true,
        contentPadding = PaddingValues(16.dp),
    ) {
        // Header: Left Title, Right Count Capsule + Compact Reset Button
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                IconBadgeCircle(
                    icon = Icons.Rounded.ViewCarousel,
                    contentDescription = "底部快捷导航",
                    size = 34.dp,
                    iconSize = 18.dp,
                )
                Text(
                    text = "底部快捷导航",
                    style = MaterialTheme.typography.titleMedium,
                    color = tokens.primaryText,
                )
            }

            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                StatusCapsule(
                    text = "共 $totalCount/5 项",
                    tone = if (isAtMax) CapsuleTone.AMBER else CapsuleTone.BRAND,
                )
                val resetInteraction = remember { MutableInteractionSource() }
                Box(
                    modifier = Modifier
                        .clip(CircleShape)
                        .testTag("profile_reset_tabs_button")
                        .clickable(
                            interactionSource = resetInteraction,
                            indication = null,
                            onClick = onResetQuickTabs,
                        )
                        .padding(horizontal = 8.dp, vertical = 6.dp),
                ) {
                    Text(
                        text = "重置",
                        style = MaterialTheme.typography.labelMedium,
                        color = Color(0xFF9EA6B8),
                    )
                }
            }
        }

        Spacer(modifier = Modifier.height(12.dp))

        // Locked Fixed Area: 主页, 比价 & 我的 (compact single-row layout)
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = "固定项",
                style = MaterialTheme.typography.labelSmall,
                fontSize = 11.sp,
                color = tokens.secondaryText,
                maxLines = 1,
                softWrap = false,
            )
            LockedTabBadge(label = "主页")
            LockedTabBadge(label = "比价")
            LockedTabBadge(label = "我的")
            Spacer(modifier = Modifier.weight(1f))
            Text(
                text = "可选 0~2 项",
                style = MaterialTheme.typography.labelSmall,
                fontSize = 11.sp,
                color = tokens.secondaryText,
                maxLines = 1,
                softWrap = false,
            )
        }

        Spacer(modifier = Modifier.height(12.dp))

        // Optional Area: Clean 2x4 Equal-Width Grid (NO FlowRow, >= 36.dp height, 10.dp row gap)
        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            QuickTabGridRow(
                tabs = QuickTabRow1,
                enabledQuickTabs = enabledQuickTabs,
                isAtMax = isAtMax,
                onToggle = onToggleQuickTab,
            )
            QuickTabGridRow(
                tabs = QuickTabRow2,
                enabledQuickTabs = enabledQuickTabs,
                isAtMax = isAtMax,
                onToggle = onToggleQuickTab,
            )
        }

        if (isAtMax) {
            Spacer(modifier = Modifier.height(10.dp))
            Text(
                text = "已达上限（5/5），取消任意已选即可更换",
                style = MaterialTheme.typography.labelSmall,
                color = Color(0xFFFDD663),
            )
        }
    }
}

@Composable
private fun LockedTabBadge(label: String) {
    Row(
        modifier = Modifier
            .clip(CircleShape)
            .background(GoogleBlue.copy(alpha = 0.20f))
            .padding(horizontal = 8.dp, vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(3.dp),
    ) {
        Icon(
            imageVector = Icons.Rounded.Lock,
            contentDescription = "已锁定",
            tint = Color(0xFF8AB4F8),
            modifier = Modifier.size(11.dp),
        )
        Text(
            text = label,
            style = MaterialTheme.typography.labelSmall,
            fontSize = 11.sp,
            color = Color(0xFFEAF1FF),
            fontWeight = FontWeight.SemiBold,
            maxLines = 1,
            softWrap = false,
        )
    }
}

@Composable
private fun QuickTabGridRow(
    tabs: List<QuickTabId>,
    enabledQuickTabs: List<QuickTabId>,
    isAtMax: Boolean,
    onToggle: (QuickTabId) -> Unit,
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        tabs.forEach { tab ->
            val selected = tab in enabledQuickTabs
            val disabledByLimit = !selected && isAtMax
            val interactionSource = remember(tab) { MutableInteractionSource() }

            Box(
                modifier = Modifier
                    .weight(1f)
                    .height(38.dp)
                    .alpha(if (disabledByLimit) 0.42f else 1f)
                    .clip(CircleShape)
                    .background(
                        if (selected) {
                            GoogleBlue.copy(alpha = 0.24f)
                        } else {
                            Color.White.copy(alpha = 0.07f)
                        },
                    )
                    .testTag("quick_tab_chip_${tab.name}")
                    .clickable(
                        interactionSource = interactionSource,
                        indication = null,
                        onClick = { onToggle(tab) },
                    ),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    text = tab.label,
                    style = MaterialTheme.typography.labelLarge,
                    fontSize = 13.sp,
                    fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium,
                    color = if (selected) Color(0xFF8AB4F8) else Color(0xFFC5CCDC),
                    maxLines = 1,
                    softWrap = false,
                )
            }
        }
    }
}


@Composable
private fun LocalKeyRow(
    item: LocalRelayKey,
    onCopy: () -> Unit,
    onEdit: () -> Unit,
    onDelete: () -> Unit,
) {
    val tokens = AppThemeTokens.colors
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(tokens.segmentSurface)
            .padding(start = 12.dp, end = 6.dp, top = 8.dp, bottom = 8.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(
            modifier = Modifier.weight(1f),
            verticalArrangement = Arrangement.spacedBy(2.dp),
        ) {
            Text(
                text = item.siteName,
                style = MaterialTheme.typography.titleSmall,
                color = tokens.primaryText,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            PriceNumberText(
                text = item.maskedKey,
                fontSize = 13.sp,
                color = tokens.secondaryText,
                boldWeight = FontWeight.Medium,
            )
            Text(
                text = "添加于 ${item.createdAt}",
                style = MaterialTheme.typography.labelSmall,
                color = tokens.secondaryText.copy(alpha = 0.78f),
            )
        }

        Row(verticalAlignment = Alignment.CenterVertically) {
            IconButton(
                onClick = onCopy,
                modifier = Modifier.testTag("copy_key_${item.id}"),
            ) {
                Icon(
                    imageVector = Icons.Rounded.ContentCopy,
                    contentDescription = "复制脱敏密钥",
                    tint = tokens.brandPrimary,
                    modifier = Modifier.size(19.dp),
                )
            }
            IconButton(
                onClick = onEdit,
                modifier = Modifier.testTag("edit_key_${item.id}"),
            ) {
                Icon(
                    imageVector = Icons.Rounded.Edit,
                    contentDescription = "编辑密钥",
                    tint = tokens.secondaryText,
                    modifier = Modifier.size(19.dp),
                )
            }
            IconButton(
                onClick = onDelete,
                modifier = Modifier.testTag("delete_key_${item.id}"),
            ) {
                Icon(
                    imageVector = Icons.Rounded.DeleteOutline,
                    contentDescription = "删除密钥",
                    tint = tokens.redText,
                    modifier = Modifier.size(19.dp),
                )
            }
        }
    }
}

@Composable
private fun SoftActionPill(
    text: String,
    icon: ImageVector,
    containerColor: Color,
    contentColor: Color,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
) {
    Surface(
        shape = CircleShape,
        color = containerColor,
        modifier = modifier
            .height(46.dp)
            .clip(CircleShape)
            .clickable(enabled = enabled, onClick = onClick),
    ) {
        Row(
            modifier = Modifier
                .fillMaxSize()
                .padding(horizontal = 12.dp),
            horizontalArrangement = Arrangement.Center,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(
                imageVector = icon,
                contentDescription = null,
                tint = contentColor,
                modifier = Modifier.size(17.dp),
            )
            Spacer(modifier = Modifier.width(6.dp))
            Text(
                text = text,
                style = MaterialTheme.typography.labelLarge,
                color = contentColor,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

@Composable
private fun UpdatePreferences(settings: UpdateSettings, save: (UpdateSettings) -> Unit) {
    val accelerated = settings.mirror.isNotEmpty()
    var custom by remember(settings.mirror) {
        mutableStateOf(settings.mirror.takeUnless { it in updateMirrors }.orEmpty())
    }
    val prefix = mirrorPrefix(custom)
    val colors = AppThemeTokens.colors
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text("启动时自动检查更新", Modifier.weight(1f), color = colors.primaryText)
        Switch(settings.automatic, { save(settings.copy(automatic = it)) })
    }
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text("国内下载加速镜像", Modifier.weight(1f), color = colors.primaryText)
        Switch(accelerated, { save(settings.copy(mirror = if (it) updateMirrors.first() else "")) })
    }
    Row(
        Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        (listOf("") + updateMirrors).forEach { channel ->
            FilterChip(
                selected = settings.mirror == channel,
                onClick = { save(settings.copy(mirror = channel)) },
                label = { Text(channel.ifEmpty { "直连 GitHub" }) },
                shape = RoundedCornerShape(50),
            )
        }
    }
    if (accelerated) {
        TextField(
            value = custom,
            onValueChange = { custom = it },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
            label = { Text("自定义 HTTPS 镜像前缀") },
            isError = custom.isNotBlank() && prefix == null,
            trailingIcon = {
                TextButton(
                    enabled = prefix != null && prefix != settings.mirror,
                    onClick = { prefix?.let { save(settings.copy(mirror = it)) } },
                ) { Text("应用") }
            },
        )
        Text("当前镜像 · ${settings.mirror}", color = GoogleBlue, style = MaterialTheme.typography.bodySmall)
    } else {
        Text("直连失败时自动尝试加速镜像", color = colors.secondaryText, style = MaterialTheme.typography.bodySmall)
    }
}
