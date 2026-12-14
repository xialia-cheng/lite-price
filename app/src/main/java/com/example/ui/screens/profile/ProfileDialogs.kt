@file:OptIn(ExperimentalMaterial3Api::class)

package com.example.ui.screens.profile

import android.content.Intent
import android.net.Uri
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Visibility
import androidx.compose.material.icons.rounded.VisibilityOff
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import com.example.BuildConfig
import com.example.data.model.AppUpdateInfo
import com.example.data.model.LocalRelayKey
import com.example.ui.components.GoogleBlue
import com.example.ui.components.glassBorder
import com.example.ui.theme.AppThemeTokens
import com.example.viewmodel.ProfileUiState
import com.example.viewmodel.ProfileViewModel

@Composable
fun ChangePasswordDialog(
    isSubmitting: Boolean,
    onDismiss: () -> Unit,
    onSubmit: (oldPassword: String, newPassword: String) -> Unit,
) {
    val tokens = AppThemeTokens.colors
    var oldPassword by remember { mutableStateOf("") }
    var newPassword by remember { mutableStateOf("") }
    var visible by remember { mutableStateOf(false) }

    AlertDialog(
        onDismissRequest = { if (!isSubmitting) onDismiss() },
        containerColor = tokens.elevatedSurface,
        shape = RoundedCornerShape(14.dp),
        modifier = Modifier.glassBorder(),
        title = {
            Text(
                text = "修改登录密码",
                style = MaterialTheme.typography.titleLarge,
                color = tokens.primaryText,
            )
        },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text(
                    text = "新密码长度不少于 8 位，修改后当前单令牌会话保持有效。",
                    style = MaterialTheme.typography.bodySmall,
                    color = tokens.secondaryText,
                )
                DialogSoftField(
                    value = oldPassword,
                    onValueChange = { oldPassword = it },
                    label = "当前密码",
                    isPassword = true,
                    passwordVisible = visible,
                    onTogglePassword = { visible = !visible },
                )
                DialogSoftField(
                    value = newPassword,
                    onValueChange = { newPassword = it },
                    label = "新密码（至少 8 位）",
                    isPassword = true,
                    passwordVisible = visible,
                    onTogglePassword = { visible = !visible },
                )
            }
        },
        confirmButton = {
            Button(
                shape = RoundedCornerShape(10.dp),
                onClick = { onSubmit(oldPassword, newPassword) },
                enabled = !isSubmitting,
                colors = ButtonDefaults.buttonColors(containerColor = tokens.brandPrimary),
                modifier = Modifier.testTag("dialog_change_pwd_confirm"),
            ) {
                Text(if (isSubmitting) "提交中..." else "确认修改", color = Color.White)
            }
        },
        dismissButton = {
            TextButton(shape = RoundedCornerShape(10.dp), onClick = onDismiss, enabled = !isSubmitting) {
                Text("取消", color = tokens.secondaryText)
            }
        },
    )
}

@Composable
fun LocalRelayKeyDialog(
    editingKey: LocalRelayKey?,
    isSaving: Boolean,
    onDismiss: () -> Unit,
    onSave: (siteName: String, rawKey: String) -> Unit,
) {
    val tokens = AppThemeTokens.colors
    var siteName by remember(editingKey) { mutableStateOf(editingKey?.siteName ?: "") }
    var rawKey by remember(editingKey) { mutableStateOf("") }

    AlertDialog(
        onDismissRequest = { if (!isSaving) onDismiss() },
        containerColor = tokens.elevatedSurface,
        shape = RoundedCornerShape(14.dp),
        modifier = Modifier.glassBorder(),
        title = {
            Text(
                text = if (editingKey == null) "新增本地中转 API Key" else "编辑本地中转 API Key",
                style = MaterialTheme.typography.titleLarge,
                color = tokens.primaryText,
            )
        },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text(
                    text = "Key 仅在本机加密保存，列表和复制功能只提供脱敏内容，不上传服务器。",
                    style = MaterialTheme.typography.bodySmall,
                    color = tokens.secondaryText,
                )
                DialogSoftField(
                    value = siteName,
                    onValueChange = { siteName = it },
                    label = "中转站名称",
                )
                DialogSoftField(
                    value = rawKey,
                    onValueChange = { rawKey = it },
                    label = if (editingKey == null) "API Key" else "新 API Key（留空则保持原密钥）",
                    isPassword = true,
                )
            }
        },
        confirmButton = {
            Button(
                shape = RoundedCornerShape(10.dp),
                onClick = {
                    onSave(siteName, rawKey)
                    rawKey = ""
                },
                enabled = !isSaving,
                colors = ButtonDefaults.buttonColors(containerColor = tokens.brandPrimary),
                modifier = Modifier.testTag("dialog_save_key_confirm"),
            ) {
                Text(if (isSaving) "加密保存中..." else "本地保存", color = Color.White)
            }
        },
        dismissButton = {
            TextButton(shape = RoundedCornerShape(10.dp), onClick = onDismiss, enabled = !isSaving) {
                Text("取消", color = tokens.secondaryText)
            }
        },
    )
}

