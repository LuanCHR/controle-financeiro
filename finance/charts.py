"""Gráficos (Plotly). Cada função recebe DataFrames prontos de ``analytics``
e devolve uma ``go.Figure``, sem depender do Streamlit.

Linguagem visual
----------------
* Receitas em azul e despesas em laranja (par validado para daltonismo).
* Um único tom de azul para magnitudes simples (categorias, saldo).
* Verde/âmbar/vermelho reservados para o *status* do orçamento.
* Barras finas com ponta arredondada, linhas de 2 px, grade quase invisível,
  rótulos só onde importa e dica de valores (tooltip) em todos os gráficos.
"""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.graph_objects as go

from finance import formatting as fmt

FONT = '"DM Sans Web", "DM Sans", system-ui, -apple-system, "Segoe UI", sans-serif'

INK = "#191919"  # texto principal
MUTED = "#666666"  # eixos, legenda, textos secundários
GRID = "#ECEEF1"  # linhas de grade (quase invisíveis)
AXIS = "#C9CDD3"  # linha de base
TRACK = "#EEF1F6"  # fundo das barras de orçamento
SURFACE = "#FFFFFF"

BLUE = "#257DE0"
ORANGE = "#F47230"
STATUS_COLORS = {"ok": BLUE, "atenção": "#FBB315", "estourado": "#DC3C3D"}

COLORS = {"receita": BLUE, "despesa": ORANGE}

# Passado a st.plotly_chart(config=...): remove a barra de ferramentas do Plotly.
CONFIG = {"displayModeBar": False}


def _rgba(hex_color: str, alpha: float) -> str:
    r, g, b = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r}, {g}, {b}, {alpha})"


def _base(fig: go.Figure, height: int, top: int = 8) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=0, r=12, t=top, b=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, size=13, color=MUTED),
        separators=",.",  # vírgula decimal e ponto de milhar
        showlegend=False,
        hoverlabel=dict(
            bgcolor=SURFACE,
            bordercolor=GRID,
            font=dict(family=FONT, size=13, color=INK),
        ),
    )
    return fig


def _legend(fig: go.Figure) -> go.Figure:
    fig.update_layout(
        showlegend=True,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.0,
            xanchor="left",
            x=0,
            font=dict(color=MUTED, size=13),
            bgcolor="rgba(0,0,0,0)",
        ),
    )
    return fig


def _money_y(fig: go.Figure) -> go.Figure:
    fig.update_yaxes(
        tickprefix="R$ ",
        tickformat=",.0f",
        gridcolor=GRID,
        gridwidth=1,
        zeroline=False,
        showline=False,
        ticks="",
        tickfont=dict(color=MUTED),
    )
    fig.update_xaxes(
        showgrid=False,
        zeroline=False,
        linecolor=AXIS,
        ticks="",
        tickfont=dict(color=MUTED),
    )
    return fig


def _crosshair(fig: go.Figure) -> go.Figure:
    """Linha vertical que acompanha o cursor (gráficos de linha)."""
    fig.update_xaxes(
        showspikes=True,
        spikemode="across",
        spikesnap="cursor",
        spikecolor=AXIS,
        spikethickness=1,
        spikedash="solid",
    )
    fig.update_layout(hovermode="x")
    return fig


def _end_dot(n: int, size: int = 9) -> list[int]:
    """Tamanhos de marcador: só o último ponto recebe um marcador."""
    return [0] * (n - 1) + [size] if n else []


# --------------------------------------------------------------------------- #
# Receitas x despesas por mês
# --------------------------------------------------------------------------- #
def monthly_bars(monthly: pd.DataFrame) -> go.Figure:
    """Barras agrupadas de receitas x despesas por mês."""
    labels = [fmt.short_month_label(m) for m in monthly["mes"]]
    fig = go.Figure()
    for column, name in (("receita", "Receitas"), ("despesa", "Despesas")):
        fig.add_bar(
            x=labels,
            y=monthly[column],
            name=name,
            marker=dict(color=COLORS[column], cornerradius=4),
            hovertemplate=f"{name}: <b>R$ %{{y:,.2f}}</b><extra></extra>",
        )
    fig.update_layout(barmode="group", bargap=0.42, bargroupgap=0.12, hovermode="x unified")
    _base(fig, height=360, top=36)
    _legend(fig)
    return _money_y(fig)


# --------------------------------------------------------------------------- #
# Despesas por categoria
# --------------------------------------------------------------------------- #
def category_bars(by_category: pd.DataFrame) -> go.Figure:
    """Barras horizontais com o total gasto em cada categoria (maior no topo)."""
    data = by_category.sort_values("total", ascending=False)
    fig = go.Figure(
        go.Bar(
            x=data["total"],
            y=data["category"],
            orientation="h",
            marker=dict(color=BLUE, cornerradius=4),
            text=[fmt.brl(v) for v in data["total"]],
            textposition="outside",
            textfont=dict(color=INK, size=13),
            cliponaxis=False,
            customdata=data["pct"],
            hovertemplate="%{y}<br><b>R$ %{x:,.2f}</b> (%{customdata:.1f}% das despesas)<extra></extra>",
        )
    )
    fig.update_layout(bargap=0.45)
    fig.update_xaxes(visible=False, range=[0, float(data["total"].max()) * 1.5])
    fig.update_yaxes(
        autorange="reversed",
        showgrid=False,
        linecolor=AXIS,
        ticks="",
        tickfont=dict(color=INK, size=13),
    )
    return _base(fig, height=max(260, 40 * len(data) + 20))


