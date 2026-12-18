"""Body-part map for the per-hit damage breakdown.

Draws a simple human figure with one shape per body part from torn_model.body_part_breakdown().
Each shape is shaded by that part's share of the weapon's expected damage per hit, and labelled with
the chance a landed hit strikes it and the average damage when it does.

Kept free of Streamlit so it can be tested on its own.
"""

from __future__ import annotations

import altair as alt
import pandas as pd

# part: (x1, y1, x2, y2, corner radius, label position)
# Coordinates are in a 400 x 390 drawing space (y grows downward). Label position is "inside" (text
# drawn on the shape) or "left" / "right" (text drawn beside the body with a leader line).
SHAPES = {
    "head":       (172, 6, 228, 62, 28, "inside"),
    "throat":     (190, 65, 210, 83, 5, "left"),
    "chest":      (150, 88, 250, 150, 10, "inside"),
    "heart":      (213, 106, 239, 132, 13, "right"),
    "stomach":    (154, 153, 246, 200, 8, "inside"),
    "groin":      (166, 202, 234, 240, 8, "inside"),
    "left arm":   (112, 90, 146, 195, 12, "left"),
    "right arm":  (254, 90, 288, 195, 12, "right"),
    "left hand":  (108, 199, 148, 236, 12, "left"),
    "right hand": (252, 199, 292, 236, 12, "right"),
    "left leg":   (147, 244, 198, 340, 12, "inside"),
    "right leg":  (202, 244, 253, 340, 12, "inside"),
    "left foot":  (142, 344, 197, 382, 12, "inside"),
    "right foot": (203, 344, 258, 382, 12, "inside"),
}

WIDTH, HEIGHT = 520, 507          # pixels; 1.3 px per drawing unit in both directions
X_DOMAIN, Y_DOMAIN = [0, 400], [390, 0]
HEAT_STOPS = ["#eef1f5", "#f7dc8e", "#f0963c", "#c4321f"]   # least to most share of damage


def heat_color(fraction: float) -> str:
    """Colour for a 0-1 position along HEAT_STOPS, blended in RGB."""
    fraction = min(1.0, max(0.0, fraction))
    position = fraction * (len(HEAT_STOPS) - 1)
    index = min(int(position), len(HEAT_STOPS) - 2)
    t = position - index
    low, high = HEAT_STOPS[index], HEAT_STOPS[index + 1]
    channels = [round(int(low[i:i + 2], 16) * (1 - t) + int(high[i:i + 2], 16) * t) for i in (1, 3, 5)]
    return "#" + "".join(f"{c:02x}" for c in channels)


def breakdown_frame(breakdown) -> pd.DataFrame:
    """One row per body part, with display values and the drawing geometry."""
    rows = []
    for part in breakdown:
        x1, y1, x2, y2, radius, label_side = SHAPES[part.part]
        rows.append({
            "key": part.part,
            "Body part": part.part.title(),
            "Hit chance": part.hit_probability,
            "Avg damage": part.expected_damage,
            "Share": part.damage_share,
            "Min damage": part.damage_min,
            "Max damage": part.damage_max,
            "x1": x1, "y1": y1, "x2": x2, "y2": y2, "radius": radius, "label_side": label_side,
            "cx": (x1 + x2) / 2, "cy": (y1 + y2) / 2,
        })
    frame = pd.DataFrame(rows)
    frame["Hit text"] = frame["Hit chance"].map(lambda p: f"{p * 100:.1f}% hit")
    frame["Dmg text"] = frame["Avg damage"].map(lambda d: f"{d:,.0f} dmg")
    frame["Share text"] = frame["Share"].map(lambda s: f"{s * 100:.1f}% of dmg")
    return frame