@Composable
fun DeleteAccountConfirmDialog(
    isSubmitting: Boolean,
    isDemo: Boolean,
    onDismiss: () -> Unit,
    onConfirmDelete: (String) -> Unit,
) {
    var password by remember(isDemo) { mutableStateOf("") }
    val dialogShape = RoundedCornerShape(14.dp)
    androidx.compose.ui.window.Dialog(
        onDismissRequest = { if (!isSubmitting) onDismiss() },
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .clip(dialogShape)
                .background(AppThemeTokens.colors.elevatedSurface.copy(alpha = 0.96f))
                .glassBorder(cornerRadius = 14.dp)
                .padding(22.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Text(
                text = if (isDemo) "确认注销演示账号？" else "确认永久注销账号？",
                style = MaterialTheme.typography.titleLarge,
                color = AppThemeTokens.colors.primaryText,
            )
            Text(
                text = if (isDemo) {
                    "这只会退出本机演示账号，不影响服务器上的账号。"
                } else {
                    "账号和云端个人记录将被永久删除，无法恢复。请输入当前密码确认。"
                },
                style = MaterialTheme.typography.bodyMedium,
                color = AppThemeTokens.colors.secondaryText,
            )
            if (!isDemo) {
                DialogSoftField(
                    value = password,
                    onValueChange = { password = it },
                    label = "当前密码",
                    isPassword = true,
                )
            }
            androidx.compose.foundation.layout.Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                TextButton(
                    shape = RoundedCornerShape(10.dp),
                    onClick = {
                        onConfirmDelete(password)
                        password = ""
                    },
                    enabled = !isSubmitting && (isDemo || password.isNotEmpty()),
                    modifier = Modifier
                        .weight(1f)
                        .testTag("dialog_delete_account_confirm"),
                ) {
                    Text(
                        text = if (isSubmitting) "正在注销..." else "确认注销",
                        color = AppThemeTokens.colors.redText.copy(alpha = 0.85f),
                        style = MaterialTheme.typography.labelLarge,
                    )
                }
                Button(
                    onClick = onDismiss,
                    enabled = !isSubmitting,
                    shape = RoundedCornerShape(10.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = AppThemeTokens.colors.brandPrimary,
                        contentColor = Color.White,
                    ),
                    modifier = Modifier
                        .weight(1f)
                        .testTag("dialog_delete_account_cancel"),
                ) {
                    Text(
                        text = "取消",
                        style = MaterialTheme.typography.labelLarge,
                    )
                }
            }
        }
    }
}

