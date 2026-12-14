#!/usr/bin/env python3
"""
Strict SVG -> Android VectorDrawable converter for LitePrice (简比价).

Features:
1. Strict SVG path command & parameter lexer:
   - Splits every SVG command and numeric parameter with single spaces.
   - Enforces single-digit flag tokens (0/1) for A/a largeArcFlag & sweepFlag
     so Android PathParser never misreads packed flags like `a9.23 9.23 0 00-.24-2.19`.
2. Full fill-rule inheritance:
   - Reads `fill-rule` from <svg>, <g>, <path>, inline `style`, and <defs><style> CSS classes.
   - Emits `android:fillType="evenOdd"` whenever inherited or local fill-rule is `evenodd`.
3. Full <linearGradient> conversion via <aapt:attr name="android:fillColor">:
   - Supports both `gradientUnits="userSpaceOnUse"` and default `objectBoundingBox`
     (computing exact path bounding box to convert fractional/percentage coords to viewport space).
   - Supports `gradientTransform` (`matrix`, `translate`, `scale`, `rotate`, `skewX`, `skewY`).
   - Supports omitted <stop offset="0"> and omitted `stop-color="#000000"` + `stop-opacity`.
4. Non-square viewBox normalization:
   - Expands viewport to a square (`max(vw, vh)`) and wraps paths in a centered
     `<group android:translateX="..." android:translateY="...">` so 24dp x 24dp
     icons never stretch or distort.
5. Built-in validation verifying all generated XMLs.
"""

from __future__ import annotations

import math
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
SVG_DIR = SCRIPT_DIR / "svg"
DRAWABLE_DIR = SCRIPT_DIR / "drawable"

