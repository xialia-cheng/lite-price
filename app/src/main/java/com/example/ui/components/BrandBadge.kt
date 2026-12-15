package com.example.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CloudQueue
import androidx.compose.material.icons.rounded.WorkOutline
import androidx.compose.material.icons.rounded.Subscriptions
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.example.R

private val brands = mapOf(
    "Google AI Pro" to R.drawable.ic_brand_google,
    "Gemini" to R.drawable.ic_brand_gemini_color,
    "ChatGPT Plus" to R.drawable.ic_brand_openai,
    "OpenAI ChatGPT Plus" to R.drawable.ic_brand_openai,
    "Claude Pro" to R.drawable.ic_brand_claude_color,
    "Anthropic Claude Pro" to R.drawable.ic_brand_claude_color,
    "Cursor" to R.drawable.ic_brand_cursor,
    "百度网盘" to R.drawable.ic_brand_baidu,
    "WPS" to R.drawable.ic_brand_wps,
    "GitHub" to R.drawable.ic_brand_github,
    "JetBrains" to R.drawable.ic_brand_jetbrains,
    "Notion" to R.drawable.ic_brand_notion,
    "Microsoft Azure" to R.drawable.ic_brand_azure_color,
    "Azure" to R.drawable.ic_brand_azure_color,
    "AppleMusic" to R.drawable.ic_brand_applemusic,
    "Apple Music" to R.drawable.ic_brand_applemusic,
    "Figma" to R.drawable.ic_brand_figma,
    "阿里云" to R.drawable.ic_brand_alibabacloud,
)

private val monochrome = setOf(
    R.drawable.ic_brand_cursor, R.drawable.ic_brand_github, R.drawable.ic_brand_jetbrains,
    R.drawable.ic_brand_notion, R.drawable.ic_brand_anthropic, R.drawable.ic_brand_githubcopilot,
    R.drawable.ic_brand_openai,
)

@Composable
fun BrandBadge(
    title: String,
    size: Dp = 36.dp,
    iconSize: Dp = 22.dp,
    shape: Shape = RoundedCornerShape(12.dp),
) {
    val logo = brands.entries.firstOrNull { title.trimStart().startsWith(it.key, ignoreCase = true) }?.value
    val scheme = MaterialTheme.colorScheme
    Box(
        Modifier.size(size).background(scheme.surfaceContainerHigh, shape),
        contentAlignment = Alignment.Center,
    ) {
        if (logo != null) {
            Icon(
                painterResource(logo), contentDescription = null, modifier = Modifier.size(iconSize),
                tint = if (logo in monochrome) scheme.onSurface else Color.Unspecified,
            )
        } else {
            val icon = when {
                title.startsWith("夸克网盘") ||
                    title.startsWith("腾讯云") ||
                    title.startsWith("Tencent Cloud", ignoreCase = true) -> Icons.Rounded.CloudQueue
                title.startsWith("微软 365") ||
                    title.startsWith("微软365") ||
                    title.startsWith("Microsoft 365", ignoreCase = true) -> Icons.Rounded.WorkOutline
                else -> Icons.Rounded.Subscriptions
            }
            Icon(icon, contentDescription = null, modifier = Modifier.size(iconSize), tint = scheme.onSurface)
        }
    }
}