@Composable
private fun DialogSoftField(
    value: String,
    onValueChange: (String) -> Unit,
    label: String,
    isPassword: Boolean = false,
    passwordVisible: Boolean = false,
    onTogglePassword: (() -> Unit)? = null,
) {
    val tokens = AppThemeTokens.colors
    TextField(
        value = value,
        onValueChange = onValueChange,
        singleLine = true,
        label = { Text(label) },
        trailingIcon = if (isPassword && onTogglePassword != null) {
            {
                IconButton(onClick = onTogglePassword) {
                    Icon(
                        imageVector = if (passwordVisible) Icons.Rounded.VisibilityOff else Icons.Rounded.Visibility,
                        contentDescription = "切换密码可见性",
                        tint = tokens.secondaryText,
                    )
                }
            }
        } else {
            null
        },
        visualTransformation = if (isPassword && !passwordVisible) {
            PasswordVisualTransformation()
        } else {
            VisualTransformation.None
        },
        keyboardOptions = KeyboardOptions(
            keyboardType = if (isPassword) KeyboardType.Password else KeyboardType.Text,
        ),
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
        modifier = Modifier.fillMaxWidth(),
    )
}

@Composable
fun AppUpdateDialog(info: AppUpdateInfo, state: ProfileUiState, viewModel: ProfileViewModel) {
    val context = LocalContext.current
    val tokens = AppThemeTokens.colors
    val busy = state.downloadProgress != null || state.readyApk != null

    fun install() {
        val apk = state.readyApk ?: return
        if (!context.packageManager.canRequestPackageInstalls()) {
            viewModel.installationFailed("请允许安装未知应用后重试")
            return
        }
        try {
            val uri = FileProvider.getUriForFile(context, BuildConfig.APPLICATION_ID + ".fileprovider", apk)
            context.startActivity(Intent(Intent.ACTION_VIEW).apply {
                setDataAndType(uri, "application/vnd.android.package-archive")
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            })
            viewModel.dismissUpdate()
        } catch (e: RuntimeException) {
            viewModel.installationFailed("无法启动系统安装器")
        }
    }

    val permission = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        install()
    }
    LaunchedEffect(state.readyApk) {
        if (state.readyApk == null) return@LaunchedEffect
        if (context.packageManager.canRequestPackageInstalls()) {
            install()
        } else {
            try {
                permission.launch(Intent(
                    Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                    Uri.parse("package:" + BuildConfig.APPLICATION_ID),
                ))
            } catch (e: RuntimeException) {
                viewModel.installationFailed("请在系统设置中允许简比价安装未知应用")
            }
        }
    }
    AlertDialog(
        onDismissRequest = { if (!busy) viewModel.dismissUpdate() },
        shape = RoundedCornerShape(14.dp),
        modifier = Modifier.glassBorder(),
        containerColor = tokens.elevatedSurface.copy(alpha = 0.96f),
        title = { Text("发现新版本 v${info.latestVersion}", color = tokens.primaryText) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text("下载通道 · " + info.mirror.ifEmpty { "直连 GitHub" }, color = tokens.iconBadgeTint)
                Text(
                    info.releaseNotes.ifBlank { "暂无更新日志" },
                    modifier = Modifier.heightIn(max = 220.dp).verticalScroll(rememberScrollState()),
                    color = tokens.secondaryText,
                )
                state.downloadProgress?.let { progress ->
                    if (progress < 0f) {
                        LinearProgressIndicator(Modifier.fillMaxWidth(), color = tokens.iconBadgeTint)
                    } else {
                        LinearProgressIndicator({ progress }, Modifier.fillMaxWidth(), color = tokens.iconBadgeTint)
                        Text("已下载 ${(progress * 100).toInt()}%", color = tokens.primaryText)
                    }
                }
                state.updateError?.let { Text(it, color = tokens.redText) }
                TextButton(shape = RoundedCornerShape(10.dp), onClick = { viewModel.dismissUpdate(skip = true) }, enabled = !busy) {
                    Text("跳过此版本", color = tokens.secondaryText)
                }
            }
        },
        dismissButton = {
            TextButton(shape = RoundedCornerShape(10.dp), onClick = { viewModel.dismissUpdate() }, enabled = !busy) { Text("稍后再说") }
        },
        confirmButton = {
            Button(
                shape = RoundedCornerShape(10.dp),
                onClick = viewModel::downloadUpdate,
                enabled = !busy,
                colors = ButtonDefaults.buttonColors(containerColor = GoogleBlue),
            ) { Text(if (busy) "正在更新…" else "立即下载更新") }
        },
    )
}
