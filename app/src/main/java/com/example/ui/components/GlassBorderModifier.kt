package com.example.ui.components

import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.drawOutline
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.example.ui.theme.AppThemeTokens

@Composable
fun Modifier.glassBorder(cornerRadius: Dp = 14.dp): Modifier {
    val tokens = AppThemeTokens.colors
    val outerColor = if (tokens.isDark) Color.Black.copy(alpha = 0.5f) else tokens.primaryText.copy(alpha = 0.1f)
    val edge = tokens.glassHighlightEdge
    return drawWithCache {
        val outerStrokePx = 0.8.dp.toPx()
        val innerStrokePx = 1.dp.toPx()
        val outerStroke = Stroke(width = outerStrokePx)
        val innerStroke = Stroke(width = innerStrokePx)

        val innerHighlightBrush = Brush.verticalGradient(
            colors = listOf(edge, edge.copy(alpha = edge.alpha * 0.18f), edge.copy(alpha = edge.alpha * 0.5f)),
            endY = size.height,
        )
        val baseRadiusPx = cornerRadius.toPx().coerceAtMost(size.minDimension / 2f)
        val outerHalf = outerStrokePx / 2f
        val outerTopLeft = Offset(outerHalf, outerHalf)
        val outerRectSize = Size(
            width = (size.width - outerStrokePx).coerceAtLeast(0f),
            height = (size.height - outerStrokePx).coerceAtLeast(0f),
        )
        val outerCorner = CornerRadius(
            x = (baseRadiusPx - outerHalf).coerceAtLeast(0f),
            y = (baseRadiusPx - outerHalf).coerceAtLeast(0f),
        )

        val innerInset = outerStrokePx + innerStrokePx / 2f
        val innerTopLeft = Offset(innerInset, innerInset)
        val innerRectSize = Size(
            width = (size.width - innerInset * 2f).coerceAtLeast(0f),
            height = (size.height - innerInset * 2f).coerceAtLeast(0f),
        )
        val innerCorner = CornerRadius(
            x = (baseRadiusPx - innerInset).coerceAtLeast(0f),
            y = (baseRadiusPx - innerInset).coerceAtLeast(0f),
        )

        onDrawWithContent {
            drawContent()
            drawRoundRect(
                color = outerColor,
                topLeft = outerTopLeft,
                size = outerRectSize,
                cornerRadius = outerCorner,
                style = outerStroke,
            )
            drawRoundRect(
                brush = innerHighlightBrush,
                topLeft = innerTopLeft,
                size = innerRectSize,
                cornerRadius = innerCorner,
                style = innerStroke,
            )
        }
    }
}

/** Keep both glass strokes on the actual shape, including asymmetric or percentage corners. */
@Composable
internal fun Modifier.glassBorder(shape: Shape): Modifier {
    val tokens = AppThemeTokens.colors
    val outerColor = if (tokens.isDark) Color.Black.copy(alpha = 0.5f) else tokens.primaryText.copy(alpha = 0.1f)
    val edge = tokens.glassHighlightEdge
    return drawWithCache {
        val outerStrokePx = 0.8.dp.toPx()
        val innerStrokePx = 1.dp.toPx()
        val outerInset = outerStrokePx / 2f
        val innerInset = outerStrokePx + innerStrokePx / 2f
        val outerOutline = shape.createOutline(
            Size((size.width - 2f * outerInset).coerceAtLeast(0f), (size.height - 2f * outerInset).coerceAtLeast(0f)),
            layoutDirection,
            this,
        )
        val innerOutline = shape.createOutline(
            Size((size.width - 2f * innerInset).coerceAtLeast(0f), (size.height - 2f * innerInset).coerceAtLeast(0f)),
            layoutDirection,
            this,
        )
        val highlight = Brush.verticalGradient(
            colors = listOf(edge, edge.copy(alpha = edge.alpha * 0.18f), edge.copy(alpha = edge.alpha * 0.5f)),
            endY = size.height,
        )
        onDrawWithContent {
            drawContent()
            translate(outerInset, outerInset) {
                drawOutline(outerOutline, color = outerColor, style = Stroke(width = outerStrokePx))
            }
            translate(innerInset, innerInset) {
                drawOutline(innerOutline, brush = highlight, style = Stroke(width = innerStrokePx))
            }
        }
    }
}
