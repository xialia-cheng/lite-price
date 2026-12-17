@file:OptIn(ExperimentalMaterial3Api::class)

package com.example.ui.screens.auth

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
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.ArrowBack
import androidx.compose.material.icons.rounded.Bolt
import androidx.compose.material.icons.rounded.ConfirmationNumber
import androidx.compose.material.icons.rounded.Email
import androidx.compose.material.icons.rounded.Key
import androidx.compose.material.icons.rounded.Lock
import androidx.compose.material.icons.rounded.MarkEmailRead
import androidx.compose.material.icons.rounded.Pin
import androidx.compose.material.icons.rounded.PriceCheck
import androidx.compose.material.icons.rounded.Shield
import androidx.compose.material.icons.rounded.Visibility
import androidx.compose.material.icons.rounded.VisibilityOff
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.BuildConfig
import com.example.ui.components.CapsuleTone
import com.example.ui.components.ElectricBluePillButton
import com.example.ui.components.FinancialCard
import com.example.ui.components.IconBadgeCircle
import com.example.ui.components.StatusCapsule
import com.example.ui.theme.AppThemeTokens
import com.example.viewmodel.AuthViewModel

@Composable
private fun DebugPreviewSkipPill(
    onSkipLogin: () -> Unit,
    modifier: Modifier = Modifier,
) {
    if (!BuildConfig.DEBUG) return
    val tokens = AppThemeTokens.colors
    Surface(
        shape = RoundedCornerShape(10.dp),
        color = tokens.iconBadgeBg,
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(10.dp))
            .testTag("debug_skip_login_pill")
            .clickable(onClick = onSkipLogin),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.Center,
        ) {
            Icon(
                imageVector = Icons.Rounded.Bolt,
                contentDescription = null,
                tint = tokens.iconBadgeTint,
                modifier = Modifier.size(18.dp),
            )
            Spacer(modifier = Modifier.width(6.dp))
            Text(
                text = "调试预览：跳过登录直接进入主界面",
                style = MaterialTheme.typography.labelLarge,
                color = tokens.iconBadgeTint,
                fontWeight = FontWeight.SemiBold,
            )
        }
    }
}

@Composable
private fun SoftInputField(
    value: String,
    onValueChange: (String) -> Unit,
    label: String,
    placeholder: String,
    leadingIcon: ImageVector,
    modifier: Modifier = Modifier,
    keyboardType: KeyboardType = KeyboardType.Text,
    isPassword: Boolean = false,
    passwordVisible: Boolean = false,
    onTogglePassword: (() -> Unit)? = null,
    testTag: String? = null,
    onDone: (() -> Unit)? = null,
    enabled: Boolean = true,
) {
    val focus = LocalFocusManager.current
    val tokens = AppThemeTokens.colors
    TextField(
        value = value,
        onValueChange = onValueChange,
        singleLine = true,
        enabled = enabled,
        label = { Text(label) },
        placeholder = { Text(placeholder, color = tokens.secondaryText.copy(alpha = 0.65f)) },
        leadingIcon = {
            Icon(
                imageVector = leadingIcon,
                contentDescription = null,
                tint = tokens.secondaryText,
                modifier = Modifier.size(20.dp),
            )
        },
        trailingIcon = if (isPassword && onTogglePassword != null) {
            {
                IconButton(
                    onClick = onTogglePassword,
                    modifier = Modifier.testTag("${testTag ?: "pwd"}_visibility_toggle"),
                ) {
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
            keyboardType = keyboardType,
            imeAction = if (onDone == null) ImeAction.Next else ImeAction.Done,
        ),
        keyboardActions = KeyboardActions(onDone = {
            focus.clearFocus()
            onDone?.invoke()
        }),
        shape = RoundedCornerShape(10.dp),
        colors = TextFieldDefaults.colors(
            focusedContainerColor = tokens.segmentSurface,
            unfocusedContainerColor = tokens.segmentSurface,
            disabledContainerColor = tokens.segmentSurface.copy(alpha = 0.6f),
            focusedIndicatorColor = Color.Transparent,
            unfocusedIndicatorColor = Color.Transparent,
            disabledIndicatorColor = Color.Transparent,
            focusedTextColor = tokens.primaryText,
            unfocusedTextColor = tokens.primaryText,
            focusedLabelColor = tokens.brandPrimary,
            unfocusedLabelColor = tokens.secondaryText,
            cursorColor = tokens.brandPrimary,
        ),
        modifier = modifier
            .fillMaxWidth()
            .then(if (testTag != null) Modifier.testTag(testTag) else Modifier),
    )
}

@Composable
internal fun ConfirmLocalDemoDialog(onConfirm: () -> Unit, onDismiss: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("切换到本地演示？") },
        text = { Text("将清空服务地址并退出远程账号。演示数据仅保存在本机，重新连接需要再次登录。") },
        confirmButton = {
            TextButton(onClick = onConfirm, modifier = Modifier.testTag("confirm_local_demo")) {
                Text("确认切换")
            }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("取消") } },
    )
}

