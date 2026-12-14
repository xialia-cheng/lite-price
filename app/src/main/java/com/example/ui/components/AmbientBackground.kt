package com.example.ui.components

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateOffsetAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.size
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.State
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.unit.dp
import com.example.ui.theme.Accent
import com.example.ui.theme.AppThemeTokens
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

val GoogleBlue = Color(0xFF4285F4)
val GoogleRed = Color(0xFFEA4335)
val GoogleYellow = Color(0xFFFBBC04)
val GoogleGreen = Color(0xFF34A853)

private const val TWO_PI = (2.0 * PI).toFloat()

private val orbColors = mapOf(
    Accent.BLUE to GoogleBlue, Accent.RED to GoogleRed,
    Accent.YELLOW to GoogleYellow, Accent.GREEN to GoogleGreen,
)

@Composable
fun AmbientBackground(activeRoute: String?, accent: Accent, modifier: Modifier = Modifier) {
    val transition = rememberInfiniteTransition(label = "ambient")
    BoxWithConstraints(
        modifier.fillMaxSize().background(MaterialTheme.colorScheme.background),
        contentAlignment = Alignment.Center,
    ) {
        // Rotate the leading color into the upper field. Vary its position even between
        // destinations with the same accent. Coordinates are fractions from screen center.
        val bias = ((activeRoute?.hashCode() ?: 0).mod(11) - 5) * 0.025f
        val anchors = listOf(
            Offset(-0.12f + bias, -0.30f), Offset(0.24f, -0.06f + bias),
            Offset(0.10f - bias, 0.30f), Offset(-0.26f, 0.10f - bias),
        )
        val width = constraints.maxWidth.toFloat()
        val height = constraints.maxHeight.toFloat()
        orbColors.forEach { (key, color) ->
            val slot = (key.ordinal - accent.ordinal).mod(anchors.size)
            val anchor = anchors[slot]
            val offset = animateOffsetAsState(
                Offset(anchor.x * width, anchor.y * height), tween(1100), label = "orbPosition"
            )
            val phase = transition.animateFloat(
                initialValue = key.ordinal * 1.4f,
                targetValue = key.ordinal * 1.4f + TWO_PI,
                animationSpec = infiniteRepeatable(tween(14500 + key.ordinal * 1300, easing = LinearEasing)),
                label = "orbBreathing",
            )
            AmbientGlowOrb(color, phase, offset)
        }
    }
}

@Composable
private fun AmbientGlowOrb(color: Color, phaseState: State<Float>, offset: State<Offset>) {
    val dark = AppThemeTokens.colors.isDark
    val orbSize = if (dark) 280.dp else 320.dp
    val glowAlpha = 0.18f
    Box(
        modifier = Modifier
            .size(orbSize)
            .graphicsLayer {
                val angle = phaseState.value
                translationX = offset.value.x + sin(angle) * 22.dp.toPx()
                translationY = offset.value.y + cos(angle) * 28.dp.toPx()
                alpha = 0.89f + 0.11f * sin(angle)
            }
            .drawWithCache {
                val radius = size.minDimension / 2f
                val center = Offset(size.width / 2f, size.height / 2f)
                val radialBrush = Brush.radialGradient(
                    colors = listOf(
                        color.copy(alpha = glowAlpha),
                        color.copy(alpha = glowAlpha * 0.45f),
                        Color.Transparent,
                    ),
                    center = center,
                    radius = radius,
                )
                onDrawBehind {
                    drawCircle(
                        brush = radialBrush,
                        radius = radius,
                        center = center,
                    )
                }
            },
    )
}
