package com.example.ui.components

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.Animatable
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
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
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
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.util.VelocityTracker
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.ui.theme.AppThemeTokens
import dev.chrisbanes.haze.HazeState
import dev.chrisbanes.haze.HazeStyle
import dev.chrisbanes.haze.HazeTint
import dev.chrisbanes.haze.hazeEffect
import kotlin.math.abs
import kotlin.math.roundToInt
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.launch

@Composable
fun FloatingGlassDock(
    allCandidateTabs: List<BottomNavTab>,
    enabledRoutes: Set<String>,
    currentRoute: String?,
    onSelectTab: (BottomNavTab) -> Unit,
    modifier: Modifier = Modifier,
    hazeState: HazeState? = null,
) {
    val tokens = AppThemeTokens.colors
    val surface by animateColorAsState(tokens.elevatedSurface, label = "dockGlass")
    val glassTint by animateColorAsState(
        tokens.elevatedSurface.copy(alpha = 0.72f),
        label = "dockGlassTint",
    )
    val fallbackTintColor by animateColorAsState(
        tokens.elevatedSurface.copy(alpha = 0.95f),
        label = "dockFallbackTint",
    )
    val background = MaterialTheme.colorScheme.background
    val hazeStyle = remember(glassTint, fallbackTintColor, background) {
        HazeStyle(
            backgroundColor = background,
            tint = HazeTint(glassTint),
            blurRadius = 8.dp,
            noiseFactor = 0f,
            fallbackTint = HazeTint(fallbackTintColor),
        )
    }
    val activeTabs = remember(allCandidateTabs, enabledRoutes) {
        allCandidateTabs.filter { it.isFixed || it.route in enabledRoutes }
    }
    val activeCount = activeTabs.size.coerceAtLeast(1)
    val matchedIndex = activeTabs.indexOfFirst { it.route == currentRoute }
    val selectedIndex = if (matchedIndex >= 0) matchedIndex else 0
    val density = LocalDensity.current
    val liftPx = with(density) { (-2).dp.toPx() }
    val scope = rememberCoroutineScope()
    val haptics = LocalHapticFeedback.current
    val latestSelectedIndex by rememberUpdatedState(selectedIndex)
    val latestOnSelectTab by rememberUpdatedState(onSelectTab)

    Box(
        modifier = modifier
            .fillMaxWidth()
            .background(Brush.verticalGradient(listOf(Color.Transparent, MaterialTheme.colorScheme.background)))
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
                .then(
                    if (hazeState != null) {
                        Modifier.hazeEffect(state = hazeState, style = hazeStyle)
                    } else {
                        Modifier.background(surface)
                    },
                )
                .glassBorder(cornerRadius = 33.dp)
                .padding(4.dp),
        ) {
            BoxWithConstraints(modifier = Modifier.fillMaxSize()) {
                val tabWidthDp = maxWidth / activeCount
                val tabWidthPx = constraints.maxWidth / activeCount.toFloat()
                val maxOffsetPx = ((activeCount - 1).coerceAtLeast(0)) * tabWidthPx

                var dragOffsetPx by remember(activeTabs, tabWidthPx) { mutableStateOf<Float?>(null) }
                val indicatorOffsetPx = remember { Animatable(selectedIndex * tabWidthPx) }
                var initializedWidth by remember { mutableStateOf(false) }

                LaunchedEffect(selectedIndex, tabWidthPx, activeCount) {
                    if (dragOffsetPx == null) {
                        val target = (selectedIndex * tabWidthPx).coerceIn(0f, maxOffsetPx)
                        if (!initializedWidth || tabWidthPx <= 0f) {
                            indicatorOffsetPx.snapTo(target)
                            if (tabWidthPx > 0f) initializedWidth = true
                        } else {
                            indicatorOffsetPx.animateTo(
                                targetValue = target,
                                animationSpec = spring(
                                    dampingRatio = 0.85f,
                                    stiffness = 900f,
                                ),
                            )
                        }
                    }
                }

                val currentDrag = dragOffsetPx
                val visualIndex = if (currentDrag != null && tabWidthPx > 0f) {
                    (currentDrag / tabWidthPx).roundToInt().coerceIn(0, activeCount - 1)
                } else {
                    matchedIndex
                }
                val visualActiveTab = activeTabs.getOrNull(visualIndex)
                val palette = visualActiveTab?.let { tokens[it.accent] } ?: tokens.blue
                val highlight by animateColorAsState(
                    palette.tint.copy(alpha = if (tokens.isDark) 0.17f else 0.12f),
                    label = "dockHighlight",
                )
                val hasActiveHighlight = visualIndex >= 0

                val pillWidthDpState by animateDpAsState(
                    targetValue = tabWidthDp,
                    animationSpec = spring(
                        dampingRatio = 0.85f,
                        stiffness = 900f,
                    ),
                    label = "dockPillWidthDp",
                )

                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .testTag("floating_glass_dock")
                        .pointerInput(activeTabs, tabWidthPx) {
                            if (activeCount <= 1 || tabWidthPx <= 0f) return@pointerInput
                            val velocityTracker = VelocityTracker()
                            var startIndex = latestSelectedIndex
                            var lastCrossedIndex = startIndex
                            var totalDragPx = 0f

                            fun settle(commitFlick: Boolean) {
                                val releaseOffset = dragOffsetPx ?: return
                                val velocityX = velocityTracker.calculateVelocity().x
                                val nearest = (releaseOffset / tabWidthPx).roundToInt().coerceIn(0, activeCount - 1)
                                val targetIndex = if (
                                    commitFlick &&
                                    nearest == startIndex &&
                                    abs(velocityX) >= 350f &&
                                    abs(totalDragPx) >= tabWidthPx * 0.12f
                                ) {
                                    (startIndex + if (velocityX > 0f) 1 else -1).coerceIn(0, activeCount - 1)
                                } else {
                                    nearest
                                }
                                val targetOffset = (targetIndex * tabWidthPx).coerceIn(0f, maxOffsetPx)
                                scope.launch(start = CoroutineStart.UNDISPATCHED) {
                                    indicatorOffsetPx.snapTo(releaseOffset)
                                    dragOffsetPx = null
                                    indicatorOffsetPx.animateTo(
                                        targetValue = targetOffset,
                                        animationSpec = spring(
                                            dampingRatio = 0.85f,
                                            stiffness = 900f,
                                        ),
                                    )
                                }
                                if (targetIndex != latestSelectedIndex) {
                                    activeTabs.getOrNull(targetIndex)?.let(latestOnSelectTab)
                                }
                            }

                            detectHorizontalDragGestures(
                                onDragStart = {
                                    scope.launch(start = CoroutineStart.UNDISPATCHED) {
                                        indicatorOffsetPx.stop()
                                    }
                                    startIndex = latestSelectedIndex
                                    lastCrossedIndex = startIndex
                                    totalDragPx = 0f
                                    velocityTracker.resetTracking()
                                    dragOffsetPx = (startIndex * tabWidthPx).coerceIn(0f, maxOffsetPx)
                                },
                                onDragEnd = { settle(commitFlick = true) },
                                onDragCancel = { settle(commitFlick = false) },
                                onHorizontalDrag = { change, dragAmount ->
                                    change.consume()
                                    velocityTracker.addPosition(change.uptimeMillis, change.position)
                                    totalDragPx += dragAmount
                                    val nextOffset = ((dragOffsetPx ?: (startIndex * tabWidthPx)) + dragAmount)
                                        .coerceIn(0f, maxOffsetPx)
                                    dragOffsetPx = nextOffset
                                    val crossed = (nextOffset / tabWidthPx).roundToInt().coerceIn(0, activeCount - 1)
                                    if (crossed != lastCrossedIndex) {
                                        lastCrossedIndex = crossed
                                        haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                                    }
                                },
                            )
                        },
                ) {
                    // Elastic sliding indicator
                    if (hasActiveHighlight) {
                        Box(
                            modifier = Modifier
                                .width(pillWidthDpState)
                                .fillMaxHeight()
                                .graphicsLayer {
                                    translationX = dragOffsetPx ?: indicatorOffsetPx.value
                                }
                                .clip(CircleShape)
                                .background(highlight),
                        )
                    }

                    Row(
                        modifier = Modifier.fillMaxSize(),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        allCandidateTabs.forEach { tab ->
                            val isEnabled = tab.isFixed || tab.route in enabledRoutes
                            val isSelected = isEnabled && (
                                if (currentDrag != null) {
                                    visualActiveTab?.route == tab.route
                                } else {
                                    currentRoute == tab.route
                                }
                            )

                            if (tab.isFixed) {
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
    val tokens = AppThemeTokens.colors
    val tint by animateColorAsState(
        if (isSelected) tokens[tab.accent].onContainer else tokens.secondaryText,
        label = "dockTabTint",
    )
    val interactionSource = remember(tab.route) { MutableInteractionSource() }
    val iconScaleState = animateFloatAsState(
        targetValue = if (isSelected) 1.08f else 1.0f,
        animationSpec = spring(dampingRatio = 0.85f, stiffness = 900f),
        label = "dockIconScale_${tab.route}",
    )
    val iconLiftState = animateFloatAsState(
        targetValue = if (isSelected) liftPx else 0f,
        animationSpec = spring(dampingRatio = 0.85f, stiffness = 900f),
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
            tint = tint,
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
            color = tint,
            maxLines = 1,
            softWrap = false,
        )
    }
}
