package com.example.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.example.ui.theme.Accent
import com.example.ui.theme.AppThemeTokens

/** The first option clears this filter; collapse it back to its short label. */
@Composable
internal fun <T> CompactFilterMenu(
    label: String,
    options: Map<String, T>,
    selected: T,
    onSelect: (T) -> Unit,
    modifier: Modifier = Modifier,
) {
    var expanded by remember { mutableStateOf(false) }
    val palette = AppThemeTokens.colors[Accent.BLUE]
    val current = options.entries.firstOrNull { it.value == selected }?.key ?: label
    val caption = if (current == options.keys.firstOrNull()) label else current
    Box {
        Box(
            modifier
                .heightIn(min = 36.dp)
                .clip(CircleShape)
                .background(palette.container)
                .semantics { stateDescription = current }
                .clickable(role = Role.Button, onClickLabel = "选择$label") { expanded = true }
                .padding(horizontal = 12.dp, vertical = 6.dp),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = "$caption ▾",
                style = MaterialTheme.typography.labelLarge,
                fontWeight = FontWeight.SemiBold,
                color = palette.onContainer,
                maxLines = 1,
            )
        }
        DropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
            options.forEach { (option, value) ->
                DropdownMenuItem(
                    text = { Text(option) },
                    trailingIcon = {
                        if (value == selected) Icon(Icons.Rounded.Check, contentDescription = "已选")
                    },
                    onClick = {
                        expanded = false
                        onSelect(value)
                    },
                )
            }
        }
    }
}