# (category, default_primary_hex, source_hint)
BRAND_CATALOG: Dict[str, Tuple[str, str, str]] = {
    "1password": ("DevCloud", "#0094F5", "simple-icons"),
    "alibabacloud": ("DevCloud", "#FF6A00", "simple-icons"),
    "alipay": ("Domestic", "#1677FF", "simple-icons"),
    "anthropic": ("AI", "#191919", "simple-icons"),
    "apple": ("DevCloud", "#000000", "simple-icons"),
    "applemusic": ("Media", "#FA243C", "simple-icons"),
    "azure_color": ("DevCloud", "#0078D4", "lobe-icons"),
    "baidu": ("Domestic", "#2932E1", "simple-icons"),
    "bilibili": ("Domestic", "#00A1D6", "simple-icons"),
    "claude_color": ("AI", "#D97757", "lobe-icons"),
    "cloudflare": ("DevCloud", "#F38020", "simple-icons"),
    "cohere_color": ("AI", "#39594D", "lobe-icons"),
    "cursor": ("AI", "#000000", "lobe-icons"),
    "deepseek_color": ("AI", "#4D6BFE", "lobe-icons"),
    "digitalocean": ("DevCloud", "#0080FF", "simple-icons"),
    "discord": ("Media", "#5865F2", "simple-icons"),
    "docker": ("DevCloud", "#2496ED", "simple-icons"),
    "doubao_color": ("AI", "#3B82F6", "lobe-icons"),
    "figma": ("DevCloud", "#F24E1E", "simple-icons"),
    "gemini_color": ("AI", "#4285F4", "lobe-icons"),
    "github": ("DevCloud", "#181717", "simple-icons"),
    "githubcopilot": ("AI", "#000000", "lobe-icons"),
    "gitlab": ("DevCloud", "#FC6D26", "simple-icons"),
    "google": ("DevCloud", "#4285F4", "simple-icons"),
    "googlecloud": ("DevCloud", "#4285F4", "simple-icons"),
    "grok": ("AI", "#000000", "lobe-icons"),
    "groq": ("AI", "#F55036", "lobe-icons"),
    "huggingface_color": ("AI", "#FFD21E", "lobe-icons"),
    "jetbrains": ("DevCloud", "#000000", "simple-icons"),
    "kimi_color": ("AI", "#1E88E5", "lobe-icons"),
    "linear": ("DevCloud", "#5E6AD2", "simple-icons"),
    "midjourney": ("AI", "#000000", "lobe-icons"),
    "mistral_color": ("AI", "#FA520F", "lobe-icons"),
    "mongodb": ("DevCloud", "#47A248", "simple-icons"),
    "namecheap": ("DevCloud", "#DE3723", "simple-icons"),
    "neteasecloudmusic": ("Domestic", "#D43C33", "simple-icons"),
    "netflix": ("Media", "#E50914", "simple-icons"),
    "notion": ("DevCloud", "#000000", "simple-icons"),
    "obsidian": ("DevCloud", "#7C3AED", "simple-icons"),
    "ollama": ("AI", "#000000", "lobe-icons"),
    "openai": ("AI", "#000000", "lobe-icons"),
    "openrouter": ("AI", "#000000", "lobe-icons"),
    "perplexity_color": ("AI", "#20808D", "lobe-icons"),
    "playstation": ("Media", "#003791", "simple-icons"),
    "poe_color": ("AI", "#5E43F3", "lobe-icons"),
    "postman": ("DevCloud", "#FF6C37", "simple-icons"),
    "qq": ("Domestic", "#EB1923", "simple-icons"),
    "qwen_color": ("AI", "#615CED", "lobe-icons"),
    "raycast": ("DevCloud", "#FF6363", "simple-icons"),
    "redis": ("DevCloud", "#FF4438", "simple-icons"),
    "siliconcloud_color": ("AI", "#7C3AED", "lobe-icons"),
    "spotify": ("Media", "#1DB954", "simple-icons"),
    "steam": ("Media", "#000000", "simple-icons"),
    "suno": ("AI", "#000000", "lobe-icons"),
    "supabase": ("DevCloud", "#3ECF8E", "simple-icons"),
    "tailscale": ("DevCloud", "#242424", "simple-icons"),
    "taobao": ("Domestic", "#FF5000", "simple-icons"),
    "telegram": ("Media", "#26A5E4", "simple-icons"),
    "tiktok": ("Domestic", "#000000", "simple-icons"),
    "together_color": ("AI", "#0F6FFF", "lobe-icons"),
    "twitch": ("Media", "#9146FF", "simple-icons"),
    "vercel": ("DevCloud", "#000000", "simple-icons"),
    "vertexai_color": ("AI", "#4285F4", "lobe-icons"),
    "wechat": ("Domestic", "#07C160", "simple-icons"),
    "weibo": ("Domestic", "#E6162D", "simple-icons"),
    "windsurf": ("AI", "#000000", "lobe-icons"),
    "wps": ("Domestic", "#E13B2F", "IconPark/Official"),
    "x": ("Media", "#000000", "simple-icons"),
    "xiaohongshu": ("Domestic", "#FF2442", "simple-icons"),
    "xunlei": ("Domestic", "#0088FF", "IconPark/Official"),
    "youku": ("Domestic", "#00A0E9", "IconPark/Official"),
    "youtube": ("Media", "#FF0000", "simple-icons"),
    "youtubemusic": ("Media", "#FF0000", "simple-icons"),
    "zhihu": ("Domestic", "#0084FF", "simple-icons"),
    "zhipu_color": ("AI", "#3859FF", "lobe-icons"),
}

CSS_COLORS = {
    "black": "#000000",
    "white": "#FFFFFF",
    "red": "#FF0000",
    "green": "#008000",
    "blue": "#0000FF",
    "gold": "#FFD700",
    "orange": "#FFA500",
    "yellow": "#FFFF00",
    "silver": "#C0C0C0",
    "gray": "#808080",
    "grey": "#808080",
}

NUMBER_RE = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
COMMANDS = set("MmZzLlHhVvCcSsQqTtAa")
PARAM_COUNTS = {
    "M": 2, "m": 2,
    "L": 2, "l": 2,
    "H": 1, "h": 1,
    "V": 1, "v": 1,
    "C": 6, "c": 6,
    "S": 4, "s": 4,
    "Q": 4, "q": 4,
    "T": 2, "t": 2,
    "A": 7, "a": 7,
    "Z": 0, "z": 0,
}


