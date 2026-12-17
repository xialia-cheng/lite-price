@file:OptIn(ExperimentalMaterial3Api::class)

package com.example.ui.screens.profile

import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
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
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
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
import com.example.data.model.AppThemeMode
import com.example.data.model.LocalRelayKey
import com.example.data.repository.UpdateSettings
import com.example.data.repository.mirrorPrefix
import com.example.data.repository.updateMirrors
import com.example.ui.components.CapsuleTone
import com.example.ui.components.ExpressiveFilterChip
import com.example.ui.components.FilterChipGroup
import com.example.ui.components.FinancialCard
import com.example.ui.components.GoogleRed
import com.example.ui.components.IconBadgeCircle
import com.example.ui.components.PriceNumberText
import com.example.ui.components.StatusCapsule
import com.example.ui.components.ThemedGlassSnackbarHost
import com.example.ui.screens.auth.ConfirmLocalDemoDialog
import com.example.ui.theme.Accent
import com.example.ui.theme.AppThemeTokens
import com.example.viewmodel.ProfileViewModel
import kotlinx.coroutines.launch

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

    var confirmLocalDemo by remember { mutableStateOf(false) }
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
                        .statusBarsPadding()
                        .navigationBarsPadding(),
                    contentPadding = PaddingValues(
                        start = 16.dp,
                        end = 16.dp,
                        top = 12.dp,
                        bottom = 112.dp,
                    ),
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                        // Unified Large Header matching Compare & Student screens
                        item(key = "profile_header", contentType = "header") {
                            Column {
                                Text(
                                    text = "个人中心",
                                    style = MaterialTheme.typography.headlineMedium,
                                    color = tokens.primaryText,
                                )
                                TextButton(
                                    shape = RoundedCornerShape(10.dp),
                                    onClick = { viewModel.checkAppUpdate() },
                                    enabled = !uiState.isCheckingUpdate,
                                ) {
                                    val action = if (uiState.isCheckingUpdate) "正在检查…" else "检查更新"
                                    Text("当前版本 v${BuildConfig.VERSION_NAME} · $action")
                                }
                            }
                        }

                        item(key = "theme_settings") {
                            FinancialCard {
                                Text("外观主题", style = MaterialTheme.typography.titleMedium, color = tokens.primaryText)
                                Spacer(Modifier.height(8.dp))
                                FilterChipGroup(
                                    options = listOf("跟随系统", "浅色", "深色"),
                                    selectedIndex = uiState.themeMode.ordinal,
                                    onSelected = { viewModel.setThemeMode(AppThemeMode.entries[it]) },
                                    testTagPrefix = "profile_theme_mode",
                                )
                            }
                        }

                        // Card 2: Appearance & Dual Font Mode Switcher
                        item(key = "font_settings_card", contentType = "font_card") {
                            FinancialCard(contentPadding = PaddingValues(12.dp)) {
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

                                FilterChipGroup(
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

                                Column(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clip(RoundedCornerShape(14.dp))
                                        .background(tokens.segmentSurface)
                                        .padding(horizontal = 14.dp, vertical = 10.dp),
                                    verticalArrangement = Arrangement.spacedBy(4.dp),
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
                            FinancialCard(contentPadding = PaddingValues(12.dp)) {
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
                                        shape = RoundedCornerShape(10.dp),
                                        color = tokens.iconBadgeBg,
                                        modifier = Modifier
                                            .clip(RoundedCornerShape(10.dp))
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
                                        text = "仅在本机加密保存（Android Keystore · AES-GCM），不上传服务器",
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
                            FinancialCard(contentPadding = PaddingValues(12.dp)) {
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
                                    placeholder = { Text("留空使用本地演示，远程仅限 HTTPS") },
                                    shape = RoundedCornerShape(10.dp),
                                    colors = serverFieldColors(),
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
                                        onClick = {
                                            if (uiState.remoteBaseUrlInput.isBlank()) confirmLocalDemo = true
                                            else viewModel.saveRemoteBaseUrl()
                                        },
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
                                        shape = RoundedCornerShape(10.dp),
                                        onClick = { confirmLocalDemo = true },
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
                                        shape = RoundedCornerShape(10.dp),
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
                            val email = uiState.user?.email ?: "暂无账号信息"
                            val role = uiState.user?.role
                            val daysLeft = uiState.user?.sessionDaysRemaining

                            FinancialCard(contentPadding = PaddingValues(12.dp)) {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                                ) {
                                    IconBadgeCircle(
                                        icon = Icons.Rounded.AccountCircle,
                                        contentDescription = "个人账号",
                                        size = 36.dp,
                                        iconSize = 18.dp,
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
                                            role?.let { StatusCapsule(text = it, tone = CapsuleTone.BRAND) }
                                        }
                                        Text(
                                            text = daysLeft?.let { "30 天单令牌会话有效 · 剩余 $it 天" } ?: "暂无会话信息",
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

                        // Account deletion
                        item(key = "delete_account_action", contentType = "delete_action") {
                            Spacer(modifier = Modifier.height(8.dp))
                            Surface(
                                shape = RoundedCornerShape(10.dp),
                                color = Color.Transparent,
                                border = BorderStroke(1.dp, GoogleRed.copy(alpha = 0.50f)),
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .height(48.dp)
                                    .clip(RoundedCornerShape(10.dp))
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
                                        tint = AppThemeTokens.colors.redText,
                                        modifier = Modifier.size(18.dp),
                                    )
                                    Spacer(modifier = Modifier.width(6.dp))
                                    Text(
                                        text = if (viewModel.isDemo) "注销演示账号" else "永久注销账号",
                                        style = MaterialTheme.typography.labelLarge,
                                        fontWeight = FontWeight.Medium,
                                        color = AppThemeTokens.colors.redText,
                                    )
                                }
                            }
                            Spacer(modifier = Modifier.height(12.dp))
                        }
                    }
            }
        }
    }

    if (confirmLocalDemo) {
        ConfirmLocalDemoDialog(
            onConfirm = {
                confirmLocalDemo = false
                viewModel.resetDefaultBaseUrl()
            },
            onDismiss = { confirmLocalDemo = false },
        )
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
            isDemo = viewModel.isDemo,
            onDismiss = { showDeleteAccountDialog = false },
            onConfirmDelete = { password ->
                viewModel.deleteAccount(password) {
                    showDeleteAccountDialog = false
                    onSignedOut()
                }
            },
        )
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
            .clip(RoundedCornerShape(14.dp))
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
        shape = RoundedCornerShape(10.dp),
        color = containerColor,
        modifier = modifier
            .height(46.dp)
            .alpha(if (enabled) 1f else 0.5f)
            .clip(RoundedCornerShape(10.dp))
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
private fun serverFieldColors() = AppThemeTokens.colors.let { tokens ->
    TextFieldDefaults.colors(
        focusedContainerColor = tokens.segmentSurface,
        unfocusedContainerColor = tokens.segmentSurface,
        focusedIndicatorColor = Color.Transparent,
        unfocusedIndicatorColor = Color.Transparent,
        focusedTextColor = tokens.primaryText,
        unfocusedTextColor = tokens.primaryText,
        focusedLabelColor = tokens.brandPrimary,
        unfocusedLabelColor = tokens.secondaryText,
        cursorColor = tokens.brandPrimary,
    )
}

@Composable
internal fun UpdatePreferences(settings: UpdateSettings, save: (UpdateSettings) -> Unit) {
    val accelerated = settings.mirror.isNotEmpty()
    var custom by remember(settings.mirror) {
        mutableStateOf(settings.mirror.takeUnless { it in updateMirrors }.orEmpty())
    }
    var editingCustom by remember(settings.mirror) {
        mutableStateOf(accelerated && settings.mirror !in updateMirrors)
    }
    val prefix = mirrorPrefix(custom)
    val pending = editingCustom && prefix != null && prefix != settings.mirror
    val colors = AppThemeTokens.colors
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text("启动时自动检查更新", Modifier.weight(1f), color = colors.primaryText)
        Switch(settings.automatic, { save(settings.copy(automatic = it)) })
    }
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text("国内下载加速镜像", Modifier.weight(1f), color = colors.primaryText)
        Switch(accelerated, {
            editingCustom = false
            save(settings.copy(mirror = if (it) updateMirrors.first() else ""))
        })
    }
    val options = listOf("") + updateMirrors + listOf(null)
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        options.chunked(2).forEachIndexed { rowIndex, channels ->
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                channels.forEachIndexed { columnIndex, channel ->
                    ExpressiveFilterChip(
                        modifier = Modifier.weight(1f),
                        selected = if (channel == null) editingCustom else !editingCustom && settings.mirror == channel,
                        onClick = {
                            editingCustom = channel == null
                            if (channel != null) save(settings.copy(mirror = channel))
                        },
                        label = when (channel) {
                            null -> "自定义"
                            "" -> "直连 GitHub"
                            else -> channel.removePrefix("https://").trimEnd('/')
                        },
                        accent = Accent.BLUE,
                        testTag = if (channel == null) "mirror_custom" else "mirror_" + (rowIndex * 2 + columnIndex),
                    )
                }
            }
        }
    }
    if (editingCustom) {
        Spacer(Modifier.height(8.dp))
        TextField(
            value = custom,
            shape = RoundedCornerShape(10.dp),
            colors = serverFieldColors(),
            onValueChange = { custom = it },
            singleLine = true,
            modifier = Modifier.fillMaxWidth().testTag("mirror_custom_input"),
            label = { Text("自定义 HTTPS 镜像前缀") },
            isError = custom.isNotBlank() && prefix == null,
            trailingIcon = {
                TextButton(
                    shape = RoundedCornerShape(10.dp),
                    enabled = pending,
                    modifier = Modifier.testTag("mirror_apply"),
                    onClick = { prefix?.let { save(settings.copy(mirror = it)) } },
                ) { Text("应用") }
            },
        )
        Spacer(Modifier.height(8.dp))
    }
    if (pending) {
        Text("待应用（点击右侧「应用」生效）", modifier = Modifier.padding(top = 10.dp, bottom = 4.dp), color = colors.iconBadgeTint, style = MaterialTheme.typography.bodySmall)
    } else if (accelerated) {
        Text("当前镜像 · ${settings.mirror}", modifier = Modifier.padding(top = 10.dp, bottom = 4.dp), color = colors.iconBadgeTint, style = MaterialTheme.typography.bodySmall)
    } else {
        Text("直连检查更新失败时自动尝试加速镜像", modifier = Modifier.padding(top = 10.dp, bottom = 4.dp), color = colors.secondaryText, style = MaterialTheme.typography.bodySmall)
    }
}
