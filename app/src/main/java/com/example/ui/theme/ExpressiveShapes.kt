package com.example.ui.theme

import androidx.compose.foundation.shape.CutCornerShape
import androidx.compose.foundation.shape.GenericShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.unit.dp

object ExpressiveShapes {
    val Label = CutCornerShape(topStart = 3.dp, topEnd = 10.dp, bottomEnd = 3.dp, bottomStart = 10.dp)
    val Ticket = CutCornerShape(7.dp)
    val Member = RoundedCornerShape(10.dp)
    val Drop = RoundedCornerShape(topStart = 16.dp, topEnd = 16.dp, bottomEnd = 6.dp, bottomStart = 16.dp)
    val Category = RoundedCornerShape(topStart = 16.dp, topEnd = 6.dp, bottomEnd = 16.dp, bottomStart = 6.dp)

    // Build each outline in a centered square, independent of density and aspect ratio.
    private fun badge(draw: Path.(Float) -> Unit) = GenericShape { size, _ ->
        val d = size.minDimension
        draw(d)
        close()
        translate(Offset((size.width - d) / 2f, (size.height - d) / 2f))
    }

    val Clover = badge { d ->
        moveTo(.5f * d, .08f * d)
        cubicTo(.16f * d, -.08f * d, -.08f * d, .16f * d, .08f * d, .5f * d)
        cubicTo(-.08f * d, .84f * d, .16f * d, 1.08f * d, .5f * d, .92f * d)
        cubicTo(.84f * d, 1.08f * d, 1.08f * d, .84f * d, .92f * d, .5f * d)
        cubicTo(1.08f * d, .16f * d, .84f * d, -.08f * d, .5f * d, .08f * d)
    }

    val Diamond = badge { d ->
        moveTo(.5f * d, 0f)
        cubicTo(.64f * d, 0f, d, .36f * d, d, .5f * d)
        cubicTo(d, .64f * d, .64f * d, d, .5f * d, d)
        cubicTo(.36f * d, d, 0f, .64f * d, 0f, .5f * d)
        cubicTo(0f, .36f * d, .36f * d, 0f, .5f * d, 0f)
    }

    val Hexagon = badge { d ->
        moveTo(.4f * d, .05f * d)
        quadraticTo(.5f * d, 0f, .6f * d, .05f * d)
        lineTo(.86f * d, .2f * d)
        quadraticTo(.94f * d, .25f * d, .94f * d, .35f * d)
        lineTo(.94f * d, .65f * d)
        quadraticTo(.94f * d, .75f * d, .86f * d, .8f * d)
        lineTo(.6f * d, .95f * d)
        quadraticTo(.5f * d, d, .4f * d, .95f * d)
        lineTo(.14f * d, .8f * d)
        quadraticTo(.06f * d, .75f * d, .06f * d, .65f * d)
        lineTo(.06f * d, .35f * d)
        quadraticTo(.06f * d, .25f * d, .14f * d, .2f * d)
    }
}