# --------------------------------------------------------------------------- #
# Saldo acumulado
# --------------------------------------------------------------------------- #
def balance_line(monthly: pd.DataFrame) -> go.Figure:
    """Evolução do saldo acumulado mês a mês."""
    labels = [fmt.short_month_label(m) for m in monthly["mes"]]
    values = monthly["saldo_acumulado"].tolist()
    fig = go.Figure(
        go.Scatter(
            x=labels,
            y=values,
            mode="lines+markers",
            line=dict(color=BLUE, width=2, shape="spline", smoothing=0.5),
            marker=dict(size=8, color=BLUE, line=dict(color=SURFACE, width=2)),
            fill="tozeroy",
            fillcolor=_rgba(BLUE, 0.10),
            hovertemplate="%{x}<br>Saldo acumulado: <b>R$ %{y:,.2f}</b><extra></extra>",
        )
    )
    if values:  # destaca o valor atual na ponta da linha
        fig.add_annotation(
            x=labels[-1],
            y=values[-1],
            text=f"<b>{fmt.brl(values[-1])}</b>",
            showarrow=False,
            yshift=18,
            xanchor="right",
            font=dict(color=INK, size=13),
        )
    _base(fig, height=320, top=28)
    _money_y(fig)
    return _crosshair(fig)


# --------------------------------------------------------------------------- #
# Orçamento do mês
# --------------------------------------------------------------------------- #
def budget_bars(status: pd.DataFrame) -> go.Figure:
    """Percentual do orçamento consumido por categoria.

    O trilho cinza vai até 100% (o limite): a barra que ultrapassa o trilho
    estourou o orçamento.
    """
    fig = go.Figure()
    fig.add_bar(
        x=[100] * len(status),
        y=status["category"],
        orientation="h",
        marker=dict(color=TRACK, cornerradius=4),
        hoverinfo="skip",
    )
    fig.add_bar(
        x=status["pct_used"],
        y=status["category"],
        orientation="h",
        marker=dict(color=[STATUS_COLORS[s] for s in status["status"]], cornerradius=4),
        text=[f"{p:.0f}%" for p in status["pct_used"]],
        textposition="outside",
        textfont=dict(color=INK, size=13),
        cliponaxis=False,
        customdata=status[["spent", "monthly_limit"]].to_numpy(),
        hovertemplate=(
            "%{y}<br>Gasto: <b>R$ %{customdata[0]:,.2f}</b>"
            "<br>Limite: R$ %{customdata[1]:,.2f}<extra></extra>"
        ),
    )
    top = max(115.0, float(status["pct_used"].max()) + 25)
    fig.update_layout(barmode="overlay", bargap=0.5)
    fig.update_xaxes(visible=False, range=[0, top])
    fig.update_yaxes(
        autorange="reversed",
        showgrid=False,
        linecolor="rgba(0,0,0,0)",
        ticks="",
        tickfont=dict(color=INK, size=13),
    )
    return _base(fig, height=max(280, 42 * len(status) + 20))


# --------------------------------------------------------------------------- #
# Gasto acumulado no mês
# --------------------------------------------------------------------------- #
def daily_cumulative(daily: pd.DataFrame, projection: dict[str, Any]) -> go.Figure:
    """Despesa acumulada ao longo do mês, com a projeção até o fim (se for o mês corrente)."""
    fig = go.Figure(
        go.Scatter(
            x=daily["day"],
            y=daily["cumulative"],
            mode="lines+markers",
            name="Gasto acumulado",
            line=dict(color=ORANGE, width=2),
            marker=dict(
                size=_end_dot(len(daily)), color=ORANGE, line=dict(color=SURFACE, width=2)
            ),
            hovertemplate="Dia %{x}<br>Acumulado: <b>R$ %{y:,.2f}</b><extra></extra>",
        )
    )
    if projection["is_projection"]:
        fig.add_scatter(
            x=[projection["days_elapsed"], projection["days_in_month"]],
            y=[projection["spent"], projection["projected"]],
            mode="lines+markers",
            name="Projeção",
            line=dict(color=_rgba(ORANGE, 0.7), width=2, dash="dot"),
            marker=dict(size=[0, 9], color=ORANGE, line=dict(color=SURFACE, width=2)),
            hovertemplate="Dia %{x}<br>Projeção: <b>R$ %{y:,.2f}</b><extra></extra>",
        )
        fig.add_annotation(
            x=projection["days_in_month"],
            y=projection["projected"],
            text=f"<b>{fmt.brl(projection['projected'])}</b>",
            showarrow=False,
            yshift=18,
            xanchor="right",
            font=dict(color=INK, size=13),
        )
    fig.update_xaxes(
        title=dict(text="Dia do mês", font=dict(color=MUTED, size=12)),
        range=[0.5, projection["days_in_month"] + 0.5],
        tick0=5,
        dtick=5,
    )
    _base(fig, height=320, top=36 if projection["is_projection"] else 28)
    if projection["is_projection"]:
        _legend(fig)
    _money_y(fig)
    return _crosshair(fig)