@Composable
fun LoginScreen(
    viewModel: AuthViewModel,
    onLoginSuccess: () -> Unit,
    onNavigateToRegister: () -> Unit,
    onNavigateToReset: () -> Unit,
    onConfigureServer: (() -> Unit)? = null,
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val tokens = AppThemeTokens.colors

    val demo = viewModel.isDemo
    var email by rememberSaveable(demo) { mutableStateOf(if (demo) "lin@example.com" else "") }
    val initialPassword = if (demo) "Pass1234" else ""
    var password by remember(demo) { mutableStateOf(initialPassword) }
    var passwordVisible by remember(demo) { mutableStateOf(false) }

    LaunchedEffect(Unit) {
        viewModel.clearFeedback()
    }

    Box(modifier = Modifier.fillMaxSize()) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .statusBarsPadding()
                .navigationBarsPadding()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp)
                .padding(top = 16.dp, bottom = 96.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Column(
                modifier = Modifier.widthIn(max = 520.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                if (viewModel.canSkipLogin) {
                    DebugPreviewSkipPill(
                        onSkipLogin = { viewModel.debugSkipLogin(onLoginSuccess) },
                    )
                    Spacer(modifier = Modifier.height(8.dp))
                }

                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(14.dp),
                ) {
                    IconBadgeCircle(
                        icon = Icons.Rounded.PriceCheck,
                        contentDescription = "比价看板标识",
                        size = 56.dp,
                        iconSize = 28.dp,
                    )
                    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text(
                            text = "个人自用比价系统",
                            style = MaterialTheme.typography.headlineMedium,
                            color = tokens.primaryText,
                        )
                        StatusCapsule(
                            maxLines = 3,
                            text = "私人邀请制 · 30 天单令牌会话",
                            tone = CapsuleTone.BRAND,
                            leadingIcon = Icons.Rounded.Shield,
                        )
                    }
                }

                FinancialCard(
                    liquidGlass = true,
                    contentPadding = PaddingValues(12.dp),
                ) {
                    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                            Text(
                                text = if (demo) "本地演示" else "账号登录",
                                modifier = Modifier.weight(1f),
                                style = MaterialTheme.typography.titleLarge,
                                color = tokens.primaryText,
                            )
                            if (onConfigureServer != null) {
                                TextButton(
                                    onClick = {
                                        password = initialPassword
                                        passwordVisible = false
                                        onConfigureServer()
                                    },
                                    enabled = !uiState.isSubmitting,
                                    modifier = Modifier.testTag("login_configure_server"),
                                ) { Text("服务器设置") }
                            }
                        }

                        if (demo) {
                            Text(
                                text = "尚未配置服务器。使用真实账号前，请先打开服务器设置。演示模式不需要真实密码。",
                                style = MaterialTheme.typography.bodySmall,
                                color = tokens.secondaryText,
                            )
                        }
                        SoftInputField(
                            value = email,
                            onValueChange = { email = it },
                            label = "邮箱地址",
                            placeholder = if (viewModel.isDemo) "lin@example.com" else "请输入邮箱地址",
                            leadingIcon = Icons.Rounded.Email,
                            keyboardType = KeyboardType.Email,
                            testTag = "login_email_input",
                        )

                        SoftInputField(
                            value = password,
                            onValueChange = { password = it },
                            label = "登录密码",
                            placeholder = "请输入登录密码",
                            leadingIcon = Icons.Rounded.Lock,
                            keyboardType = KeyboardType.Password,
                            isPassword = true,
                            passwordVisible = passwordVisible,
                            onTogglePassword = { passwordVisible = !passwordVisible },
                            testTag = "login_password_input",
                            onDone = if (demo) null else ({ viewModel.login(email, password, onLoginSuccess) }),
                        )

                        if (uiState.errorMessage != null) {
                            StatusCapsule(
                                maxLines = 3,
                                text = uiState.errorMessage!!,
                                tone = CapsuleTone.RED,
                            )
                        }

                        Spacer(modifier = Modifier.height(2.dp))

                        ElectricBluePillButton(
                            text = when {
                                uiState.isSubmitting -> "正在验证会话..."
                                demo -> "进入演示模式"
                                else -> "登录"
                            },
                            onClick = { viewModel.login(email, password, onLoginSuccess) },
                            isSubmitting = uiState.isSubmitting,
                            modifier = Modifier.fillMaxWidth(),
                            testTag = "login_submit_button",
                        )

                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            TextButton(
                                onClick = onNavigateToRegister,
                                modifier = Modifier.testTag("go_register_button"),
                            ) {
                                Text(
                                    text = "使用邀请码注册",
                                    color = tokens.brandPrimary,
                                    style = MaterialTheme.typography.labelLarge,
                                )
                            }
                            TextButton(
                                onClick = onNavigateToReset,
                                modifier = Modifier.testTag("go_reset_button"),
                            ) {
                                Text(
                                    text = "邮件找回密码",
                                    color = tokens.secondaryText,
                                    style = MaterialTheme.typography.labelLarge,
                                )
                            }
                        }
                    }
                }

                FinancialCard(
                    contentPadding = PaddingValues(12.dp),
                ) {
                    Text(
                        text = "安全边界说明",
                        style = MaterialTheme.typography.titleSmall,
                        color = tokens.primaryText,
                    )
                    Spacer(modifier = Modifier.height(6.dp))
                    Text(
                        text = "私人邀请制 · 30 天单令牌会话。个人中转站 API Key 仅保存在本机加密容器，不上传至中心服务器；无推广返利及后台采集入口。",
                        style = MaterialTheme.typography.bodySmall,
                        color = tokens.secondaryText,
                    )
                }
            }
        }
    }
}

