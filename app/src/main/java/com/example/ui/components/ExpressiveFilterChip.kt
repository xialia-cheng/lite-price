package com.example.ui.components

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.example.ui.theme.Accent
import com.example.ui.theme.AppThemeTokens

@Composable
fun ExpressiveFilterChip(
    label: String,
    selected: Boolean,
    accent: Accent,
    onClick: () -> Unit,
    testTag: String,
    modifier: Modifier = Modifier,
) {
    val tokens = AppThemeTokens.colors
    val palette = tokens[accent]
    val radius by animateDpAsState(if (selected) 20.dp else 8.dp, label = "chipRadius")
    val fill by animateColorAsState(if (selected) palette.container else MaterialTheme.colorScheme.surfaceContainerLowest, label = "chipFill")
    val outline by animateColorAsState(
        if (selected) Color.Transparent else MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.32f),
        label = "chipOutline",
    )
    val shape = RoundedCornerShape(radius)
    Box(
        modifier = modifier
            .heightIn(min = 36.dp)
            .clip(shape)
            .background(fill)
            .border(1.dp, outline, shape)
            .testTag(testTag)
            .selectable(selected = selected, onClick = onClick)
            .padding(horizontal = 12.dp, vertical = 6.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelLarge,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium,
            color = if (selected) palette.onContainer else MaterialTheme.colorScheme.onSurfaceVariant,
            maxLines = 1,
        )
    }
}
