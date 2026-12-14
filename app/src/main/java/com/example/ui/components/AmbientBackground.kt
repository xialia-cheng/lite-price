package com.example.ui.components

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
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
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.example.ui.theme.AppThemeTokens
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

val GoogleBlue = Color(0xFF4285F4)
val GoogleRed = Color(0xFFEA4335)
val GoogleYellow = Color(0xFFFBBC04)
val GoogleGreen = Color(0xFF34A853)

private const val TWO_PI = (2.0 * PI).toFloat()

/**
 * 165Hz low-overdraw Google four-color ambient background.
 * - Four fixed-size (280.dp) corner glow orbs using Modifier.drawWithCache static radial gradients
 *   with explicit radius = size.minDimension / 2f (preventing hard square edges & full-screen overdraw).
 * - Slow 14–18s sinusoidal drift read strictly inside lambda Modifier.graphicsLayer { ... }
 *   so animation never triggers recomposition or relayout.
 */
@Composable
fun AmbientBackground(
    modifier: Modifier = Modifier,
    content: @Composable BoxScope.() -> Unit,
) {
    val infiniteTransition = rememberInfiniteTransition(label = "googleFourColorAmbient")

    val bluePhaseState = infiniteTransition.animateFloat(
        initialValue = 0f,
        targetValue = TWO_PI,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 15000, easing = LinearEasing),
            repeatMode = RepeatMode.Restart,
        ),
        label = "blueOrbPhase",
    )
    val redPhaseState = infiniteTransition.animateFloat(
        initialValue = 1.4f,
        targetValue = 1.4f + TWO_PI,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 16500, easing = LinearEasing),
            repeatMode = RepeatMode.Restart,
        ),
        label = "redOrbPhase",
    )
    val yellowPhaseState = infiniteTransition.animateFloat(
        initialValue = 2.8f,
        targetValue = 2.8f + TWO_PI,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 18000, easing = LinearEasing),
            repeatMode = RepeatMode.Restart,
        ),
        label = "yellowOrbPhase",
    )
    val greenPhaseState = infiniteTransition.animateFloat(
        initialValue = 4.2f,
        targetValue = 4.2f + TWO_PI,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 14200, easing = LinearEasing),
            repeatMode = RepeatMode.Restart,
        ),
        label = "greenOrbPhase",
    )

    val density = LocalDensity.current
    val driftAmplitudePx = with(density) { 26.dp.toPx() }

    Box(
        modifier = modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background),
    ) {
        // Top-Start: Google Blue (#4285F4)
        AmbientGlowOrb(
            color = GoogleBlue,
            phaseState = bluePhaseState,
            amplitudeX = driftAmplitudePx,
            amplitudeY = driftAmplitudePx * 0.85f,
            modifier = Modifier
                .align(Alignment.TopStart)
                .offset(x = (-68).dp, y = (-56).dp),
        )

        // Top-End: Google Red (#EA4335)
        AmbientGlowOrb(
            color = GoogleRed,
            phaseState = redPhaseState,
            amplitudeX = -driftAmplitudePx * 0.9f,
            amplitudeY = driftAmplitudePx * 0.95f,
            modifier = Modifier
                .align(Alignment.TopEnd)
                .offset(x = 72.dp, y = (-42).dp),
        )

        // Bottom-Start: Google Yellow (#FBBC04)
        AmbientGlowOrb(
            color = GoogleYellow,
            phaseState = yellowPhaseState,
            amplitudeX = driftAmplitudePx * 0.85f,
            amplitudeY = -driftAmplitudePx * 0.9f,
            modifier = Modifier
                .align(Alignment.BottomStart)
                .offset(x = (-64).dp, y = 58.dp),
        )

        // Bottom-End: Google Green (#34A853)
        AmbientGlowOrb(
            color = GoogleGreen,
            phaseState = greenPhaseState,
            amplitudeX = -driftAmplitudePx,
            amplitudeY = -driftAmplitudePx * 0.8f,
            modifier = Modifier
                .align(Alignment.BottomEnd)
                .offset(x = 68.dp, y = 48.dp),
        )

        content()
    }
}

@Composable
private fun AmbientGlowOrb(
    color: Color,
    phaseState: State<Float>,
    amplitudeX: Float,
    amplitudeY: Float,
    modifier: Modifier = Modifier,
    orbSize: Dp = 280.dp,
) {
    val glowAlpha = if (AppThemeTokens.colors.isDark) 0.18f else 0.10f
    Box(
        modifier = modifier
            .size(orbSize)
            .graphicsLayer {
                val angle = phaseState.value.toDouble()
                translationX = (sin(angle) * amplitudeX).toFloat()
                translationY = (cos(angle * 0.85) * amplitudeY).toFloat()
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