@Composable
fun RegisterScreen(
    viewModel: AuthViewModel,
    onRegisterSuccess: () -> Unit,
    onBack: () -> Unit,
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val tokens = AppThemeTokens.colors

    var email by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var confirmPassword by remember { mutableStateOf("") }
    var inviteCode by remember(viewModel.isDemo) { mutableStateOf(if (viewModel.isDemo) "INV-2026-ALPHA" else "") }
    var code by remember { mutableStateOf("") }
    var passwordVisible by remember { mutableStateOf(false) }
    val registering = uiState.isSubmitting && !uiState.isSendingRegisterCode
    val submit = {
        viewModel.registerWithInviteCode(email, password, confirmPassword, inviteCode, code, onRegisterSuccess)
    }

    LaunchedEffect(Unit) {
        viewModel.clearFeedback()
    }

    Box(modifier = Modifier.fillMaxSize()) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .statusBarsPadding()
                .navigationBarsPadding()
                .imePadding()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp)
                .padding(top = 12.dp, bottom = 96.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Column(
                modifier = Modifier.widthIn(max = 520.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    IconButton(
                        onClick = onBack,
                        modifier = Modifier
                            .clip(RoundedCornerShape(10.dp))
                            .background(tokens.cardSurface)
                            .testTag("register_back_button"),
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.ArrowBack,
                            contentDescription = "返回登录",
                            tint = tokens.primaryText,
                        )
                    }
                    Text(
                        text = "邀请码注册",
                        style = MaterialTheme.typography.headlineSmall,
                        color = tokens.primaryText,
                    )
                }

                if (viewModel.canSkipLogin) {
                    DebugPreviewSkipPill(
                        onSkipLogin = { viewModel.debugSkipLogin(onRegisterSuccess) },
                    )
                }

                FinancialCard(
                    liquidGlass = true,
                    contentPadding = PaddingValues(12.dp),
                ) {
                    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        StatusCapsule(
                            maxLines = 3,
                            text = if (viewModel.isDemo) "仅在本地演示注册流程，请勿填写真实密码。"
                            else "先填写邮箱和邀请码，注册成功后才会消耗邀请次数。",
                            tone = CapsuleTone.AMBER,
                            leadingIcon = Icons.Rounded.ConfirmationNumber,
                        )

                        SoftInputField(
                            value = email,
                            onValueChange = {
                                email = it
                                code = ""
                                viewModel.clearRegisterFeedback()
                            },
                            enabled = !uiState.isSubmitting,
                            label = "注册邮箱",
                            placeholder = if (viewModel.isDemo) "name@example.com" else "请输入邮箱地址",
                            leadingIcon = Icons.Rounded.Email,
                            keyboardType = KeyboardType.Email,
                            testTag = "register_email_input",
                        )

                        SoftInputField(
                            value = inviteCode,
                            onValueChange = {
                                inviteCode = it
                                code = ""
                                viewModel.clearRegisterFeedback()
                            },
                            enabled = !uiState.isSubmitting,
                            label = "邀请码（必填）",
                            placeholder = if (viewModel.isDemo) "如 INV-2026-ALPHA" else "请输入收到的邀请码",
                            leadingIcon = Icons.Rounded.ConfirmationNumber,
                            testTag = "register_invite_code_input",
                        )

                        val cooldown = uiState.registerCooldownSeconds
                        ElectricBluePillButton(
                            text = when {
                                uiState.isSendingRegisterCode -> "正在发送验证码..."
                                cooldown > 0 -> "重新发送 (${cooldown}s)"
                                else -> "发送验证码"
                            },
                            onClick = {
                                code = ""
                                viewModel.requestRegisterCode(email, inviteCode)
                            },
                            enabled = email.isNotBlank() && inviteCode.isNotBlank() && cooldown == 0 && !registering,
                            isSubmitting = uiState.isSendingRegisterCode,
                            leadingIcon = Icons.Rounded.MarkEmailRead,
                            modifier = Modifier.fillMaxWidth(),
                            testTag = "register_send_code_button",
                        )

                        uiState.registerNotice?.let { notice ->
                            StatusCapsule(maxLines = 3, text = notice, tone = CapsuleTone.GREEN)
                        }

                        SoftInputField(
                            value = code,
                            onValueChange = { value ->
                                if (value.length <= 6 && value.all { it in '0'..'9' }) code = value
                            },
                            label = "邮箱验证码",
                            placeholder = "请输入邮件中的 6 位验证码",
                            leadingIcon = Icons.Rounded.Pin,
                            keyboardType = KeyboardType.Number,
                            testTag = "register_verification_code_input",
                        )

                        SoftInputField(
                            value = password,
                            onValueChange = { password = it },
                            label = "设置密码（至少 8 位）",
                            placeholder = "请输入登录密码",
                            leadingIcon = Icons.Rounded.Lock,
                            keyboardType = KeyboardType.Password,
                            isPassword = true,
                            passwordVisible = passwordVisible,
                            onTogglePassword = { passwordVisible = !passwordVisible },
                            testTag = "register_password_input",
                        )

                        SoftInputField(
                            value = confirmPassword,
                            onValueChange = { confirmPassword = it },
                            label = "确认密码",
                            placeholder = "请再次输入密码",
                            leadingIcon = Icons.Rounded.Key,
                            keyboardType = KeyboardType.Password,
                            isPassword = true,
                            passwordVisible = passwordVisible,
                            onTogglePassword = { passwordVisible = !passwordVisible },
                            testTag = "register_confirm_password_input",
                            onDone = if (viewModel.isDemo) null else submit,
                        )

                        if (uiState.errorMessage != null) {
                            StatusCapsule(
                                maxLines = 3,
                                text = uiState.errorMessage!!,
                                tone = CapsuleTone.RED,
                            )
                        }

                        ElectricBluePillButton(
                            text = when {
                                registering -> "正在注册..."
                                viewModel.isDemo -> "注册并进入演示模式"
                                else -> "提交注册并进入"
                            },
                            onClick = submit,
                            enabled = !uiState.isSendingRegisterCode,
                            isSubmitting = registering,
                            modifier = Modifier.fillMaxWidth(),
                            testTag = "register_submit_button",
                        )
                    }
                }
            }
        }
    }
}

