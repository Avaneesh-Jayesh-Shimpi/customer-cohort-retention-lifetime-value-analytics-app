"""Plotly chart builders for the Streamlit dashboard."""

from __future__ import annotations

from typing import Iterable

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from src.retention import RetentionResult, overall_retention_curve

FONT_FAMILY = "Inter, Segoe UI, Aptos, system-ui, -apple-system, sans-serif"
INK = "#1C1917"
MUTED = "#78716C"
GRID = "#EFECE6"
ROSE = "#E11D48"
TEAL = "#0F766E"
AMBER = "#D97706"

SERIES_COLORS = [
    "#E11D48",
    "#0F766E",
    "#D97706",
    "#2563EB",
    "#7C3AED",
    "#DB2777",
    "#059669",
    "#EA580C",
    "#4F46E5",
    "#0891B2",
    "#9333EA",
    "#65A30D",
]

CUSTOMER_SCALE = [
    [0.0, "#FBFBFA"],
    [0.15, "#FFF1F2"],
    [0.35, "#FECDD3"],
    [0.55, "#FB7185"],
    [0.78, "#E11D48"],
    [1.0, "#881337"],
]

REVENUE_SCALE = [
    [0.0, "#FAFBFA"],
    [0.15, "#ECFDF5"],
    [0.35, "#CCFBF1"],
    [0.55, "#5EEAD4"],
    [0.78, "#0D9488"],
    [1.0, "#115E59"],
]


def cohort_label(cohort_month: pd.Timestamp) -> str:
    return pd.Timestamp(cohort_month).strftime("%b %Y")


def _base_layout(height: int) -> dict:
    return {
        "height": height,
        "font": {"family": FONT_FAMILY, "color": INK, "size": 12},
        "paper_bgcolor": "rgba(0,0,0,0)",
        "plot_bgcolor": "rgba(0,0,0,0)",
        "hoverlabel": {
            "bgcolor": "#FFFFFF",
            "bordercolor": "#E7E5E4",
            "font": {"family": FONT_FAMILY, "size": 12, "color": INK},
        },
    }


def _text_colour(value: float, zmax: float) -> str:
    if not np.isfinite(value):
        return INK
    normalised = max(0.0, min(1.0, value / zmax))
    return "#FFFFFF" if normalised >= 0.55 else INK


def _heat_cell_text(pct: float) -> str:
    if not np.isfinite(pct):
        return ""
    if pct <= 0:
        return "0%"
    if pct >= 10:
        return f"{pct:.0f}%"
    return f"{pct:.1f}%"


