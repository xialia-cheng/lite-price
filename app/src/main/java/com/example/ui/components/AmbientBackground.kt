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
import androidx.compose.foundation.layout.size
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.State
import androidx.compose.runtime.key
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.unit.Dp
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

internal data class AmbientOrbSpec(
    val accent: Accent,
    val color: Color,
    val alpha: Float,
)

internal fun ambientOrbSpecs(isDark: Boolean): List<AmbientOrbSpec> = if (isDark) {
    listOf(
        AmbientOrbSpec(Accent.BLUE, GoogleBlue, 0.11f),
        AmbientOrbSpec(Accent.GREEN, GoogleGreen, 0.08f),
    )
} else {
    listOf(
        AmbientOrbSpec(Accent.BLUE, GoogleBlue, 0.13f),
        AmbientOrbSpec(Accent.GREEN, GoogleGreen, 0.13f),
        AmbientOrbSpec(Accent.RED, GoogleRed, 0.10f),
        AmbientOrbSpec(Accent.YELLOW, GoogleYellow, 0.09f),
    )
}

@Composable
fun AmbientBackground(activeRoute: String?, accent: Accent, modifier: Modifier = Modifier) {
    val dark = AppThemeTokens.colors.isDark
    val specs = ambientOrbSpecs(dark)
    val transition = rememberInfiniteTransition(label = "ambient")
    BoxWithConstraints(
        modifier.fillMaxSize().background(MaterialTheme.colorScheme.background),
        contentAlignment = Alignment.Center,
    ) {
        val bias = ((activeRoute?.hashCode() ?: 0).mod(11) - 5) * 0.025f
        val anchors = if (dark) {
            listOf(
                Offset(-0.18f + bias, -0.26f),
                Offset(0.20f - bias, 0.24f),
            )
        } else {
            listOf(
                Offset(-0.14f + bias, -0.30f),
                Offset(0.24f, -0.06f + bias),
                Offset(0.12f - bias, 0.30f),
                Offset(-0.26f, 0.10f - bias),
            )
        }
        val width = constraints.maxWidth.toFloat()
        val height = constraints.maxHeight.toFloat()
        val orbSize = if (dark) 280.dp else 300.dp
        specs.forEachIndexed { index, spec ->
            val slot = if (dark) {
                (index + accent.ordinal).mod(anchors.size)
            } else {
                (spec.accent.ordinal - accent.ordinal).mod(anchors.size)
            }
            val anchor = anchors[slot]
            key(spec.accent, dark) {
                val offset = animateOffsetAsState(
                    targetValue = Offset(anchor.x * width, anchor.y * height),
                    animationSpec = tween(600),
                    label = "orbPosition",
                )
                val phase = transition.animateFloat(
                    initialValue = index * 1.6f,
                    targetValue = index * 1.6f + TWO_PI,
                    animationSpec = infiniteRepeatable(
                        tween(16000 + index * 1800, easing = LinearEasing),
                    ),
                    label = "orbBreathing",
                )
                AmbientGlowOrb(
                    color = spec.color,
                    glowAlpha = spec.alpha,
                    orbSize = orbSize,
                    phaseState = phase,
                    offset = offset,
                )
            }
        }
    }
}

@Composable
private fun AmbientGlowOrb(
    color: Color,
    glowAlpha: Float,
    orbSize: Dp,
    phaseState: State<Float>,
    offset: State<Offset>,
) {
    Box(
        modifier = Modifier
            .size(orbSize)
            .graphicsLayer {
                val angle = phaseState.value
                translationX = offset.value.x + sin(angle) * 18.dp.toPx()
                translationY = offset.value.y + cos(angle) * 24.dp.toPx()
                alpha = 0.90f + 0.10f * sin(angle)
            }
            .drawWithCache {
                val radius = size.minDimension / 2f
                val center = Offset(size.width / 2f, size.height / 2f)
                val radialBrush = Brush.radialGradient(
                    colors = listOf(
                        color.copy(alpha = glowAlpha),
                        color.copy(alpha = glowAlpha * 0.42f),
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