@Composable
fun ResetPasswordScreen(
    viewModel: AuthViewModel,
    onSkipToHome: () -> Unit,
    onResetComplete: () -> Unit,
    onBack: () -> Unit,
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val tokens = AppThemeTokens.colors

    var email by rememberSaveable(viewModel.isDemo) { mutableStateOf(if (viewModel.isDemo) "lin@example.com" else "") }
    var code by remember { mutableStateOf("") }
    var newPassword by remember { mutableStateOf("") }
    var passwordVisible by remember { mutableStateOf(false) }

    LaunchedEffect(Unit) {
        viewModel.clearFeedback()
    }

    Box(modifier = Modifier.fillMaxSize()) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .statusBarsPadding()
                .navigationBarsPadding()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp)
                .padding(top = 12.dp, bottom = 96.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Column(
                modifier = Modifier.widthIn(max = 520.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    IconButton(
                        onClick = onBack,
                        modifier = Modifier
                            .clip(RoundedCornerShape(10.dp))
                            .background(tokens.cardSurface)
                            .testTag("reset_back_button"),
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.ArrowBack,
                            contentDescription = "返回登录",
                            tint = tokens.primaryText,
                        )
                    }
                    Text(
                        text = "邮件找回密码",
                        style = MaterialTheme.typography.headlineSmall,
                        color = tokens.primaryText,
                    )
                }

                if (viewModel.canSkipLogin) {
                    DebugPreviewSkipPill(
                        onSkipLogin = { viewModel.debugSkipLogin(onSkipToHome) },
                    )
                }

                FinancialCard(
                    liquidGlass = true,
                    contentPadding = PaddingValues(12.dp),
                ) {
                    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Text(
                            text = "步骤 1：发送防枚举验证码",
                            style = MaterialTheme.typography.titleMedium,
                            color = tokens.primaryText,
                        )

                        SoftInputField(
                            value = email,
                            onValueChange = { email = it },
                            label = "绑定邮箱",
                            placeholder = if (viewModel.isDemo) "lin@example.com" else "请输入邮箱地址",
                            leadingIcon = Icons.Rounded.Email,
                            keyboardType = KeyboardType.Email,
                            testTag = "reset_email_input",
                        )

                        val cooldown = uiState.resetCooldownSeconds
                        ElectricBluePillButton(
                            text = when {
                                uiState.isSendingResetCode -> "正在发送验证码..."
                                cooldown > 0 -> "重新发送 (${cooldown}s)"
                                else -> "发送验证码"
                            },
                            onClick = { viewModel.sendResetCode(email) },
                            enabled = cooldown == 0 && !uiState.isResettingPassword,
                            isSubmitting = uiState.isSendingResetCode,
                            leadingIcon = Icons.Rounded.MarkEmailRead,
                            modifier = Modifier.fillMaxWidth(),
                            testTag = "reset_send_code_button",
                        )

                        if (uiState.resetNotice != null) {
                            Box(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clip(RoundedCornerShape(14.dp))
                                    .background(tokens.amberBg)
                                    .padding(12.dp),
                            ) {
                                Text(
                                    text = uiState.resetNotice!!,
                                    maxLines = 3,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = tokens.amberText,
                                )
                            }
                        }

                        Spacer(modifier = Modifier.height(4.dp))

                        Text(
                            text = "步骤 2：验证并重设密码",
                            style = MaterialTheme.typography.titleMedium,
                            color = tokens.primaryText,
                        )

                        SoftInputField(
                            value = code,
                            onValueChange = { code = it.filter { c -> c in '0'..'9' }.take(6) },
                            label = "6 位数字验证码",
                            placeholder = "请输入邮件中的 6 位验证码",
                            leadingIcon = Icons.Rounded.Pin,
                            keyboardType = KeyboardType.Number,
                            testTag = "reset_code_input",
                        )

                        SoftInputField(
                            value = newPassword,
                            onValueChange = { newPassword = it },
                            label = "新密码（至少 8 位）",
                            placeholder = "请设置新密码",
                            leadingIcon = Icons.Rounded.Lock,
                            keyboardType = KeyboardType.Password,
                            isPassword = true,
                            passwordVisible = passwordVisible,
                            onTogglePassword = { passwordVisible = !passwordVisible },
                            testTag = "reset_new_password_input",
                            onDone = { viewModel.confirmResetPassword(email, code, newPassword, onResetComplete) },
                        )

                        if (uiState.errorMessage != null) {
                            StatusCapsule(
                                maxLines = 3,
                                text = uiState.errorMessage!!,
                                tone = CapsuleTone.RED,
                            )
                        }

                        if (uiState.resetSucceeded) {
                            StatusCapsule(
                                maxLines = 3,
                                text = "密码已重置，请使用新密码登录",
                                tone = CapsuleTone.GREEN,
                            )
                        }

                        ElectricBluePillButton(
                            text = if (uiState.isResettingPassword) "正在重置密码..." else "确认重置密码",
                            onClick = {
                                viewModel.confirmResetPassword(
                                    email = email,
                                    code = code,
                                    newPassword = newPassword,
                                    onSuccess = onResetComplete,
                                )
                            },
                            enabled = !uiState.isSendingResetCode,
                            isSubmitting = uiState.isResettingPassword,
                            modifier = Modifier.fillMaxWidth(),
                            testTag = "reset_confirm_button",
                        )
                    }
                }
            }
        }
    }
}
