"""
Bloque D — Interpretación de variables de decisión (T, P, y, r, ε)
Genera D-01 a D-10 en Modelo/fig_variables/
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from viz.utils import (
    ETAPA_COLOR,
    cargar_rutas,
    cargar_variables,
    guardar,
    parsear_instancia,
    uncovered_set,
)

# ---------------------------------------------------------------------------
# Constantes específicas del bloque D
# ---------------------------------------------------------------------------
D1, D2, D3, D4 = 240, 480, 720, 960
D_CENTRO   = {0: D1, 1: D2, 2: D3, 3: D4}
TRANS_COLOR = {"0→1": "#9B59B6", "1→2": "#E67E22", "2→3": "#E74C3C"}
BETA        = {1: 10, 2: 20, 3: 40}


# ---------------------------------------------------------------------------
# Carga de datos
# ---------------------------------------------------------------------------

def _cargar_datos(norel_run: Path, ws_run: Path, instancia: Path):
    trips = parsear_instancia(instancia)
    trip_a = trips.set_index("viaje_id")["a_min"]

    norel_all = cargar_variables(norel_run)
    ws_all    = cargar_variables(ws_run)
    norel_cov = norel_all[norel_all["cubierto"] == 1].copy()
    ws_cov    = ws_all[ws_all["cubierto"] == 1].copy()

    norel_uncov = uncovered_set(norel_all)
    ws_uncov    = uncovered_set(ws_all)
    cronicos    = norel_uncov & ws_uncov

    norel_rutas = cargar_rutas(norel_run)
    ws_rutas    = cargar_rutas(ws_run)

    print(f"  Cubiertos — norel: {len(norel_cov)} | ws: {len(ws_cov)}")
    return trips, trip_a, norel_all, ws_all, norel_cov, ws_cov, norel_uncov, ws_uncov, cronicos, norel_rutas, ws_rutas


# ---------------------------------------------------------------------------
# Funciones lógicas del bloque D (módulo-nivel para testabilidad)
# ---------------------------------------------------------------------------

def _get_transiciones(vars_df: pd.DataFrame) -> pd.DataFrame:
    """Detecta cambios de etapa P→P+1 por ruta y estima T de transición."""
    rows = []
    for ruta_id, grp in vars_df[vars_df["cubierto"] == 1].groupby("ruta_id"):
        grp = grp.sort_values("posicion_en_ruta")
        ps  = grp["P"].values
        ts  = grp["T"].values
        for k in range(len(ps) - 1):
            if ps[k] < ps[k + 1]:
                rows.append({
                    "ruta_id":    ruta_id,
                    "from_stage": int(ps[k]),
                    "to_stage":   int(ps[k + 1]),
                    "T_trans":    (ts[k] + ts[k + 1]) / 2,
                })
    return pd.DataFrame(rows)


def _calcular_eps_totales(vars_df: pd.DataFrame) -> pd.DataFrame:
    """Suma total de eps por viaje y ventana (h1+h2+h3 en valor absoluto)."""
    df = vars_df[vars_df["cubierto"] == 1].set_index("viaje_id").copy()
    result = {}
    for w in range(9):
        cols = [f"eps_w{w}_h{h}" for h in range(1, 4)]
        result[f"w{w}"] = df[cols].abs().sum(axis=1)
    return pd.DataFrame(result)


def _cdf_cobertura(uncov_set: set, trips_sorted: pd.DataFrame, n_total: int) -> tuple:
    """CDF acumulada de cobertura: devuelve (xs_a_min, ys_pct_cubiertos)."""
    cubiertos_acum = 0
    xs, ys = [], []
    for _, row in trips_sorted.iterrows():
        if row["viaje_id"] not in uncov_set:
            cubiertos_acum += 1
        xs.append(row["a_min"])
        ys.append(cubiertos_acum / n_total * 100)
    return xs, ys


# ---------------------------------------------------------------------------
# Visualizaciones
# ---------------------------------------------------------------------------

def main(norel_run: Path, ws_run: Path, instancia: Path, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    print("Cargando datos...")
    (trips, trip_a,
     norel_all, ws_all,
     norel_cov, ws_cov,
     norel_uncov, ws_uncov, cronicos,
     norel_rutas, ws_rutas) = _cargar_datos(norel_run, ws_run, instancia)

    print("\nGenerando gráficos...")

    # -----------------------------------------------------------------------
    # D-01 · Distribución de T por etapa (violin + boxplot)
    # -----------------------------------------------------------------------
    fig, axes = plt.subplots(1, 4, figsize=(14, 5), sharey=False)
    for ax, p in zip(axes, range(4)):
        d_norel = norel_cov[norel_cov["P"] == p]["T"].values
        d_ws    = ws_cov[ws_cov["P"] == p]["T"].values
        parts   = ax.violinplot([d_norel, d_ws], positions=[1, 2], showmedians=True,
                                showextrema=False, widths=0.6)
        for body, color in zip(parts["bodies"], ["#2166AC", "#D6604D"]):
            body.set_facecolor(color); body.set_alpha(0.65)
        parts["cmedians"].set_color("black"); parts["cmedians"].set_lw(2)

        centro = D_CENTRO[p]
        ax.axhline(centro, color=ETAPA_COLOR[p], lw=1.5, ls="--",
                   label=f"D{p+1}={centro}")
        ax.legend(fontsize=7)
        ax.set_xticks([1, 2]); ax.set_xticklabels(["norel", "ws"], fontsize=9)
        ax.set_ylabel("T acumulado (min)" if p == 0 else "")
        ax.set_title(f"Etapa P={p}\nn={len(d_norel)}/{len(d_ws)}",
                     fontsize=9, fontweight="bold", color=ETAPA_COLOR[p])
        ax.grid(axis="y", alpha=0.3)

    fig.suptitle(
        "D-01 · Distribución de T (tiempo acumulado) por etapa — norel vs ws\n"
        "Línea discontinua = centro objetivo D_q",
        fontsize=11, fontweight="bold",
    )
    fig.tight_layout()
    guardar(fig, out_dir, "D-01_distribucion_T_por_etapa.png")

    # -----------------------------------------------------------------------
    # D-02 · Scatter T vs posición en ruta, coloreado por etapa
    # -----------------------------------------------------------------------
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), sharey=True, sharex=True)
    for ax, (df, etiq) in zip(axes, [(norel_cov, "norel"), (ws_cov, "ws")]):
        for p in range(4):
            sub = df[df["P"] == p]
            ax.scatter(sub["posicion_en_ruta"], sub["T"],
                       c=ETAPA_COLOR[p], alpha=0.25, s=8,
                       label=f"Etapa {p}" if etiq == "norel" else "")
        for d, label in [(D1, "D₁"), (D2, "D₂"), (D3, "D₃"), (D4, "D₄")]:
            ax.axhline(d, color="#333333", lw=0.7, ls=":", alpha=0.5)
            ax.text(18.2, d, label, fontsize=7, va="center")
        ax.set_xlabel("Posición en la ruta")
        ax.set_ylabel("T acumulado (min)" if etiq == "norel" else "")
        ax.set_title(f"{etiq}", fontsize=10, fontweight="bold")
        ax.set_xlim(0.5, 19); ax.set_xticks(range(1, 19))

    leg = [mpatches.Patch(color=c, label=f"Etapa {p}") for p, c in ETAPA_COLOR.items()]
    axes[0].legend(handles=leg, fontsize=8, loc="upper left")
    fig.suptitle(
        "D-02 · T acumulado vs posición en ruta\n"
        "(T debe crecer monotónicamente; coloreado por etapa)",
        fontsize=11, fontweight="bold",
    )
    fig.tight_layout()
    guardar(fig, out_dir, "D-02_scatter_T_vs_posicion.png")

    # -----------------------------------------------------------------------
    # D-03 · Mapa de transiciones de etapa (T en que ocurre cada cambio P→P+1)
    # -----------------------------------------------------------------------
    trans_norel = _get_transiciones(norel_cov)
    trans_ws    = _get_transiciones(ws_cov)

    fig, axes = plt.subplots(1, 2, figsize=(13, 7), sharey=False, sharex=True)
    for ax, (trans, vars_df, etiq) in zip(
            axes, [(trans_norel, norel_cov, "norel"), (trans_ws, ws_cov, "ws")]):
        rutas_ord = sorted(vars_df["ruta_id"].unique())
        y_map     = {r: i for i, r in enumerate(rutas_ord)}
        n_rutas   = len(rutas_ord)

        for centro, label in [(D1, "D₁"), (D2, "D₂"), (D3, "D₃")]:
            ax.axvspan(centro - 40, centro + 40, color="#EEEEEE", alpha=0.5, zorder=0)
            ax.axvline(centro, color="#AAAAAA", lw=0.8, ls="--")
            ax.text(centro, n_rutas + 0.3, label, ha="center", fontsize=7, color="#555555")

        for _, row in trans.iterrows():
            y     = y_map[row["ruta_id"]]
            llave = f"{int(row['from_stage'])}→{int(row['to_stage'])}"
            color = TRANS_COLOR.get(llave, "#333333")
            ax.scatter(row["T_trans"], y, c=color, s=25, zorder=3, alpha=0.8)

        ax.set_xlim(100, 1050)
        ax.set_ylim(-1, n_rutas + 1)
        ax.set_xlabel("T estimado de transición (min)")
        ax.set_ylabel("Ruta" if etiq == "norel" else "")
        ax.set_title(f"{etiq}  ({len(trans)} transiciones)", fontsize=10, fontweight="bold")
        ax.set_yticks([])

    leg_handles = [mpatches.Patch(color=c, label=f"Transición {k}")
                   for k, c in TRANS_COLOR.items()]
    leg_handles.append(mpatches.Patch(color="#EEEEEE", label="Ventana ±40 min"))
    axes[1].legend(handles=leg_handles, fontsize=8, loc="upper left")
    fig.suptitle(
        "D-03 · Mapa temporal de transiciones de etapa por ruta\n"
        "(zona gris = ventana ±40 min del centro objetivo)",
        fontsize=11, fontweight="bold",
    )
    fig.tight_layout()
    guardar(fig, out_dir, "D-03_mapa_transiciones_etapa.png")

    # -----------------------------------------------------------------------
    # D-04 · Heatmap de violaciones ε por viaje y ventana
    # -----------------------------------------------------------------------
    eps_norel = _calcular_eps_totales(norel_cov)
    eps_ws    = _calcular_eps_totales(ws_cov)

    mask_n = eps_norel.sum(axis=1) > 0.01
    mask_w = eps_ws.sum(axis=1)    > 0.01

    for df_eps, mask, etiq, nombre in [
            (eps_norel, mask_n, "norel", "D-04a"),
            (eps_ws,    mask_w, "ws",    "D-04b")]:
        data = df_eps[mask].copy()
        data["total"] = data.sum(axis=1)
        data = data.sort_values("total", ascending=False).drop(columns="total")
        n_viol = len(data)

        fig, ax = plt.subplots(figsize=(10, max(5, n_viol * 0.18 + 1)))
        sns.heatmap(data, ax=ax, cmap="YlOrRd", linewidths=0.3,
                    linecolor="#EEEEEE", cbar_kws={"label": "Violación total (min)"},
                    vmin=0)
        ax.set_xlabel("Ventana suave")
        ax.set_ylabel(f"viaje_id ({n_viol} con violación)")
        ax.set_title(
            f"D-04 · Heatmap de violaciones ε — {etiq}\n"
            f"(ordenado por violación total descendente)",
            fontsize=10, fontweight="bold",
        )
        ax.set_yticklabels(ax.get_yticklabels(), fontsize=5)
        fig.tight_layout()
        guardar(fig, out_dir, f"{nombre}_heatmap_eps_{etiq}.png")

    # -----------------------------------------------------------------------
    # D-05 · Violaciones ε por ventana (barplot comparativo norel vs ws)
    # -----------------------------------------------------------------------
    eps_sum_n = {f"w{w}": norel_cov[[f"eps_w{w}_h{h}" for h in range(1, 4)]].abs().sum().sum()
                 for w in range(9)}
    eps_sum_w = {f"w{w}": ws_cov[[f"eps_w{w}_h{h}" for h in range(1, 4)]].abs().sum().sum()
                 for w in range(9)}

    xs = np.arange(9)
    wd = 0.35
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.bar(xs - wd / 2, [eps_sum_n[f"w{w}"] for w in range(9)],
           wd, color="#2166AC", alpha=0.85, label="norel")
    ax.bar(xs + wd / 2, [eps_sum_w[f"w{w}"] for w in range(9)],
           wd, color="#D6604D", alpha=0.85, label="ws")

    for w in range(9):
        vn = eps_sum_n[f"w{w}"]; vww = eps_sum_w[f"w{w}"]
        if vn > 0:
            pct   = (vn - vww) / vn * 100
            y_top = max(vn, vww) + 10
            color = "#228B22" if pct > 0 else "#CC0000"
            ax.text(w, y_top, f"{pct:+.0f}%", ha="center", fontsize=7,
                    fontweight="bold", color=color)

    ax.set_xticks(xs); ax.set_xticklabels([f"w{w}" for w in range(9)])
    ax.set_xlabel("Ventana suave")
    ax.set_ylabel("Violación total acumulada (min)")
    ax.set_title(
        "D-05 · Violaciones ε por ventana suave — norel vs ws\n"
        "(% = reducción relativa, verde=mejora, rojo=empeora)",
        fontsize=11, fontweight="bold",
    )
    ax.legend(fontsize=9)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    guardar(fig, out_dir, "D-05_eps_por_ventana.png")

    # -----------------------------------------------------------------------
    # D-06 · Violaciones ε por zona de penalización (h1, h2, h3) — barra apilada
    # -----------------------------------------------------------------------
    ZONA_COLOR = {"h1": "#74C476", "h2": "#FD8D3C", "h3": "#CB181D"}
    ZONA_BETA  = {"h1": "β=10",    "h2": "β=20",    "h3": "β=40"}

    fig, axes = plt.subplots(1, 2, figsize=(13, 5), sharey=True)
    for ax, (df_cov, etiq) in zip(axes, [(norel_cov, "norel"), (ws_cov, "ws")]):
        bottom = np.zeros(9)
        for h in range(1, 4):
            vals = np.array([
                df_cov[[f"eps_w{w}_h{h}"]].abs().sum().item() for w in range(9)
            ])
            ax.bar(range(9), vals, bottom=bottom,
                   color=ZONA_COLOR[f"h{h}"], alpha=0.85,
                   label=f"h{h} ({ZONA_BETA[f'h{h}']})")
            bottom += vals
        ax.set_xticks(range(9)); ax.set_xticklabels([f"w{w}" for w in range(9)])
        ax.set_xlabel("Ventana suave")
        ax.set_ylabel("Violación total (min)" if etiq == "norel" else "")
        ax.set_title(f"{etiq}", fontsize=10, fontweight="bold")
        ax.legend(fontsize=8)
        ax.grid(axis="y", alpha=0.3)

    fig.suptitle(
        "D-06 · Desglose de violaciones ε por zona de penalización (h1/h2/h3)\n"
        "h3 (rojo, β=40) es la zona más costosa — violaciones severas (>35 min)",
        fontsize=11, fontweight="bold",
    )
    fig.tight_layout()
    guardar(fig, out_dir, "D-06_eps_por_zona_penalizacion.png")

    # -----------------------------------------------------------------------
    # D-07 · Desviación de T respecto al centro objetivo por etapa
    # -----------------------------------------------------------------------
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), sharey=False, sharex=False)
    bins_dev = np.linspace(-500, 500, 51)

    for ax, (df_cov, etiq) in zip(axes, [(norel_cov, "norel"), (ws_cov, "ws")]):
        for p in range(4):
            sub = df_cov[df_cov["P"] == p]["T"].values
            dev = sub - D_CENTRO[p]
            ax.hist(dev, bins=bins_dev, alpha=0.5, color=ETAPA_COLOR[p],
                    label=f"P={p}  D{p+1}={D_CENTRO[p]}")
        ax.axvline(0, color="black", lw=1.5, ls="--", label="Centro objetivo")
        ax.axvspan(-40, 40, color="#DDDDDD", alpha=0.3, label="±40 min")
        ax.set_xlabel("Desviación T − D_q (min)")
        ax.set_ylabel("Número de viajes" if etiq == "norel" else "")
        ax.set_title(f"{etiq}", fontsize=10, fontweight="bold")
        ax.legend(fontsize=7, ncol=2)
        ax.grid(axis="y", alpha=0.3)

    fig.suptitle(
        "D-07 · Desviación de T respecto al centro objetivo de cada etapa\n"
        "(negativo = break ocurrió ANTES del objetivo; positivo = DESPUÉS)",
        fontsize=11, fontweight="bold",
    )
    fig.tight_layout()
    guardar(fig, out_dir, "D-07_desviacion_T_objetivo.png")

    # -----------------------------------------------------------------------
    # D-08 · Rutas con jornada corta (r=1): timeline individual
    # -----------------------------------------------------------------------
    fig, axes = plt.subplots(2, 2, figsize=(13, 7))
    pairs = [(norel_cov, norel_rutas, "norel"), (ws_cov, ws_rutas, "ws")]

    for col, (df_vars, df_rutas, etiq) in enumerate(pairs):
        rutas_cortas = df_vars[df_vars["r"] == 1]["ruta_id"].unique()
        for row, ruta_id in enumerate(sorted(rutas_cortas)):
            ax = axes[row][col]
            viajes_ruta = df_rutas[df_rutas["ruta_id"] == ruta_id].copy()
            viajes_ruta = viajes_ruta.merge(
                trips[["viaje_id", "a_min", "b_min"]], on="viaje_id", how="left"
            )
            viajes_ruta = viajes_ruta.sort_values("a_min")
            vars_ruta = df_vars[df_vars["ruta_id"] == ruta_id].sort_values("posicion_en_ruta")

            for _, vrow in viajes_ruta.iterrows():
                etapa_row = vars_ruta[vars_ruta["viaje_id"] == vrow["viaje_id"]]
                etapa = int(etapa_row["P"].iloc[0]) if not etapa_row.empty else 0
                ax.broken_barh(
                    [(vrow["a_min"], vrow["b_min"] - vrow["a_min"])], (0.1, 0.8),
                    facecolors=ETAPA_COLOR[etapa], edgecolors="white", linewidth=0.5,
                )
            for d, lbl in [(D1, "D₁"), (D2, "D₂"), (D3, "D₃"), (D4, "D₄")]:
                ax.axvline(d, color="#333333", lw=0.8, ls="--", alpha=0.6)
                ax.text(d + 2, 0.9, lbl, fontsize=7, va="top", color="#333333")

            r_viaje = df_vars[(df_vars["ruta_id"] == ruta_id) & (df_vars["r"] == 1)]
            if not r_viaje.empty:
                T_short  = r_viaje["T"].iloc[0]
                vid_short = r_viaje["viaje_id"].iloc[0]
                ax.axvline(T_short, color="#9B59B6", lw=1.5, ls=":",
                           label=f"T={T_short:.0f} (viaje {vid_short})")
                ax.legend(fontsize=7)

            ticks = range(300, 1380, 120)
            ax.set_xticks(ticks)
            ax.set_xticklabels([f"{t//60:02d}h" for t in ticks], fontsize=7)
            ax.set_xlim(295, 1050); ax.set_yticks([])
            ax.set_title(f"{etiq} · Ruta {int(ruta_id)} (r=1)", fontsize=9, fontweight="bold")
            n_viajes = len(viajes_ruta)
            ax.set_xlabel(
                f"{n_viajes} viajes, primer viaje "
                f"{viajes_ruta['a_min'].min()//60:02d}:{viajes_ruta['a_min'].min()%60:02d}h"
            )

    leg_etapas = [mpatches.Patch(color=c, label=f"Etapa {p}") for p, c in ETAPA_COLOR.items()]
    fig.legend(handles=leg_etapas, loc="lower center", ncol=4, fontsize=8,
               bbox_to_anchor=(0.5, -0.02))
    fig.suptitle(
        "D-08 · Rutas con jornada corta (r=1)\n"
        "Línea morada = T acumulado al momento de la jornada corta",
        fontsize=11, fontweight="bold",
    )
    fig.tight_layout()
    guardar(fig, out_dir, "D-08_rutas_jornada_corta.png")

    # -----------------------------------------------------------------------
    # D-09 · Scatter T vs a_i (tiempo de inicio del viaje), coloreado por etapa
    # -----------------------------------------------------------------------
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), sharey=True, sharex=True)
    for ax, (df_cov, etiq) in zip(axes, [(norel_cov, "norel"), (ws_cov, "ws")]):
        df_plot = df_cov.copy()
        df_plot["a_min"] = df_plot["viaje_id"].map(trip_a)
        df_plot = df_plot.dropna(subset=["a_min"])
        for p in range(4):
            sub = df_plot[df_plot["P"] == p]
            ax.scatter(sub["a_min"], sub["T"], c=ETAPA_COLOR[p],
                       alpha=0.3, s=10, label=f"Etapa {p}")
        x_ref = np.linspace(300, 1350, 100)
        ax.plot(x_ref, x_ref, color="#AAAAAA", lw=1, ls="--", label="T = a_i (mín. teórico)")
        for d, lbl in [(D1, "D₁"), (D2, "D₂"), (D3, "D₃")]:
            ax.axhline(d, color="#CCCCCC", lw=0.7, ls=":", alpha=0.7)
            ax.text(1345, d, lbl, fontsize=7, va="center")
        ax.set_xlabel("Hora de inicio del viaje a_i (min)")
        ax.set_ylabel("T acumulado al viaje (min)" if etiq == "norel" else "")
        ax.set_title(f"{etiq}", fontsize=10, fontweight="bold")
        ticks_x = range(300, 1380, 60)
        ax.set_xticks(ticks_x)
        ax.set_xticklabels([f"{t//60:02d}h" for t in ticks_x], rotation=45, ha="right", fontsize=7)
        if etiq == "norel":
            ax.legend(fontsize=7, ncol=2, loc="upper left")

    fig.suptitle(
        "D-09 · T acumulado vs hora de inicio del viaje (a_i)\n"
        "(la diagonal gris indica T = a_i — el mínimo físico posible)",
        fontsize=11, fontweight="bold",
    )
    fig.tight_layout()
    guardar(fig, out_dir, "D-09_scatter_T_vs_ai.png")

    # -----------------------------------------------------------------------
    # D-10 · Distribución acumulada del gap de cobertura (CDF)
    # -----------------------------------------------------------------------
    trips_sorted = trips.sort_values("a_min").reset_index(drop=True)
    n_total = len(trips_sorted)

    xs_n,  ys_n  = _cdf_cobertura(norel_uncov, trips_sorted, n_total)
    xs_w,  ys_w  = _cdf_cobertura(ws_uncov,    trips_sorted, n_total)
    xs_id  = trips_sorted["a_min"].values
    ys_id  = np.arange(1, n_total + 1) / n_total * 100

    fig, ax = plt.subplots(figsize=(11, 6))
    ax.plot(xs_id, ys_id, color="#AAAAAA", lw=1.5, ls="--",
            label=f"Ideal (100% cobertura, {n_total} viajes)")
    ax.plot(xs_n, ys_n, color="#2166AC", lw=2,
            label=f"norel  ({n_total - len(norel_uncov)} cubiertos)")
    ax.plot(xs_w, ys_w, color="#D6604D", lw=2,
            label=f"ws  ({n_total - len(ws_uncov)} cubiertos)")

    ax.fill_between(xs_id, ys_id, np.interp(xs_id, xs_n, ys_n),
                    alpha=0.12, color="#2166AC", label="Gap norel")
    ax.fill_between(xs_id, ys_id, np.interp(xs_id, xs_w, ys_w),
                    alpha=0.12, color="#D6604D", label="Gap ws")

    for val, color, etiq in [
            (n_total - len(norel_uncov), "#2166AC", "norel"),
            (n_total - len(ws_uncov),    "#D6604D", "ws")]:
        ax.axhline(val / n_total * 100, color=color, lw=0.8, ls=":", alpha=0.6)
        ax.text(1340, val / n_total * 100 + 0.3, f"{val}/{n_total}", fontsize=7, color=color)

    ticks_x = range(300, 1380, 60)
    ax.set_xticks(ticks_x)
    ax.set_xticklabels([f"{t//60:02d}h" for t in ticks_x], rotation=45, ha="right", fontsize=8)
    ax.set_xlabel("Hora de inicio del viaje (a_i)")
    ax.set_ylabel("% de viajes cubiertos (acumulado)")
    ax.set_ylim(0, 105); ax.set_xlim(295, 1360)
    ax.set_title(
        "D-10 · Curva de cobertura acumulada — norel vs ws\n"
        "(distancia a la línea ideal = gap de cobertura por franja horaria)",
        fontsize=11, fontweight="bold",
    )
    ax.legend(fontsize=8, loc="lower right")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    guardar(fig, out_dir, "D-10_cdf_cobertura.png")

    print(f"\nListo. Figuras guardadas en: {out_dir}")


if __name__ == "__main__":
    BASE = Path(__file__).parent.parent
    parser = argparse.ArgumentParser(
        description="Bloque D — interpretación de variables de decisión (T, P, y, r, ε)"
    )
    parser.add_argument(
        "--norel-run", type=Path,
        default=BASE / "Modelo/experimentos/exp_c1_c2_v2_5h_norel_27000/run_20260510_083833",
    )
    parser.add_argument(
        "--ws-run", type=Path,
        default=BASE / "Modelo/experimentos/exp_c1_c2_v2_ws_norel27000/run_20260510_210127",
    )
    parser.add_argument(
        "--instancia", type=Path,
        default=BASE / "Entradas/instancias/instance_C1_C2.txt",
    )
    parser.add_argument(
        "--output-dir", type=Path,
        default=BASE / "Modelo/fig_variables",
    )
    args = parser.parse_args()
    main(args.norel_run, args.ws_run, args.instancia, args.output_dir)