def fmt_num(value: float) -> str:
    if abs(value) < 1e-7:
        return "0"
    s = f"{value:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def parse_svg_path_tokens(d: str) -> List[Tuple[str, List[str]]]:
    """Tokenize SVG path data according to W3C SVG Path grammar."""
    tokens: List[Tuple[str, List[str]]] = []
    i = 0
    n = len(d)
    current_cmd: Optional[str] = None
    current_args: List[str] = []

    def skip_ws_comma(pos: int) -> int:
        while pos < n and (d[pos].isspace() or d[pos] == ","):
            pos += 1
        return pos

    while i < n:
        i = skip_ws_comma(i)
        if i >= n:
            break
        ch = d[i]
        if ch in COMMANDS:
            if current_cmd is not None:
                tokens.append((current_cmd, current_args))
            current_cmd = ch
            current_args = []
            i += 1
            if ch in ("Z", "z"):
                tokens.append((ch, []))
                current_cmd = None
            continue

        if current_cmd is None:
            raise ValueError(f"Unexpected token at index {i} in path: {d[:80]}")

        if current_cmd in ("A", "a") and (len(current_args) % 7) in (3, 4):
            if ch not in ("0", "1"):
                raise ValueError(f"Invalid arc flag '{ch}' at index {i} in path: {d[max(0, i-20):i+20]}")
            current_args.append(ch)
            i += 1
        else:
            m = NUMBER_RE.match(d, i)
            if not m:
                raise ValueError(f"Expected number at index {i} in path: {d[max(0, i-20):i+20]}")
            current_args.append(m.group(0))
            i = m.end()

    if current_cmd is not None:
        tokens.append((current_cmd, current_args))
    return tokens


def format_path_data(d: str) -> str:
    parsed = parse_svg_path_tokens(d)
    parts: List[str] = []
    for cmd, args in parsed:
        expected = PARAM_COUNTS[cmd]
        if expected == 0:
            parts.append(cmd)
        else:
            if len(args) % expected != 0:
                raise ValueError(f"Command {cmd} has {len(args)} params (expected multiple of {expected})")
            parts.append(cmd)
            parts.extend(args)
    return " ".join(parts)