def cohort_heatmap(result: RetentionResult, kind: str = "customer") -> go.Figure:
    """Build the annotated cohort heat map for customer or revenue retention."""
    if kind not in {"customer", "revenue"}:
        raise ValueError("kind must be 'customer' or 'revenue'")

    matrix = result.customer_retention if kind == "customer" else result.revenue_retention
    counts = result.customer_counts if kind == "customer" else result.revenue
    labels = [
        f"{cohort_label(cohort)} · {int(size):,}"
        for cohort, size in result.cohort_sizes.items()
    ]
    columns = [int(c) for c in matrix.columns]
    rows = list(matrix.index)

    z = (matrix.to_numpy(dtype=float) * 100.0)
    hover: list[list[str]] = []
    annotations: list[dict] = []

    if kind == "customer":
        scale = CUSTOMER_SCALE
        zmax = 100.0
        tickvals = [0, 25, 50, 75, 100]
        ticktext = ["0%", "25%", "50%", "75%", "100%"]
    else:
        scale = REVENUE_SCALE
        zmax = 150.0
        tickvals = [0, 50, 100, 150]
        ticktext = ["0%", "50%", "100%", "150%+"]

    for row_pos, cohort in enumerate(rows):
        label = labels[row_pos]
        hover_row: list[str] = []
        for col_pos, age in enumerate(columns):
            value = z[row_pos, col_pos]
            if not np.isfinite(value):
                hover_row.append("")
                continue
            if kind == "customer":
                active = int(result.customer_counts.iloc[row_pos, col_pos])
                size = int(result.cohort_sizes.loc[cohort])
                hover_row.append(
                    f"<b>{label}</b> · Month {age}<br>"
                    f"Customer retention: <b>{value:.1f}%</b><br>"
                    f"{active:,} of {size:,} customers active"
                )
            else:
                revenue = float(result.revenue.iloc[row_pos, col_pos])
                month0 = float(result.revenue.iloc[row_pos, 0])
                hover_row.append(
                    f"<b>{label}</b> · Month {age}<br>"
                    f"Revenue retention: <b>{value:.1f}%</b><br>"
                    f"£{revenue:,.0f} vs £{month0:,.0f} in month 0"
                )
            annotations.append(
                {
                    "x": age,
                    "y": label,
                    "text": _heat_cell_text(value),
                    "showarrow": False,
                    "font": {
                        "family": FONT_FAMILY,
                        "size": 10.2,
                        "color": _text_colour(value, zmax),
                    },
                }
            )
        hover.append(hover_row)

    height = max(430, 112 + 27 * len(rows))
    figure = go.Figure(
        go.Heatmap(
            z=z,
            x=columns,
            y=labels,
            colorscale=scale,
            zmin=0,
            zmax=zmax,
            xgap=3,
            ygap=3,
            hoverinfo="text",
            hovertext=hover,
            showscale=True,
            colorbar={
                "tickvals": tickvals,
                "ticktext": ticktext,
                "len": 0.52,
                "thickness": 9,
                "x": 1.016,
                "outlinewidth": 0,
                "tickfont": {"size": 10, "color": MUTED, "family": FONT_FAMILY},
                "ypad": 4,
            },
        )
    )
    figure.update_layout(
        **_base_layout(height),
        margin={"l": 132, "r": 56, "t": 6, "b": 58},
        xaxis={
            "type": "linear",
            "range": [-0.5, len(columns) - 0.5],
            "tickmode": "array",
            "tickvals": columns,
            "ticktext": [f"M{c}" for c in columns],
            "tickfont": {"size": 10.5, "color": MUTED},
            "fixedrange": True,
            "showgrid": False,
            "zeroline": False,
            "title": {
                "text": "Months since first purchase",
                "font": {"size": 11, "color": MUTED},
                "standoff": 10,
            },
        },
        yaxis={
            "type": "category",
            "autorange": "reversed",
            "tickmode": "array",
            "tickvals": labels,
            "ticktext": labels,
            "tickfont": {"size": 11, "color": "#44403C"},
            "fixedrange": True,
            "showgrid": False,
            "zeroline": False,
        },
        annotations=annotations,
        showlegend=False,
        dragmode=False,
    )
    return figure


def retention_curve_chart(
    result: RetentionResult,
    selected_cohorts: Iterable[pd.Timestamp],
    metric: str = "customer",
) -> go.Figure:
    """Compare retention curves for selected cohorts against the weighted average."""
    if metric not in {"customer", "revenue"}:
        raise ValueError("metric must be 'customer' or 'revenue'")
    matrix = result.customer_retention if metric == "customer" else result.revenue_retention
    overall = overall_retention_curve(result, metric)

    figure = go.Figure()
    selected = sorted({pd.Timestamp(c) for c in selected_cohorts})
    max_value = float(overall["rate"].max()) if overall["rate"].notna().any() else 0.0

    for index, cohort in enumerate(selected):
        if cohort not in matrix.index:
            continue
        series = matrix.loc[cohort].dropna()
        if series.empty:
            continue
        label = f"{cohort_label(cohort)} ({int(result.cohort_sizes.loc[cohort]):,})"
        max_value = max(max_value, float(series.max()))
        figure.add_trace(
            go.Scatter(
                x=series.index.astype(int),
                y=series.to_numpy(dtype=float),
                mode="lines+markers",
                name=label,
                line={"color": SERIES_COLORS[index % len(SERIES_COLORS)], "width": 2.4},
                marker={"size": 5, "line": {"width": 0}},
                hovertemplate="%{y:.1%}<extra></extra>",
            )
        )

    figure.add_trace(
        go.Scatter(
            x=overall["month_index"].astype(int),
            y=overall["rate"],
            mode="lines",
            name="Cohort-weighted average",
            line={"color": INK, "width": 2.6, "dash": "dash"},
            hovertemplate="%{y:.1%}<extra></extra>",
        )
    )

    if result.max_age >= 2:
        figure.add_vline(
            x=2,
            line_width=1,
            line_dash="dot",
            line_color="#B8B2AA",
        )
        figure.add_annotation(
            x=2,
            yref="paper",
            y=1.035,
            text="Month 2",
            showarrow=False,
            font={"size": 10, "color": MUTED, "family": FONT_FAMILY},
            xanchor="center",
        )

    upper = 1.06 if metric == "customer" else max(1.04, max_value * 1.08)
    if metric == "customer":
        upper = min(upper, 1.08)
    dtick = 1 if result.max_age <= 14 else 2

    figure.update_layout(
        **_base_layout(490),
        margin={"l": 58, "r": 188, "t": 58, "b": 56},
        hovermode="x unified",
        xaxis={
            "title": {
                "text": "Months since first purchase",
                "font": {"size": 11, "color": MUTED},
                "standoff": 10,
            },
            "range": [-0.35, result.max_age + 0.35],
            "tickmode": "linear",
            "tick0": 0,
            "dtick": dtick,
            "showgrid": False,
            "zeroline": False,
            "tickfont": {"size": 10.5, "color": MUTED},
            "hoverformat": "",
        },
        yaxis={
            "title": {
                "text": "Retention rate",
                "font": {"size": 11, "color": MUTED},
                "standoff": 8,
            },
            "range": [0, upper],
            "tickformat": ".0%",
            "gridcolor": GRID,
            "zeroline": False,
            "tickfont": {"size": 10.5, "color": MUTED},
        },
        legend={
            "orientation": "v",
            "x": 1.02,
            "xanchor": "left",
            "y": 1.0,
            "yanchor": "top",
            "bgcolor": "rgba(0,0,0,0)",
            "font": {"size": 11, "color": "#44403C"},
            "itemsizing": "constant",
        },
    )
    return figure


