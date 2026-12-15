package com.example.ui.components

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.BiasAlignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.data.model.PriceHistoryPoint
import com.example.data.model.PriceHistorySeries
import com.example.ui.theme.AppThemeTokens
import java.util.Locale
import kotlin.math.abs
import kotlin.math.roundToInt

private val periods = listOf(7, 30, 90, null)
private fun money(value: Double) = String.format(Locale.US, "¥%.2f", value)
private fun delta(value: Double) = (if (value < 0) "-" else "+") + money(abs(value))

@Composable
fun PriceAtlasChart(series: PriceHistorySeries, channelCount: Int, modifier: Modifier = Modifier) {
    var period by rememberSaveable { mutableIntStateOf(1) }
    var daily by rememberSaveable { mutableStateOf(false) }
    val points = remember(series, period, daily) { series.slice(periods[period], daily) }
    if (points.isEmpty()) return
    val low = points.minOf { it.minPrice }
    val high = points.maxOf { it.minPrice }
    val average = points.map { it.avgPrice }.average()
    val current = points.last().minPrice
    val days = points.size
    val scheme = MaterialTheme.colorScheme
    val shape = RoundedCornerShape(22.dp)
    val blue = AppThemeTokens.colors.blue
    Column(
        modifier.fillMaxWidth().clip(shape).background(scheme.surfaceContainerLowest)
            .border(1.dp, scheme.outlineVariant, shape).padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text("价格图谱", style = MaterialTheme.typography.titleMedium, color = scheme.onSurface)
            Text(if (series.isDemo) "模拟历史数据" else "服务端日统计", style = MaterialTheme.typography.labelSmall, color = scheme.onSurfaceVariant)
        }
        Box {
            Spacer(Modifier.fillMaxWidth().height(1.dp).align(Alignment.BottomCenter).background(scheme.outlineVariant))
            Row {
                periods.forEachIndexed { i, n ->
                    Column(
                        Modifier.weight(1f).selectable(period == i) { period = i },
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        Text(n?.let { "${it}天" } ?: "全部", Modifier.padding(vertical = 8.dp),
                            style = MaterialTheme.typography.labelLarge,
                            color = if (period == i) blue.onContainer else scheme.onSurfaceVariant)
                        Spacer(Modifier.width(30.dp).height(3.dp)
                            .background(if (period == i) blue.tint else Color.Transparent, CircleShape))
                    }
                }
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Metric(if (series.isDemo) "当前最低" else "最近日低", current, "较均价: ${delta(current - average)}", Modifier.weight(1f))
            Metric("${days}天史低", low, "距史低: ${delta(current - low)}", Modifier.weight(1f))
        }
        key(series.spuId, period) { Plot(points, low, high, average) }
        if (series.dailyRatio != null) Row(Modifier.fillMaxWidth().background(scheme.surfaceContainer, CircleShape).padding(3.dp)) {
            listOf("实际价格", "折合日均").forEachIndexed { index, label ->
                val selected = daily == (index == 1)
                Box(Modifier.weight(1f).clip(CircleShape)
                    .background(if (selected) blue.container else Color.Transparent)
                    .selectable(selected) { daily = index == 1 }.padding(vertical = 9.dp),
                    contentAlignment = Alignment.Center) {
                    Text(if (selected) "✓ $label" else label,
                        style = MaterialTheme.typography.labelLarge,
                        color = if (selected) blue.onContainer else scheme.onSurfaceVariant)
                }
            }
        }
        Column(Modifier.fillMaxWidth().background(scheme.surfaceContainerLow, RoundedCornerShape(12.dp))
            .padding(10.dp)) {
            Text("${days}天波动区间：${money(low)} – ${money(high)}",
                style = MaterialTheme.typography.labelLarge, color = scheme.onSurface)
            Text("在售合规渠道 $channelCount 个", style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant)
        }
    }
}