def compute_path_bbox(d: str) -> Tuple[float, float, float, float]:
    """Compute conservative path bounding box (minX, minY, maxX, maxY) in SVG user space."""
    parsed = parse_svg_path_tokens(d)
    cx, cy = 0.0, 0.0
    sx, sy = 0.0, 0.0
    pts: List[Tuple[float, float]] = []

    def add_pt(x: float, y: float) -> None:
        pts.append((x, y))

    for cmd, args in parsed:
        vals = [float(a) for a in args]
        if cmd == "M":
            for k in range(0, len(vals), 2):
                cx, cy = vals[k], vals[k + 1]
                if k == 0:
                    sx, sy = cx, cy
                add_pt(cx, cy)
        elif cmd == "m":
            for k in range(0, len(vals), 2):
                cx += vals[k]
                cy += vals[k + 1]
                if k == 0:
                    sx, sy = cx, cy
                add_pt(cx, cy)
        elif cmd == "L":
            for k in range(0, len(vals), 2):
                cx, cy = vals[k], vals[k + 1]
                add_pt(cx, cy)
        elif cmd == "l":
            for k in range(0, len(vals), 2):
                cx += vals[k]
                cy += vals[k + 1]
                add_pt(cx, cy)
        elif cmd == "H":
            for v in vals:
                cx = v
                add_pt(cx, cy)
        elif cmd == "h":
            for v in vals:
                cx += v
                add_pt(cx, cy)
        elif cmd == "V":
            for v in vals:
                cy = v
                add_pt(cx, cy)
        elif cmd == "v":
            for v in vals:
                cy += v
                add_pt(cx, cy)
        elif cmd == "C":
            for k in range(0, len(vals), 6):
                add_pt(vals[k], vals[k + 1])
                add_pt(vals[k + 2], vals[k + 3])
                cx, cy = vals[k + 4], vals[k + 5]
                add_pt(cx, cy)
        elif cmd == "c":
            for k in range(0, len(vals), 6):
                add_pt(cx + vals[k], cy + vals[k + 1])
                add_pt(cx + vals[k + 2], cy + vals[k + 3])
                cx += vals[k + 4]
                cy += vals[k + 5]
                add_pt(cx, cy)
        elif cmd == "S":
            for k in range(0, len(vals), 4):
                add_pt(vals[k], vals[k + 1])
                cx, cy = vals[k + 2], vals[k + 3]
                add_pt(cx, cy)
        elif cmd == "s":
            for k in range(0, len(vals), 4):
                add_pt(cx + vals[k], cy + vals[k + 1])
                cx += vals[k + 2]
                cy += vals[k + 3]
                add_pt(cx, cy)
        elif cmd == "Q":
            for k in range(0, len(vals), 4):
                add_pt(vals[k], vals[k + 1])
                cx, cy = vals[k + 2], vals[k + 3]
                add_pt(cx, cy)
        elif cmd == "q":
            for k in range(0, len(vals), 4):
                add_pt(cx + vals[k], cy + vals[k + 1])
                cx += vals[k + 2]
                cy += vals[k + 3]
                add_pt(cx, cy)
        elif cmd == "T":
            for k in range(0, len(vals), 2):
                cx, cy = vals[k], vals[k + 1]
                add_pt(cx, cy)
        elif cmd == "t":
            for k in range(0, len(vals), 2):
                cx += vals[k]
                cy += vals[k + 1]
                add_pt(cx, cy)
        elif cmd == "A":
            for k in range(0, len(vals), 7):
                cx, cy = vals[k + 5], vals[k + 6]
                add_pt(cx, cy)
        elif cmd == "a":
            for k in range(0, len(vals), 7):
                cx += vals[k + 5]
                cy += vals[k + 6]
                add_pt(cx, cy)
        elif cmd in ("Z", "z"):
            cx, cy = sx, sy

    if not pts:
        return (0.0, 0.0, 24.0, 24.0)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def normalize_hex_color(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    s = raw.strip()
    low = s.lower()
    if low in ("none", "transparent"):
        return None
    if low == "currentcolor":
        return "currentColor"
    if low in CSS_COLORS:
        return CSS_COLORS[low]
    if s.startswith("#"):
        h = s[1:]
        if len(h) == 3:
            return "#" + "".join(c * 2 for c in h).upper()
        if len(h) == 6:
            return "#" + h.upper()
        if len(h) == 8:
            # SVG #RRGGBBAA -> Android #AARRGGBB
            return "#" + h[6:8].upper() + h[0:6].upper()
    m = re.match(r"rgb\s*\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", low)
    if m:
        r, g, b = (max(0, min(255, int(m.group(idx)))) for idx in (1, 2, 3))
        return f"#{r:02X}{g:02X}{b:02X}"
    return s


def color_with_opacity(hex_color: str, opacity: float) -> str:
    opacity = max(0.0, min(1.0, opacity))
    alpha = round(opacity * 255)
    body = hex_color.lstrip("#")
    if len(body) == 8:
        existing_a = int(body[:2], 16)
        alpha = round((existing_a / 255.0) * opacity * 255)
        body = body[2:]
    return f"#{alpha:02X}{body.upper()}"


def parse_style_string(style_str: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for item in style_str.split(";"):
        if ":" in item:
            k, v = item.split(":", 1)
            out[k.strip().lower()] = v.strip()
    return out


def parse_css_blocks(root: ET.Element) -> Dict[str, Dict[str, str]]:
    classes: Dict[str, Dict[str, str]] = {}
    for el in root.iter():
        if el.tag.split("}")[-1] == "style" and el.text:
            for match in re.finditer(r"\.([A-Za-z0-9_-]+)\s*\{([^}]*)\}", el.text):
                cls_name = match.group(1)
                classes[cls_name] = parse_style_string(match.group(2))
    return classes


def mat_mul(m1: Tuple[float, ...], m2: Tuple[float, ...]) -> Tuple[float, ...]:
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a1 * a2 + c1 * b2,
        b1 * a2 + d1 * b2,
        a1 * c2 + c1 * d2,
        b1 * c2 + d1 * d2,
        a1 * e2 + c1 * f2 + e1,
        b1 * e2 + d1 * f2 + f1,
    )


def parse_transform(transform_str: Optional[str]) -> Tuple[float, ...]:
    mat = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    if not transform_str:
        return mat
    for fn, args_str in re.findall(r"([A-Za-z]+)\s*\(([^)]*)\)", transform_str):
        nums = [float(x) for x in re.findall(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?", args_str)]
        if fn == "matrix" and len(nums) >= 6:
            cur = tuple(nums[:6])
        elif fn == "translate":
            tx = nums[0] if nums else 0.0
            ty = nums[1] if len(nums) > 1 else 0.0
            cur = (1.0, 0.0, 0.0, 1.0, tx, ty)
        elif fn == "scale":
            sx = nums[0] if nums else 1.0
            sy = nums[1] if len(nums) > 1 else sx
            cur = (sx, 0.0, 0.0, sy, 0.0, 0.0)
        elif fn == "rotate":
            deg = nums[0] if nums else 0.0
            rad = math.radians(deg)
            c, s = math.cos(rad), math.sin(rad)
            if len(nums) >= 3:
                cx, cy = nums[1], nums[2]
                cur = mat_mul(mat_mul((1.0, 0.0, 0.0, 1.0, cx, cy), (c, s, -s, c, 0.0, 0.0)), (1.0, 0.0, 0.0, 1.0, -cx, -cy))
            else:
                cur = (c, s, -s, c, 0.0, 0.0)
        elif fn == "skewX":
            t = math.tan(math.radians(nums[0])) if nums else 0.0
            cur = (1.0, 0.0, t, 1.0, 0.0, 0.0)
        elif fn == "skewY":
            t = math.tan(math.radians(nums[0])) if nums else 0.0
            cur = (1.0, t, 0.0, 1.0, 0.0, 0.0)
        else:
            continue
        mat = mat_mul(mat, cur)
    return mat


def apply_matrix(mat: Tuple[float, ...], x: float, y: float) -> Tuple[float, float]:
    a, b, c, d, e, f = mat
    return (a * x + c * y + e, b * x + d * y + f)


def parse_coord(raw: Optional[str], default: float, ref_span: float, is_bbox: bool) -> float:
    if raw is None:
        return default
    s = raw.strip()
    if s.endswith("%"):
        frac = float(s[:-1]) / 100.0
        return frac if is_bbox else frac * ref_span
    return float(s)


def parse_linear_gradients(root: ET.Element) -> Dict[str, ET.Element]:
    grads: Dict[str, ET.Element] = {}
    for el in root.iter():
        if el.tag.split("}")[-1] == "linearGradient" and "id" in el.attrib:
            grads[el.attrib["id"]] = el
    return grads


def resolve_gradient(
    grad_el: ET.Element,
    grads: Dict[str, ET.Element],
    path_d: str,
    vw: float,
    vh: float,
) -> dict:
    # Handle href inheritance if any
    merged_attrib = {}
    stops_el = list(grad_el)
    href = grad_el.attrib.get("href") or grad_el.attrib.get("{http://www.w3.org/1999/xlink}href")
    if href and href.startswith("#") and href[1:] in grads:
        parent = grads[href[1:]]
        merged_attrib.update(parent.attrib)
        if not stops_el:
            stops_el = list(parent)
    merged_attrib.update(grad_el.attrib)

    units = merged_attrib.get("gradientUnits", "objectBoundingBox")
    is_bbox = units != "userSpaceOnUse"
    x1 = parse_coord(merged_attrib.get("x1"), 0.0, vw, is_bbox)
    y1 = parse_coord(merged_attrib.get("y1"), 0.0, vh, is_bbox)
    x2 = parse_coord(merged_attrib.get("x2"), 1.0 if is_bbox else vw, vw, is_bbox)
    y2 = parse_coord(merged_attrib.get("y2"), 0.0, vh, is_bbox)

    mat = parse_transform(merged_attrib.get("gradientTransform"))
    x1, y1 = apply_matrix(mat, x1, y1)
    x2, y2 = apply_matrix(mat, x2, y2)

    if is_bbox:
        min_x, min_y, max_x, max_y = compute_path_bbox(path_d)
        bw = max(max_x - min_x, 1e-6)
        bh = max(max_y - min_y, 1e-6)
        x1 = min_x + x1 * bw
        y1 = min_y + y1 * bh
        x2 = min_x + x2 * bw
        y2 = min_y + y2 * bh

    stops: List[Tuple[float, str]] = []
    for stop in stops_el:
        if stop.tag.split("}")[-1] != "stop":
            continue
        st_style = parse_style_string(stop.attrib.get("style", ""))
        off_raw = stop.attrib.get("offset", st_style.get("offset", "0")).strip()
        offset = float(off_raw[:-1]) / 100.0 if off_raw.endswith("%") else float(off_raw)
        offset = max(0.0, min(1.0, offset))
        raw_color = stop.attrib.get("stop-color", st_style.get("stop-color", "#000000"))
        norm_color = normalize_hex_color(raw_color) or "#000000"
        op_raw = stop.attrib.get("stop-opacity", st_style.get("stop-opacity", "1"))
        color_argb = color_with_opacity(norm_color, float(op_raw))
        stops.append((offset, color_argb))

    if len(stops) == 1:
        stops.append((1.0, stops[0][1]))

    return {
        "startX": x1,
        "startY": y1,
        "endX": x2,
        "endY": y2,
        "stops": stops,
    }


def collect_paths(
    el: ET.Element,
    css_classes: Dict[str, Dict[str, str]],
    inherited_fill: Optional[str],
    inherited_fill_rule: Optional[str],
    out: List[Tuple[str, Optional[str], Optional[str], bool]],
) -> None:
    tag = el.tag.split("}")[-1]
    inline_style = parse_style_string(el.attrib.get("style", ""))
    cls_style: Dict[str, str] = {}
    for cls_name in el.attrib.get("class", "").split():
        cls_style.update(css_classes.get(cls_name, {}))

    local_fill = el.attrib.get("fill") or inline_style.get("fill") or cls_style.get("fill")
    from_css_placeholder = ("fill" in cls_style and "fill" not in el.attrib and "fill" not in inline_style)
    fill = local_fill if local_fill is not None else inherited_fill

    local_fr = el.attrib.get("fill-rule") or inline_style.get("fill-rule") or cls_style.get("fill-rule")
    fill_rule = local_fr if local_fr is not None else inherited_fill_rule

    if tag == "path" and "d" in el.attrib:
        out.append((el.attrib["d"], fill, fill_rule, from_css_placeholder))
    for child in el:
        collect_paths(child, css_classes, fill, fill_rule, out)


def convert_svg(slug: str, svg_path: Path) -> str:
    _, default_hex, _ = BRAND_CATALOG[slug]
    root = ET.fromstring(svg_path.read_text(encoding="utf-8"))

    vb = root.attrib.get("viewBox")
    if vb:
        parts = [float(x) for x in re.split(r"[\s,]+", vb.strip()) if x]
        min_x, min_y, vw, vh = parts[0], parts[1], parts[2], parts[3]
    else:
        min_x, min_y = 0.0, 0.0
        vw = float(re.sub(r"[^0-9.]", "", root.attrib.get("width", "24")) or 24)
        vh = float(re.sub(r"[^0-9.]", "", root.attrib.get("height", "24")) or 24)

    css_classes = parse_css_blocks(root)
    grads = parse_linear_gradients(root)
    raw_paths: List[Tuple[str, Optional[str], Optional[str], bool]] = []
    collect_paths(root, css_classes, None, None, raw_paths)

    side = max(vw, vh)
    need_group = abs(vw - vh) > 1e-3 or abs(min_x) > 1e-3 or abs(min_y) > 1e-3
    tx = (side - vw) / 2.0 - min_x
    ty = (side - vh) / 2.0 - min_y

    uses_gradient = False
    rendered_paths: List[dict] = []
    for d, raw_fill, fill_rule, from_css_placeholder in raw_paths:
        formatted_d = format_path_data(d)
        even_odd = (fill_rule or "").strip().lower() == "evenodd"
        fill_str = (raw_fill or "").strip()

        if fill_str.startswith("url(#") and fill_str.endswith(")"):
            grad_id = fill_str[5:-1]
            if grad_id in grads:
                uses_gradient = True
                grad_info = resolve_gradient(grads[grad_id], grads, d, vw, vh)
                rendered_paths.append({
                    "d": formatted_d,
                    "evenOdd": even_odd,
                    "gradient": grad_info,
                    "fillColor": None,
                })
                continue

        norm_fill = normalize_hex_color(fill_str)
        if norm_fill is None or norm_fill == "currentColor":
            resolved_color = default_hex
        elif from_css_placeholder and norm_fill == "#000000" and default_hex != "#000000":
            resolved_color = default_hex
        else:
            resolved_color = norm_fill

        rendered_paths.append({
            "d": formatted_d,
            "evenOdd": even_odd,
            "gradient": None,
            "fillColor": resolved_color,
        })

    lines = ['<vector xmlns:android="http://schemas.android.com/apk/res/android"']
    if uses_gradient:
        lines.append('    xmlns:aapt="http://schemas.android.com/aapt"')
    lines.extend([
        '    android:width="24dp"',
        '    android:height="24dp"',
        f'    android:viewportWidth="{fmt_num(side)}"',
        f'    android:viewportHeight="{fmt_num(side)}">',
    ])

    indent = "    "
    if need_group:
        lines.append("    <group")
        if abs(tx) > 1e-4:
            lines.append(f'        android:translateX="{fmt_num(tx)}"')
        if abs(ty) > 1e-4:
            lines.append(f'        android:translateY="{fmt_num(ty)}"')
        lines[-1] += ">"
        indent = "        "

    for rp in rendered_paths:
        if rp["gradient"] is None:
            lines.append(f"{indent}<path")
            lines.append(f'{indent}    android:fillColor="{rp["fillColor"]}"')
            if rp["evenOdd"]:
                lines.append(f'{indent}    android:fillType="evenOdd"')
            lines.append(f'{indent}    android:pathData="{rp["d"]}" />')
        else:
            g = rp["gradient"]
            lines.append(f"{indent}<path")
            if rp["evenOdd"]:
                lines.append(f'{indent}    android:fillType="evenOdd"')
            lines.append(f'{indent}    android:pathData="{rp["d"]}">')
            lines.append(f'{indent}    <aapt:attr name="android:fillColor">')
            lines.append(f'{indent}        <gradient')
            lines.append(f'{indent}            android:startX="{fmt_num(g["startX"])}"')
            lines.append(f'{indent}            android:startY="{fmt_num(g["startY"])}"')
            lines.append(f'{indent}            android:endX="{fmt_num(g["endX"])}"')
            lines.append(f'{indent}            android:endY="{fmt_num(g["endY"])}"')
            lines.append(f'{indent}            android:type="linear">')
            for off, col in g["stops"]:
                lines.append(f'{indent}            <item android:offset="{fmt_num(off)}" android:color="{col}" />')
            lines.append(f'{indent}        </gradient>')
            lines.append(f'{indent}    </aapt:attr>')
            lines.append(f"{indent}</path>")

    if need_group:
        lines.append("    </group>")
    lines.append("</vector>")
    return "\n".join(lines) + "\n"


def validate_generated_xml(xml_path: Path) -> None:
    ns_android = "{http://schemas.android.com/apk/res/android}"
    ns_aapt = "{http://schemas.android.com/aapt}"
    root = ET.parse(xml_path).getroot()
    vw = float(root.attrib[ns_android + "viewportWidth"])
    vh = float(root.attrib[ns_android + "viewportHeight"])
    if abs(vw - vh) > 1e-3:
        raise AssertionError(f"{xml_path.name}: non-square viewport {vw}x{vh}")

    for path_el in root.iter("path"):
        d = path_el.attrib.get(ns_android + "pathData", "")
        parsed = parse_svg_path_tokens(d)
        for cmd, args in parsed:
            if cmd in ("A", "a"):
                if len(args) % 7 != 0:
                    raise AssertionError(f"{xml_path.name}: bad arc arg count")
                for k in range(0, len(args), 7):
                    if args[k + 3] not in ("0", "1") or args[k + 4] not in ("0", "1"):
                        raise AssertionError(f"{xml_path.name}: invalid arc flags {args[k:k+7]}")
        has_aapt_fill = any(
            child.tag == f"{ns_aapt}attr" and child.attrib.get("name") == "android:fillColor"
            for child in path_el
        )
        fill_attr = path_el.attrib.get(ns_android + "fillColor")
        if has_aapt_fill and fill_attr is not None:
            raise AssertionError(f"{xml_path.name}: path has both fillColor attr and aapt:attr")
        if fill_attr is not None and not re.match(r"^#([0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})$", fill_attr):
            raise AssertionError(f"{xml_path.name}: invalid fillColor '{fill_attr}'")


def main() -> int:
    DRAWABLE_DIR.mkdir(parents=True, exist_ok=True)
    svg_files = sorted(SVG_DIR.glob("*.svg"))
    if len(svg_files) != len(BRAND_CATALOG):
        raise SystemExit(f"Expected {len(BRAND_CATALOG)} SVGs, found {len(svg_files)}")

    for svg_file in svg_files:
        slug = svg_file.stem
        out_xml = DRAWABLE_DIR / f"ic_brand_{slug}.xml"
        out_xml.write_text(convert_svg(slug, svg_file), encoding="utf-8")
        validate_generated_xml(out_xml)

    # Strict spot assertions on known regression icons
    ns_android = "{http://schemas.android.com/apk/res/android}"
    for eo_slug in ("openai", "cursor", "githubcopilot"):
        txt = (DRAWABLE_DIR / f"ic_brand_{eo_slug}.xml").read_text(encoding="utf-8")
        assert 'android:fillType="evenOdd"' in txt, f"Missing evenOdd on {eo_slug}"

    for grad_slug in ("azure_color", "gemini_color", "poe_color"):
        root = ET.parse(DRAWABLE_DIR / f"ic_brand_{grad_slug}.xml").getroot()
        paths = list(root.iter("path"))
        grads = list(root.iter("gradient"))
        assert len(paths) == 4, f"{grad_slug}: expected 4 paths, got {len(paths)}"
        assert len(grads) >= 2, f"{grad_slug}: expected gradients, got {len(grads)}"

    for sq_slug in ("wps", "xunlei", "youku"):
        root = ET.parse(DRAWABLE_DIR / f"ic_brand_{sq_slug}.xml").getroot()
        assert root.attrib[ns_android + "viewportWidth"] == root.attrib[ns_android + "viewportHeight"]
        assert list(root.iter("group")), f"{sq_slug}: expected centering group"
        assert 'android:fillType="evenOdd"' in (DRAWABLE_DIR / f"ic_brand_{sq_slug}.xml").read_text(encoding="utf-8")

    print(f"Converted and verified {len(svg_files)} brand icons in {DRAWABLE_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