def ltv_trajectory_chart(
    curves: pd.DataFrame,
    overall: pd.DataFrame,
    selected_cohorts: Iterable[pd.Timestamp],
    horizon: int,
) -> go.Figure:
    """Cumulative revenue per customer by cohort age, with a same-age marker."""
    figure = go.Figure()
    selected = sorted({pd.Timestamp(c) for c in selected_cohorts})
    max_value = float(overall["cumulative_ltv"].max()) if overall["cumulative_ltv"].notna().any() else 0.0
    max_age = int(overall["month_index"].max()) if not overall.empty else 0

    for index, cohort in enumerate(selected):
        subset = curves.loc[curves["cohort_month"] == cohort].sort_values("month_index")
        if subset.empty:
            continue
        size = int(subset["cohort_customers"].iloc[0])
        label = f"{cohort_label(cohort)} ({size:,})"
        max_value = max(max_value, float(subset["cumulative_ltv"].max()))
        figure.add_trace(
            go.Scatter(
                x=subset["month_index"].astype(int),
                y=subset["cumulative_ltv"].to_numpy(dtype=float),
                mode="lines+markers",
                name=label,
                line={"color": SERIES_COLORS[index % len(SERIES_COLORS)], "width": 2.4},
                marker={"size": 4.5, "line": {"width": 0}},
                hovertemplate="£%{y:,.0f}<extra></extra>",
            )
        )

    figure.add_trace(
        go.Scatter(
            x=overall["month_index"].astype(int),
            y=overall["cumulative_ltv"],
            mode="lines",
            name="Weighted average (all cohorts)",
            line={"color": INK, "width": 2.6, "dash": "dash"},
            hovertemplate="£%{y:,.0f}<extra></extra>",
        )
    )

    figure.add_vline(
        x=horizon,
        line_width=1.2,
        line_dash="dot",
        line_color="#B8B2AA",
    )
    figure.add_annotation(
        x=horizon,
        yref="paper",
        y=1.035,
        text=f"Comparison age · M{horizon}",
        showarrow=False,
        font={"size": 10, "color": MUTED, "family": FONT_FAMILY},
        xanchor="center",
    )

    figure.update_layout(
        **_base_layout(490),
        margin={"l": 64, "r": 200, "t": 58, "b": 56},
        hovermode="x unified",
        xaxis={
            "title": {
                "text": "Months since first purchase",
                "font": {"size": 11, "color": MUTED},
                "standoff": 10,
            },
            "range": [-0.35, max_age + 0.35],
            "tickmode": "linear",
            "tick0": 0,
            "dtick": 1 if max_age <= 14 else 2,
            "showgrid": False,
            "zeroline": False,
            "tickfont": {"size": 10.5, "color": MUTED},
            "hoverformat": "",
        },
        yaxis={
            "title": {
                "text": "Cumulative revenue per customer",
                "font": {"size": 11, "color": MUTED},
                "standoff": 8,
            },
            "range": [0, max(1.0, max_value) * 1.08],
            "tickprefix": "£",
            "tickformat": ",.0f",
            "gridcolor": GRID,
            "zeroline": False,
            "tickfont": {"size": 10.5, "color": MUTED},
        },
        legend={
            "orientation": "v",
            "x": 1.02,
            "xanchor": "left",
            "y": 1.0,
            "yanchor": "top",
            "bgcolor": "rgba(0,0,0,0)",
            "font": {"size": 11, "color": "#44403C"},
            "itemsizing": "constant",
        },
    )
    return figure