def body_map_chart(breakdown) -> alt.Chart:
    """Altair chart of the body, shaded by share of damage. `breakdown` is a list of BodyPartDamage."""
    df = breakdown_frame(breakdown)
    top = max(float(df["Share"].max()), 1e-9)
    # Dark text on pale shapes, white text on the strongest ones.
    df["text_color"] = ["#ffffff" if share >= 0.6 * top else "#1f2328" for share in df["Share"]]
    df["fill"] = [heat_color(share / top) for share in df["Share"]]

    x_scale = alt.Scale(domain=X_DOMAIN, nice=False)
    y_scale = alt.Scale(domain=Y_DOMAIN, nice=False)
    no_axis = alt.Axis(title=None, labels=False, ticks=False, domain=False, grid=False)
    tooltip = [
        alt.Tooltip("Body part:N"),
        alt.Tooltip("Hit chance:Q", format=".2%", title="Chance a hit lands here"),
        alt.Tooltip("Avg damage:Q", format=",.1f", title="Average damage when hit"),
        alt.Tooltip("Share:Q", format=".1%", title="Share of damage per hit"),
        alt.Tooltip("Min damage:Q", format=","),
        alt.Tooltip("Max damage:Q", format=","),
    ]

    def encode_xy(chart, x, y):
        return chart.encode(x=alt.X(x, scale=x_scale, axis=no_axis), y=alt.Y(y, scale=y_scale, axis=no_axis))

    # Leader lines for parts labelled beside the body (drawn first, shapes sit on top of them).
    outside = df[df["label_side"] != "inside"].copy()
    outside["label_x"] = outside["label_side"].map({"left": 90, "right": 310})
    outside["edge_x"] = outside.apply(lambda r: r["x1"] if r["label_side"] == "left" else r["x2"], axis=1)
    outside["label_x_line"] = outside["label_side"].map({"left": 94, "right": 306})
    # Throat and heart sit on the centre line, so their labels go on the near side of the body.
    outside.loc[outside["key"] == "throat", ["label_x", "label_x_line"]] = [150, 156]
    outside.loc[outside["key"] == "heart", ["label_x", "label_x_line"]] = [310, 306]
    outside.loc[outside["key"] == "heart", "y_label"] = 78
    outside["y_label"] = outside["y_label"].fillna(outside["cy"])
    leader = (alt.Chart(outside).mark_rule(color="#8b949e", strokeWidth=1)
              .encode(x=alt.X("edge_x:Q", scale=x_scale, axis=no_axis),
                      x2="label_x_line:Q",
                      y=alt.Y("cy:Q", scale=y_scale, axis=no_axis),
                      y2="y_label:Q"))

    # mark_rect has one corner radius per layer, so shapes are grouped by radius (smallest first).
    rounded = []
    for radius in sorted(df["radius"].unique()):
        subset = df[df["radius"] == radius]
        rounded.append(
            encode_xy(alt.Chart(subset).mark_rect(cornerRadius=float(radius), stroke="#57606a", strokeWidth=1),
                      "x1:Q", "y1:Q").encode(
                x2="x2:Q", y2="y2:Q",
                color=alt.Color("fill:N", scale=None),
                tooltip=tooltip))

    def text_layer(data, y_field, field, size, bold=False, on_shape=True, align="center", x_field="cx"):
        mark = alt.Chart(data).mark_text(
            fontSize=size, fontWeight="bold" if bold else "normal", align=align, baseline="middle")
        enc = encode_xy(mark, f"{x_field}:Q", f"{y_field}:Q").encode(text=f"{field}:N", tooltip=tooltip)
        # Text on a shape picks dark or white for contrast; text beside the body keeps the theme's colour.
        return enc.encode(color=alt.Color("text_color:N", scale=None)) if on_shape else enc

    inside = df[df["label_side"] == "inside"].copy()
    inside.loc[inside["key"] == "chest", "cx"] = 180   # keep the chest text clear of the heart
    inside["y_name"] = inside["cy"] - 11
    inside["y_hit"] = inside["cy"]
    inside["y_dmg"] = inside["cy"] + 11
    layers = rounded + [
        leader,
        text_layer(inside, "y_name", "Body part", 12, bold=True),
        text_layer(inside, "y_hit", "Hit text", 11),
        text_layer(inside, "y_dmg", "Dmg text", 11),
    ]
    for side, align in (("left", "right"), ("right", "left")):
        label_rows = outside[outside["label_side"] == side].copy()
        if label_rows.empty:
            continue
        label_rows["y_name"] = label_rows["y_label"] - 11
        label_rows["y_hit"] = label_rows["y_label"]
        label_rows["y_dmg"] = label_rows["y_label"] + 11
        layers += [
            text_layer(label_rows, "y_name", "Body part", 12, bold=True, on_shape=False, align=align, x_field="label_x"),
            text_layer(label_rows, "y_hit", "Hit text", 11, on_shape=False, align=align, x_field="label_x"),
            text_layer(label_rows, "y_dmg", "Dmg text", 11, on_shape=False, align=align, x_field="label_x"),
        ]
    return alt.layer(*layers).properties(width=WIDTH, height=HEIGHT).configure_view(stroke=None)
