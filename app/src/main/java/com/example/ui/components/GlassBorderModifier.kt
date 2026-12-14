package com.example.ui.components

import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

/**
 * Dual-layer optical glass rim cached via Modifier.drawWithCache:
 * - Outer contour: 0.8.dp dark edge (#000000, alpha 0.50f)
 * - Inner highlight: 1.dp vertical specular gradient (#FFFFFF 0.28f -> 0.05f -> 0.14f)
 *
 * Never uses Modifier.blur() and caches all strokes & brushes per layout size for 165Hz frame pacing.
 */
fun Modifier.glassBorder(
    cornerRadius: Dp = 24.dp,
    isCapsule: Boolean = false,
): Modifier = this.drawWithCache {
    val outerStrokePx = 0.8.dp.toPx()
    val innerStrokePx = 1.dp.toPx()
    val outerStroke = Stroke(width = outerStrokePx)
    val innerStroke = Stroke(width = innerStrokePx)

    val outerColor = Color(0xFF000000).copy(alpha = 0.50f)
    val innerHighlightBrush = Brush.verticalGradient(
        colorStops = arrayOf(
            0.0f to Color.White.copy(alpha = 0.28f),
            0.50f to Color.White.copy(alpha = 0.05f),
            1.0f to Color.White.copy(alpha = 0.14f),
        ),
        startY = 0f,
        endY = size.height,
    )

    val baseRadiusPx = if (isCapsule) {
        size.minDimension / 2f
    } else {
        cornerRadius.toPx().coerceAtMost(size.minDimension / 2f)
    }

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