def _empty_chart(message: str, height: int = 320) -> go.Figure:
    figure = go.Figure()
    figure.add_annotation(
        x=0.5,
        y=0.5,
        xref="paper",
        yref="paper",
        text=message,
        showarrow=False,
        font={"size": 13, "color": MUTED, "family": FONT_FAMILY},
    )
    figure.update_layout(
        **_base_layout(height),
        margin={"l": 20, "r": 20, "t": 20, "b": 20},
        xaxis={"visible": False},
        yaxis={"visible": False},
    )
    return figure


def market_bar_chart(
    summary: pd.DataFrame,
    column: str,
    metric_label: str,
    value_type: str = "pct",
    top_n: int = 10,
    min_customers: int = 10,
) -> go.Figure:
    """Horizontal comparison of markets, ranked by revenue then plotted by value."""
    plot_df = summary.loc[
        summary["customers"] >= min_customers, ["country", "customers", "revenue", column]
    ].dropna(subset=[column])
    plot_df = plot_df.sort_values("revenue", ascending=False).head(top_n)
    if plot_df.empty:
        return _empty_chart(
            f"No markets with at least {min_customers} customers have a value at this horizon."
        )

    plot_df = plot_df.sort_values(column, ascending=True).copy()
    plot_df["label"] = plot_df["country"] + " · " + plot_df["customers"].map(lambda n: f"{int(n):,}")
    values = plot_df[column].astype(float)

    if value_type == "pct":
        text = [f"{v * 100:.1f}%" for v in values]
        hover_value = [f"{v * 100:.1f}%" for v in values]
        tickformat = ".0%"
        tickprefix = None
    else:
        text = [f"£{v:,.0f}" for v in values]
        hover_value = [f"£{v:,.0f}" for v in values]
        tickformat = ",.0f"
        tickprefix = "£"

    customdata = np.column_stack(
        [
            plot_df["customers"].astype(int),
            plot_df["revenue"].astype(float),
            np.array(hover_value, dtype=object),
        ]
    )

    height = max(285, 72 + 36 * len(plot_df))
    x_max = float(values.max())
    figure = go.Figure(
        go.Bar(
            x=values,
            y=plot_df["label"],
            orientation="h",
            marker={"color": "rgba(15, 118, 110, 0.88)", "line": {"width": 0}},
            text=text,
            textposition="outside",
            cliponaxis=False,
            textfont={"size": 11, "color": "#44403C", "family": FONT_FAMILY},
            customdata=customdata,
            hovertemplate=(
                "<b>%{y}</b><br>"
                + metric_label
                + ": %{customdata[2]}<br>"
                + "Revenue: £%{customdata[1]:,.0f}<extra></extra>"
            ),
        )
    )
    figure.update_layout(
        **_base_layout(height),
        margin={"l": 160, "r": 62, "t": 8, "b": 48},
        bargap=0.34,
        xaxis={
            "title": {
                "text": metric_label,
                "font": {"size": 11, "color": MUTED},
                "standoff": 8,
            },
            "range": [0, x_max * 1.24 if x_max > 0 else 1],
            "tickformat": tickformat,
            "tickprefix": tickprefix,
            "gridcolor": GRID,
            "zeroline": False,
            "tickfont": {"size": 10.5, "color": MUTED},
        },
        yaxis={
            "type": "category",
            "categoryorder": "array",
            "categoryarray": plot_df["label"].tolist(),
            "showgrid": False,
            "zeroline": False,
            "tickfont": {"size": 11, "color": "#44403C"},
        },
        showlegend=False,
    )
    return figure


