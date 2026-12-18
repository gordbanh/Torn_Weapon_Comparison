"""Body-part diagram for the per-hit damage breakdown.

Draws an outline figure with one card per body part, joined to the body by dashed leader lines. Each card
shows the chance a landed hit strikes that part, the average damage when it does, and a bar for that part's
share of the weapon's damage per hit. The same colour scale shades the body, the dot and the bar, so darker
and redder always means a bigger share of damage.

Left and right limbs are combined into one card (arm, hand, leg, foot): they always have identical stats.
Built from torn_model.body_part_breakdown(). Pure Python, no Streamlit needed.
"""

from __future__ import annotations

from html import escape

import pandas as pd

# Display order of cards: (card name, side, dot x, dot y). Cards are stacked top to bottom on each side,
# ordered so the dashed leader lines do not cross.
CARDS = [
    ("Head",    "left",  340, 56),
    ("Chest",   "left",  312, 168),
    ("Stomach", "left",  314, 248),
    ("Groin",   "left",  322, 300),
    ("Leg",     "left",  316, 392),
    ("Throat",  "right", 340, 104),
    ("Heart",   "right", 362, 160),
    ("Arm",     "right", 415, 196),
    ("Hand",    "right", 415, 282),
    ("Foot",    "right", 369, 463),
]

CARD_W, CARD_H, CARD_GAP = 210, 88, 12
VIEW_W, VIEW_H = 680, 5 * CARD_H + 4 * CARD_GAP

# Body outline shapes: (card name, svg element). Drawn back to front. Parts with a left and a right
# side list both; they share the card's colour.
_SHAPES = [
    ("Leg",     '<rect x="296" y="324" width="40" height="120" rx="16"/>'),
    ("Leg",     '<rect x="344" y="324" width="40" height="120" rx="16"/>'),
    ("Foot",    '<rect x="284" y="448" width="54" height="30" rx="13"/>'),
    ("Foot",    '<rect x="342" y="448" width="54" height="30" rx="13"/>'),
    ("Arm",     '<rect x="250" y="126" width="30" height="136" rx="14"/>'),
    ("Arm",     '<rect x="400" y="126" width="30" height="136" rx="14"/>'),
    ("Hand",    '<ellipse cx="265" cy="283" rx="17" ry="19"/>'),
    ("Hand",    '<ellipse cx="415" cy="283" rx="17" ry="19"/>'),
    ("Groin",   '<rect x="298" y="282" width="84" height="38" rx="12"/>'),
    ("Stomach", '<rect x="290" y="216" width="100" height="62" rx="12"/>'),
    ("Chest",   '<rect x="286" y="122" width="108" height="90" rx="18"/>'),
    ("Throat",  '<rect x="328" y="92" width="24" height="26" rx="8"/>'),
    ("Head",    '<circle cx="340" cy="56" r="34"/>'),
    ("Heart",   '<circle cx="362" cy="160" r="12"/>'),
]

HEAT_STOPS = ["#eef1f5", "#f7dc8e", "#f0963c", "#c4321f"]   # least to most share of damage
OUTLINE = "#c9962f"
PANEL = "#171a24"          # diagram background
TEXT = "#eceef3"


def heat_color(fraction: float) -> str:
    """Colour for a 0-1 position along HEAT_STOPS, blended in RGB."""
    fraction = min(1.0, max(0.0, fraction))
    position = fraction * (len(HEAT_STOPS) - 1)
    index = min(int(position), len(HEAT_STOPS) - 2)
    t = position - index
    low, high = HEAT_STOPS[index], HEAT_STOPS[index + 1]
    channels = [round(int(low[i:i + 2], 16) * (1 - t) + int(high[i:i + 2], 16) * t) for i in (1, 3, 5)]
    return "#" + "".join(f"{c:02x}" for c in channels)


def grouped_breakdown(breakdown) -> pd.DataFrame:
    """One row per card: left and right limbs are merged.

    Hit chance and share add up across the pair; average damage is the chance-weighted average (the two
    sides are identical in practice)."""
    groups: dict[str, dict] = {}
    for part in breakdown:
        name = part.part.replace("left ", "").replace("right ", "").title()
        group = groups.setdefault(name, {"hit": 0.0, "weighted": 0.0, "share": 0.0, "lo": None, "hi": None})
        group["hit"] += part.hit_probability
        group["weighted"] += part.hit_probability * part.expected_damage
        group["share"] += part.damage_share
        group["lo"] = part.damage_min if group["lo"] is None else min(group["lo"], part.damage_min)
        group["hi"] = part.damage_max if group["hi"] is None else max(group["hi"], part.damage_max)
    rows = []
    for name, group in groups.items():
        rows.append({
            "Body part": name,
            "Hit chance": group["hit"],
            "Avg damage": group["weighted"] / group["hit"] if group["hit"] > 0 else 0.0,
            "Share": group["share"],
            "Min damage": group["lo"],
            "Max damage": group["hi"],
        })
    return pd.DataFrame(rows)


