package com.example.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CloudQueue
import androidx.compose.material.icons.rounded.Code
import androidx.compose.material.icons.rounded.LocalMall
import androidx.compose.material.icons.rounded.Memory
import androidx.compose.material.icons.rounded.Palette
import androidx.compose.material.icons.rounded.PlayCircle
import androidx.compose.material.icons.rounded.Public
import androidx.compose.material.icons.rounded.SportsEsports
import androidx.compose.material.icons.rounded.Subscriptions
import androidx.compose.material.icons.rounded.WorkOutline
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.example.R
import com.example.ui.theme.Accent
import com.example.ui.theme.AppThemeTokens

private val brands = mapOf(
    "Google AI Pro" to R.drawable.ic_brand_google,
    "Gemini" to R.drawable.ic_brand_gemini_color,
    "ChatGPT" to R.drawable.ic_brand_openai,
    "OpenAI ChatGPT" to R.drawable.ic_brand_openai,
    "Claude" to R.drawable.ic_brand_claude_color,
    "Anthropic Claude" to R.drawable.ic_brand_claude_color,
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

internal fun categoryBadge(title: String, category: String) = when {
    title.startsWith("夸克网盘") || title.startsWith("腾讯云") ||
        title.startsWith("Tencent Cloud", ignoreCase = true) -> Icons.Rounded.CloudQueue to Accent.BLUE
    title.startsWith("微软 365") || title.startsWith("微软365") ||
        title.startsWith("Microsoft 365", ignoreCase = true) || title.startsWith("Microsoft365", ignoreCase = true) -> Icons.Rounded.WorkOutline to Accent.GREEN
    else -> when (category) {
        "开发工具" -> Icons.Rounded.Code to Accent.BLUE
        "设计创作" -> Icons.Rounded.Palette to Accent.RED
        "影音", "影音娱乐" -> Icons.Rounded.PlayCircle to Accent.RED
        "网盘", "网盘会员", "云服务" -> Icons.Rounded.CloudQueue to Accent.BLUE
        "办公", "办公效率" -> Icons.Rounded.WorkOutline to Accent.GREEN
        "生活", "生活会员", "会员订阅", "校园生活" -> Icons.Rounded.LocalMall to Accent.YELLOW
        "游戏" -> Icons.Rounded.SportsEsports to Accent.GREEN
        "域名" -> Icons.Rounded.Public to Accent.BLUE
        "云算力", "VPS", "AI 算力", "硬件" -> Icons.Rounded.Memory to Accent.YELLOW
        "订阅", "AI订阅", "AI 订阅" -> Icons.Rounded.Subscriptions to Accent.RED
        else -> null
    }
}

@Composable
fun BrandBadge(
    title: String,
    size: Dp = 36.dp,
    iconSize: Dp = 22.dp,
    shape: Shape = RoundedCornerShape(12.dp),
    category: String = "",
) {
    val logo = remember(title) {
        val name = title.trimStart()
        brands.entries.firstOrNull { name.startsWith(it.key, ignoreCase = true) }?.value
    }
    val fallback = remember(title, category) { if (logo == null) categoryBadge(title, category) else null }
    val palette = fallback?.let { AppThemeTokens.colors[it.second] }
    val scheme = MaterialTheme.colorScheme
    Box(
        Modifier.size(size).background(palette?.container ?: scheme.surfaceContainerHigh, shape),
        contentAlignment = Alignment.Center,
    ) {
        if (logo != null) {
            Icon(
                painterResource(logo), contentDescription = null, modifier = Modifier.size(iconSize),
                tint = if (logo in monochrome) scheme.onSurface else Color.Unspecified,
            )
        } else {
            Icon(
                imageVector = fallback?.first ?: Icons.Rounded.Subscriptions,
                contentDescription = null,
                modifier = Modifier.size(iconSize),
                tint = palette?.onContainer ?: scheme.onSurface,
            )
        }
    }
}