def new_returning_retention_chart(monthly: pd.DataFrame) -> go.Figure:
    """Next-month retention for new cohorts vs active returning customers."""
    plot_df = monthly.loc[monthly["has_next_month"]].copy()
    if plot_df.empty:
        return _empty_chart(
            "Select a date range spanning at least two months to see next-month retention.",
            height=400,
        )

    figure = go.Figure()
    figure.add_trace(
        go.Scatter(
            x=plot_df["month"],
            y=plot_df["new_next_month_retention"],
            mode="lines+markers",
            name="New (M1 retention)",
            line={"color": AMBER, "width": 2.5},
            marker={"size": 6, "line": {"width": 0}},
            hovertemplate="%{y:.1%}<extra></extra>",
        )
    )
    figure.add_trace(
        go.Scatter(
            x=plot_df["month"],
            y=plot_df["returning_next_month_retention"],
            mode="lines+markers",
            name="Returning (next month)",
            line={"color": TEAL, "width": 2.5},
            marker={"size": 6, "line": {"width": 0}},
            hovertemplate="%{y:.1%}<extra></extra>",
        )
    )

    observed = pd.concat(
        [plot_df["new_next_month_retention"], plot_df["returning_next_month_retention"]]
    ).dropna()
    max_value = float(observed.max()) if not observed.empty else 0.5

    figure.update_layout(
        **_base_layout(400),
        margin={"l": 52, "r": 16, "t": 56, "b": 48},
        hovermode="x unified",
        xaxis={
            "tickformat": "%b %y",
            "nticks": 7,
            "showgrid": False,
            "zeroline": False,
            "tickfont": {"size": 10.5, "color": MUTED},
            "hoverformat": "%b %Y",
        },
        yaxis={
            "range": [0, min(1.05, max(0.5, max_value * 1.22))],
            "tickformat": ".0%",
            "gridcolor": GRID,
            "zeroline": False,
            "tickfont": {"size": 10.5, "color": MUTED},
        },
        legend={
            "orientation": "h",
            "x": 0,
            "xanchor": "left",
            "y": 1.14,
            "yanchor": "bottom",
            "bgcolor": "rgba(0,0,0,0)",
            "font": {"size": 11, "color": "#44403C"},
            "itemsizing": "constant",
        },
    )
    return figure


def new_returning_revenue_chart(monthly: pd.DataFrame) -> go.Figure:
    """100% stacked monthly revenue mix: new vs returning customers."""
    if monthly.empty:
        return _empty_chart("No monthly revenue to display.", height=400)

    figure = go.Figure()
    figure.add_trace(
        go.Bar(
            x=monthly["month"],
            y=monthly["new_revenue_share"],
            name="New customers",
            marker={"color": AMBER, "line": {"width": 0}},
            customdata=monthly["new_revenue"],
            hovertemplate="New: £%{customdata:,.0f} (%{y:.1%})<extra></extra>",
        )
    )
    figure.add_trace(
        go.Bar(
            x=monthly["month"],
            y=monthly["returning_revenue_share"],
            name="Returning customers",
            marker={"color": TEAL, "line": {"width": 0}},
            customdata=monthly["returning_revenue"],
            hovertemplate="Returning: £%{customdata:,.0f} (%{y:.1%})<extra></extra>",
        )
    )

    figure.update_layout(
        **_base_layout(400),
        margin={"l": 52, "r": 16, "t": 56, "b": 48},
        barmode="stack",
        bargap=0.28,
        hovermode="x unified",
        xaxis={
            "tickformat": "%b %y",
            "nticks": 7,
            "showgrid": False,
            "zeroline": False,
            "tickfont": {"size": 10.5, "color": MUTED},
            "hoverformat": "%b %Y",
        },
        yaxis={
            "range": [0, 1],
            "tickformat": ".0%",
            "gridcolor": GRID,
            "zeroline": False,
            "tickfont": {"size": 10.5, "color": MUTED},
        },
        legend={
            "orientation": "h",
            "x": 0,
            "xanchor": "left",
            "y": 1.14,
            "yanchor": "bottom",
            "bgcolor": "rgba(0,0,0,0)",
            "font": {"size": 11, "color": "#44403C"},
            "itemsizing": "constant",
        },
    )
    return figure