def body_diagram_svg(breakdown) -> str:
    """The whole diagram as one SVG string, on its own dark panel so it looks the same in any app theme.

    Show it with st.image(svg), which draws SVG strings. (st.html strips SVG.)"""
    frame = grouped_breakdown(breakdown).set_index("Body part")
    top = max(float(frame["Share"].max()), 1e-9)
    colour = {name: heat_color(row["Share"] / top) for name, row in frame.iterrows()}
    tip = {
        name: (f"{name}: {row['Hit chance'] * 100:.1f}% of hits, {row['Avg damage']:,.0f} average damage "
               f"(range {row['Min damage']:,}-{row['Max damage']:,}), {row['Share'] * 100:.1f}% of damage per hit")
        for name, row in frame.iterrows()
    }

    parts = [
        f'<svg viewBox="-3 -3 {VIEW_W + 6} {VIEW_H + 6}" width="100%" style="max-width:{VIEW_W}px;display:block;margin:0 auto;'
        f'font-family:Helvetica,Arial,sans-serif" role="img" aria-label="Damage by body part">',
        f'<rect x="-3" y="-3" width="{VIEW_W + 6}" height="{VIEW_H + 6}" rx="14" fill="{PANEL}"/>']

    # Body: outline with a soft fill in the part's heat colour.
    parts.append(f'<g stroke="{OUTLINE}" stroke-width="2" stroke-linejoin="round">')
    for name, shape in _SHAPES:
        tag = shape[1:].split(" ")[0]
        parts.append(shape[:-2] + f' fill="{colour[name]}" fill-opacity="0.55"><title>{escape(tip[name])}</title></{tag}>')
    parts.append("</g>")

    # Leader lines and dots.
    slot = {"left": 0, "right": 0}
    layout = []
    for name, side, dot_x, dot_y in CARDS:
        row = slot[side]
        slot[side] += 1
        card_x = 0 if side == "left" else VIEW_W - CARD_W
        card_y = row * (CARD_H + CARD_GAP)
        layout.append((name, side, dot_x, dot_y, card_x, card_y))
        edge_x = card_x + CARD_W if side == "left" else card_x
        parts.append(f'<line x1="{edge_x}" y1="{card_y + CARD_H / 2}" x2="{dot_x}" y2="{dot_y}" '
                     f'stroke="{OUTLINE}" stroke-width="1.5" stroke-dasharray="5 4" opacity="0.8"/>')
    for name, _side, dot_x, dot_y, _cx, _cy in layout:
        parts.append(f'<circle cx="{dot_x}" cy="{dot_y}" r="6" fill="{colour[name]}" stroke="{OUTLINE}" '
                     f'stroke-width="2"><title>{escape(tip[name])}</title></circle>')

    # Cards.
    for name, _side, _dx, _dy, card_x, card_y in layout:
        row = frame.loc[name]
        bar_w = CARD_W - 32
        fill_w = max(2.0, bar_w * row["Share"] / top)
        parts.append(
            f'<g transform="translate({card_x},{card_y})"><title>{escape(tip[name])}</title>'
            f'<rect width="{CARD_W}" height="{CARD_H}" rx="12" fill="#202432" '
            f'stroke="{OUTLINE}" stroke-opacity="0.55" stroke-width="1.5"/>'
            f'<text x="16" y="26" font-size="17" font-weight="700" fill="{TEXT}">{escape(name)}</text>'
            f'<text x="16" y="47" font-size="13.5" fill="{TEXT}" fill-opacity="0.8">'
            f'Hit {row["Hit chance"] * 100:.1f}% · {row["Avg damage"]:,.0f} dmg</text>'
            f'<rect x="16" y="56" width="{bar_w}" height="7" rx="3.5" fill="#3a3f50"/>'
            f'<rect x="16" y="56" width="{fill_w:.1f}" height="7" rx="3.5" fill="{colour[name]}"/>'
            f'<text x="16" y="79" font-size="12" fill="{TEXT}" fill-opacity="0.65">'
            f'{row["Share"] * 100:.1f}% of damage</text></g>')

    parts.append("</svg>")
    return "".join(parts)
