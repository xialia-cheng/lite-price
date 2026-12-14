package com.example.ui.theme

import androidx.compose.foundation.shape.GenericShape
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

object ExpressiveShapes {
    // Alternate peaks and valleys with tangents perpendicular to the radius at both ends.
    val Cookie12Sided = GenericShape { size, _ ->
        val cx = size.width / 2f
        val cy = size.height / 2f
        val radius = size.minDimension / 2f
        val handle = radius * 0.09f
        moveTo(cx + radius, cy)
        repeat(24) { i ->
            val a = (i * PI / 12).toFloat()
            val b = ((i + 1) * PI / 12).toFloat()
            val start = if (i % 2 == 0) radius else radius * 0.93f
            val end = if (i % 2 == 0) radius * 0.93f else radius
            val x = cx + end * cos(b)
            val y = cy + end * sin(b)
            cubicTo(
                cx + start * cos(a) - handle * sin(a),
                cy + start * sin(a) + handle * cos(a),
                x + handle * sin(b), y - handle * cos(b), x, y,
            )
        }
        close()
    }
}
