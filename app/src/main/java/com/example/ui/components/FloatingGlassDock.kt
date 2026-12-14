package com.example.ui.components

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.expandHorizontally
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.scaleOut
import androidx.compose.animation.shrinkHorizontally
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

private val DockGlassSurface = Color(0xFF11151E).copy(alpha = 0.78f)
private val DockActivePillBg = Color(0xFF4285F4).copy(alpha = 0.24f)

/**
 * 165Hz Elastic Translucent Floating Glass Dock (2–5 dynamic tabs) with Anti-Click-Through.
 * - Fixed full-width capsule (horizontal 20.dp, bottom 14.dp, height 66.dp, inner padding 4.dp).
 * - Glass fill #11151E (alpha 0.78f) + cached dual-layer glassBorder.
 * - Outer clip(CircleShape) + empty clickable interceptor stops taps from bleeding into cards behind Dock.
 * - Iterates all candidate tabs (Fixed first + 8 optional + Fixed last) with AnimatedVisibility
 *   for smooth horizontal expand/shrink + scale add/remove transitions, while sliding pill animates
 *   width via animateDpAsState and offset via animateFloatAsState inside graphicsLayer.
 */
@Composable
fun FloatingGlassDock(
    allCandidateTabs: List<BottomNavTab>,
    enabledRoutes: Set<String>,
    currentRoute: String?,
    onSelectTab: (BottomNavTab) -> Unit,
    modifier: Modifier = Modifier,
) {
    val activeTabs = remember(allCandidateTabs, enabledRoutes) {
        allCandidateTabs.filter { it.route in enabledRoutes }
    }
    val activeCount = activeTabs.size.coerceAtLeast(3)
    val matchedIndex = activeTabs.indexOfFirst { it.route == currentRoute }
    val selectedIndex = if (matchedIndex >= 0) matchedIndex else 0
    val hasActiveHighlight = matchedIndex >= 0
    val density = LocalDensity.current
    val liftPx = with(density) { (-2).dp.toPx() }
    val dockBlockInteraction = remember { MutableInteractionSource() }

    Box(
        modifier = modifier
            .fillMaxWidth()
            .navigationBarsPadding()
            .padding(start = 20.dp, end = 20.dp, bottom = 14.dp),
        contentAlignment = Alignment.Center,
    ) {
        Box(
            modifier = Modifier
                .widthIn(max = 520.dp)
                .fillMaxWidth()
                .height(66.dp)
                .clip(CircleShape)
                .background(DockGlassSurface)
                .glassBorder(isCapsule = true)
                .clickable(
                    interactionSource = dockBlockInteraction,
                    indication = null,
                    onClick = {},
                )
                .padding(4.dp),
        ) {
            BoxWithConstraints(modifier = Modifier.fillMaxSize()) {
                val tabWidthDp = maxWidth / activeCount
                val tabWidthPx = constraints.maxWidth / activeCount.toFloat()

                val pillWidthDpState by animateDpAsState(
                    targetValue = tabWidthDp,
                    animationSpec = spring(
                        dampingRatio = 0.72f,
                        stiffness = 420f,
                    ),
                    label = "dockPillWidthDp",
                )
                val offsetPxState = animateFloatAsState(
                    targetValue = selectedIndex * tabWidthPx,
                    animationSpec = spring(
                        dampingRatio = 0.72f,
                        stiffness = 420f,
                    ),
                    label = "dockSliderOffsetPx",
                )

                // Elastic sliding indicator capsule
                if (hasActiveHighlight) {
                    Box(
                        modifier = Modifier
                            .width(pillWidthDpState)
                            .fillMaxHeight()
                            .graphicsLayer {
                                translationX = offsetPxState.value
                            }
                            .clip(CircleShape)
                            .background(DockActivePillBg),
                    )
                }

                Row(
                    modifier = Modifier.fillMaxSize(),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    allCandidateTabs.forEachIndexed { idx, tab ->
                        val isFixed = idx == 0 || idx == 1 || idx == allCandidateTabs.lastIndex
                        val isEnabled = isFixed || tab.route in enabledRoutes
                        val isSelected = isEnabled && currentRoute == tab.route

                        if (isFixed) {
                            DockTabItem(
                                tab = tab,
                                isSelected = isSelected,
                                isEnabled = true,
                                width = pillWidthDpState,
                                liftPx = liftPx,
                                onClick = { onSelectTab(tab) },
                            )
                        } else {
                            AnimatedVisibility(
                                visible = isEnabled,
                                enter = fadeIn() + expandHorizontally() + scaleIn(initialScale = 0.75f),
                                exit = fadeOut() + shrinkHorizontally() + scaleOut(targetScale = 0.75f),
                            ) {
                                DockTabItem(
                                    tab = tab,
                                    isSelected = isSelected,
                                    isEnabled = isEnabled,
                                    width = pillWidthDpState,
                                    liftPx = liftPx,
                                    onClick = { onSelectTab(tab) },
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun DockTabItem(
    tab: BottomNavTab,
    isSelected: Boolean,
    isEnabled: Boolean,
    width: Dp,
    liftPx: Float,
    onClick: () -> Unit,
) {
    val interactionSource = remember(tab.route) { MutableInteractionSource() }
    val iconScaleState = animateFloatAsState(
        targetValue = if (isSelected) 1.08f else 1.0f,
        animationSpec = spring(dampingRatio = 0.68f, stiffness = 460f),
        label = "dockIconScale_${tab.route}",
    )
    val iconLiftState = animateFloatAsState(
        targetValue = if (isSelected) liftPx else 0f,
        animationSpec = spring(dampingRatio = 0.68f, stiffness = 460f),
        label = "dockIconLift_${tab.route}",
    )

    Column(
        modifier = Modifier
            .width(width)
            .fillMaxHeight()
            .clip(CircleShape)
            .testTag(tab.testTag)
            .clickable(
                enabled = isEnabled,
                interactionSource = interactionSource,
                indication = null,
                onClick = onClick,
            ),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        Icon(
            imageVector = tab.icon,
            contentDescription = tab.label,
            tint = if (isSelected) GoogleBlue else Color(0xFF9EA6B8),
            modifier = Modifier
                .size(21.dp)
                .graphicsLayer {
                    val s = iconScaleState.value
                    scaleX = s
                    scaleY = s
                    translationY = iconLiftState.value
                },
        )
        Text(
            text = tab.label,
            style = MaterialTheme.typography.labelSmall,
            fontSize = 11.sp,
            fontWeight = if (isSelected) FontWeight.SemiBold else FontWeight.Medium,
            color = if (isSelected) Color(0xFFEAF1FF) else Color(0xFF8C95A8),
            maxLines = 1,
            softWrap = false,
        )
    }
}