@Composable
private fun Metric(title: String, price: Double, note: String, modifier: Modifier) {
    val scheme = MaterialTheme.colorScheme
    Column(modifier) {
        Text(title, style = MaterialTheme.typography.labelMedium, color = scheme.onSurfaceVariant)
        Text(money(price), style = MaterialTheme.typography.titleLarge.copy(fontFeatureSettings = "tnum"),
            fontFamily = FontFamily.Monospace, fontWeight = FontWeight.Bold, color = scheme.onSurface)
        Text(note, style = MaterialTheme.typography.bodySmall.copy(fontFeatureSettings = "tnum"),
            color = scheme.onSurfaceVariant)
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Plot(points: List<PriceHistoryPoint>, low: Double, high: Double, average: Double) {
    val scheme = MaterialTheme.colorScheme
    val tokens = AppThemeTokens.colors
    val line = tokens.green.onContainer
    val axisStyle = MaterialTheme.typography.labelSmall.copy(
        fontSize = 11.sp, lineHeight = 16.sp, fontFeatureSettings = "tnum",
    )
    val tickHeight = with(LocalDensity.current) { axisStyle.lineHeight.toDp() }
    val plotHeight = maxOf(152.dp, tickHeight * 5)
    val top = maxOf(high, average)
    val range = (top - low).coerceAtLeast(0.04) * 1.32
    val bottom = (top + low - range) / 2
    fun y(value: Double) = (1 - (value - bottom) / range).toFloat()
    fun x(i: Int) = if (points.size == 1) 0.5f else i.toFloat() / points.lastIndex
    var selected by remember { mutableIntStateOf(-1) }

    // Labels live outside the plot: on a flat day the two guides can coincide.
    val meanColor = tokens.blue.onContainer
    FlowRow(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(16.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Text("${points.size}天均价 ${money(average)}", color = meanColor, style = axisStyle)
        Text("${points.size}天史低 ${money(low)}", color = line, style = axisStyle)
    }
    Row(Modifier.fillMaxWidth().padding(horizontal = 6.dp)) {
        Column(Modifier.weight(1f)) {
            Box(Modifier.fillMaxWidth().padding(vertical = tickHeight / 2).height(plotHeight)) {
                // Keep the cache modifier stable across cursor/tooltip recompositions.
                val trend = remember(points, line, tokens.blue.tint, meanColor) {
                    val coords = points.mapIndexed { i, point -> Offset(x(i), y(point.minPrice)) }
                    Modifier.cachedTrend(
                        coords, line, tokens.blue.tint,
                        references = listOf(y(low) to line, y(average) to meanColor).distinctBy { it.first },
                    )
                }
                fun select(x: Float, pixels: Int) {
                    selected = (x / pixels.coerceAtLeast(1) * points.lastIndex).roundToInt().coerceIn(points.indices)
                }
                Canvas(Modifier.fillMaxSize()
                    .then(trend)
                    .testTag("atlas_plot")
                    .pointerInput(points) { detectTapGestures { select(it.x, size.width) } }
                    .pointerInput(points) {
                        detectHorizontalDragGestures { change, _ ->
                            change.consume()
                            select(change.position.x, size.width)
                        }
                    }) {
                    if (selected in points.indices) {
                        val pos = Offset(size.width * x(selected), size.height * y(points[selected].minPrice))
                        drawLine(line.copy(alpha = 0.5f), pos, Offset(pos.x, size.height), 1.dp.toPx())
                        drawCircle(scheme.surfaceContainerLowest, 6.dp.toPx(), pos)
                        drawCircle(line, 4.dp.toPx(), pos)
                    }
                }
                points.getOrNull(selected)?.let { point ->
                    // Bias uses the bubble's measured size, including large system fonts.
                    val anchor = BiasAlignment(2 * x(selected) - 1, if (y(point.minPrice) < 0.5f) 1f else -1f)
                    Box(Modifier.align(anchor)
                        .background(if (tokens.isDark) scheme.surfaceContainerHigh else scheme.inverseSurface,
                            RoundedCornerShape(9.dp)).padding(horizontal = 8.dp, vertical = 5.dp).testTag("atlas_tooltip"),
                        contentAlignment = Alignment.Center) {
                        Text("${point.dateLabel} ${money(point.minPrice)}", style = axisStyle,
                            fontFamily = FontFamily.Monospace,
                            color = if (tokens.isDark) scheme.onSurface else scheme.inverseOnSurface)
                    }
                }
            }
            val measurer = rememberTextMeasurer()
            BoxWithConstraints(Modifier.fillMaxWidth()) {
                val dates = listOf(0, points.lastIndex / 2, points.lastIndex).distinct().map { points[it].dateLabel }
                val widths = remember(dates, measurer, axisStyle) {
                    dates.map { measurer.measure(it, style = axisStyle).size.width }
                }
                val gap = with(LocalDensity.current) { 8.dp.roundToPx() }
                val visible = when {
                    widths.sum() + gap * dates.lastIndex <= constraints.maxWidth -> dates
                    widths.first() + widths.last() + gap <= constraints.maxWidth -> listOf(dates.first(), dates.last())
                    else -> listOf(dates.last())
                }
                Row(Modifier.fillMaxWidth(),
                    horizontalArrangement = if (visible.size == 1) Arrangement.Center else Arrangement.SpaceBetween) {
                    visible.forEach { Text(it, color = scheme.onSurfaceVariant, style = axisStyle) }
                }
            }
        }
        Column(Modifier.padding(start = 10.dp).height(plotHeight + tickHeight),
            verticalArrangement = Arrangement.SpaceBetween, horizontalAlignment = Alignment.End) {
            repeat(4) {
                Text(money(bottom + range * (3 - it) / 3), color = scheme.onSurfaceVariant,
                    style = axisStyle, maxLines = 1, modifier = Modifier.testTag("atlas_tick_$it"))
            }
        }
    }
}

// Horizontal tangents keep each segment inside its endpoints' price range.
private fun Modifier.cachedTrend(
    points: List<Offset>,
    line: Color,
    fill: Color,
    references: List<Pair<Float, Color>> = emptyList(),
): Modifier = drawWithCache {
    val curve = Path()
    var previous = Offset.Zero
    points.forEachIndexed { index, fraction ->
        val point = Offset(fraction.x * size.width, fraction.y * size.height)
        if (index == 0) curve.moveTo(point.x, point.y) else {
            val mid = (previous.x + point.x) / 2
            curve.cubicTo(mid, previous.y, mid, point.y, point.x, point.y)
        }
        previous = point
    }
    val area = Path().apply {
        addPath(curve)
        lineTo(previous.x, size.height)
        lineTo(0f, size.height)
        close()
    }
    val gradient = Brush.verticalGradient(listOf(line.copy(alpha = 0.26f), fill.copy(alpha = 0.05f)))
    val stroke = Stroke(2.dp.toPx())
    val dash = if (references.isEmpty()) null else
        PathEffect.dashPathEffect(floatArrayOf(4.dp.toPx(), 3.dp.toPx()))
    val guides = references.map { (fraction, color) -> fraction * size.height to color.copy(alpha = 0.55f) }
    onDrawBehind {
        for ((h, color) in guides) {
            drawLine(color, Offset(0f, h), Offset(size.width, h), 1.dp.toPx(), pathEffect = dash)
        }
        if (points.size > 1) {
            drawPath(area, gradient)
            drawPath(curve, line, style = stroke)
        }
        drawCircle(line.copy(alpha = 0.2f), 6.dp.toPx(), previous)
        drawCircle(line, 3.dp.toPx(), previous)
    }
}

@Composable
internal fun PriceSparkline(modifier: Modifier) {
    val green = AppThemeTokens.colors.green.onContainer
    val points = remember {
        listOf(.64f, .45f, .58f, .28f, .46f, .38f, .68f, .48f, .57f, .24f)
            .mapIndexed { index, y -> Offset(index / 9f, y) }
    }
    val trend = remember(green, points) { Modifier.cachedTrend(points, green, green) }
    Spacer(modifier.padding(horizontal = 6.dp).then(trend))
}
