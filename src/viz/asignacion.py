"""
Bloque C — Visualizaciones de resultados de asignación (rutas y cobertura)
Genera C-01 a C-09 en el directorio de salida especificado.

Uso:
    python visualizar_asignacion_c.py --norel-run <dir> --ws-run <dir> --instancia <path> [--output-dir <dir>]
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches

from viz.utils import (
    ETAPA_COLOR, DEP_COLOR,
    parsear_instancia, cargar_rutas, cargar_variables, uncovered_set, guardar,
)

DEP_NOMBRE = {"s_0": "Recreo (27)", "s_1": "Labrador (21)", "s_2": "Morán-Valverde (9)"}
D1, D2, D3, D4 = 240, 480, 720, 960


def _enriquecer(df_rutas: pd.DataFrame, trips: pd.DataFrame) -> pd.DataFrame:
    df = df_rutas.merge(
        trips[["viaje_id", "a_min", "b_min", "depot", "linea"]],
        on="viaje_id", how="left"
    )
    df["dur"] = df["b_min"] - df["a_min"]
    return df


def _cargar_datos(norel_run: Path, ws_run: Path, instancia: Path):
    print("Cargando datos...")
    trips = parsear_instancia(instancia)
    trip_times = trips.set_index("viaje_id")

    norel_rutas = cargar_rutas(norel_run)
    ws_rutas    = cargar_rutas(ws_run)
    norel_vars  = cargar_variables(norel_run)
    ws_vars     = cargar_variables(ws_run)

    norel_uncov = uncovered_set(norel_vars)
    ws_uncov    = uncovered_set(ws_vars)
    cronicos    = norel_uncov & ws_uncov

    norel_r = _enriquecer(norel_rutas, trips)
    ws_r    = _enriquecer(ws_rutas, trips)

    print(f"  Rutas norel: {norel_r['ruta_id'].nunique()} | viajes cubiertos: {len(norel_r)}")
    print(f"  Rutas ws:    {ws_r['ruta_id'].nunique()} | viajes cubiertos: {len(ws_r)}")
    return trips, trip_times, norel_r, ws_r, norel_uncov, ws_uncov, cronicos


DEP_ORDER = ["s_0", "s_1", "s_2"]


def _ordenar_rutas(df_r: pd.DataFrame) -> list:
    orden = []
    for dep in DEP_ORDER:
        rutas_dep = df_r[df_r["deposito"] == dep].groupby("ruta_id")["a_min"].min().sort_values()
        orden.extend(rutas_dep.index.tolist())
    return orden


def _dibujar_gantt(ax, df_r: pd.DataFrame, orden_rutas: list,
                   uncov: set, titulo: str, trip_times: pd.DataFrame):
    """Dibuja un Gantt en ax. Devuelve dict ruta_id → posicion_y."""
    y_pos = {rid: i for i, rid in enumerate(orden_rutas)}
    n_rutas = len(orden_rutas)

    n_s0 = sum(1 for r in orden_rutas if df_r[df_r["ruta_id"] == r]["deposito"].iloc[0] == "s_0")
    n_s1 = sum(1 for r in orden_rutas if df_r[df_r["ruta_id"] == r]["deposito"].iloc[0] == "s_1")
    ax.axhline(n_s0 - 0.5, color="#888888", lw=0.8, ls="--", alpha=0.5)
    ax.axhline(n_s0 + n_s1 - 0.5, color="#888888", lw=0.8, ls="--", alpha=0.5)

    for _, row in df_r.iterrows():
        y = y_pos[row["ruta_id"]]
        etapa = int(row["etapa"]) if pd.notna(row["etapa"]) else 0
        ax.broken_barh([(row["a_min"], row["dur"])], (y - 0.4, 0.8),
                       facecolors=ETAPA_COLOR[etapa], edgecolors="white", linewidth=0.3)

    for d, label in [(D1, "D₁"), (D2, "D₂"), (D3, "D₃"), (D4, "D₄")]:
        ax.axvline(d, color="#333333", lw=0.6, ls=":", alpha=0.5)
        ax.text(d + 3, n_rutas - 0.5, label, fontsize=6, color="#333333", va="top")

    for vid in uncov:
        if vid in trip_times.index:
            ax.plot(trip_times.loc[vid, "a_min"], -0.8, "v", color="#C44E52", ms=4, clip_on=False)

    ax.set_xlim(295, 1340)
    ax.set_ylim(-1.5, n_rutas)
    ax.set_xlabel("Tiempo del día (min desde 00:00)")
    ax.set_ylabel("Ruta (ordenada por depósito y hora)")
    ax.set_title(titulo, fontsize=10, fontweight="bold")
    ticks = range(300, 1380, 60)
    ax.set_xticks(ticks)
    ax.set_xticklabels([f"{t//60:02d}:{t%60:02d}" for t in ticks], rotation=45, ha="right", fontsize=7)
    cum = 0
    for dep in DEP_ORDER:
        n_d = sum(1 for r in orden_rutas if df_r[df_r["ruta_id"] == r]["deposito"].iloc[0] == dep)
        ax.text(297, cum + n_d / 2 - 0.5, DEP_NOMBRE[dep], fontsize=7, va="center",
                ha="right", color=DEP_COLOR[dep], fontweight="bold")
        cum += n_d
    return y_pos


def main(norel_run: Path, ws_run: Path, instancia: Path, out_dir: Path) -> None:
    trips, trip_times, norel_r, ws_r, norel_uncov, ws_uncov, cronicos = \
        _cargar_datos(norel_run, ws_run, instancia)
    print("\nGenerando gráficos...")

    def _guardar(fig, nombre):
        guardar(fig, out_dir, nombre)

    # C-01 · Gantt de todas las rutas (ws)
    orden_ws = _ordenar_rutas(ws_r)
    fig, ax = plt.subplots(figsize=(16, 12))
    _dibujar_gantt(ax, ws_r, orden_ws, ws_uncov, "C-01 · Gantt de todas las rutas — ws_norel27000", trip_times)
    leg_handles = [mpatches.Patch(color=c, label=f"Etapa {e}") for e, c in ETAPA_COLOR.items()]
    leg_handles.append(plt.Line2D([0], [0], marker="v", color="#C44E52", ls="none", ms=6, label="Viaje sin cubrir"))
    ax.legend(handles=leg_handles, loc="upper right", fontsize=8, ncol=3)
    fig.tight_layout()
    _guardar(fig, "C-01_gantt_ws.png")

    # C-02 · Gantt comparativo norel vs ws
    orden_norel = _ordenar_rutas(norel_r)
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(16, 18), sharex=True)
    _dibujar_gantt(ax1, norel_r, orden_norel, norel_uncov, "norel_27000  (obj=313 571, 23 sin cubrir)", trip_times)
    y_ws = _dibujar_gantt(ax2, ws_r, orden_ws, ws_uncov, "ws_norel27000  (obj=258 704, 21 sin cubrir)", trip_times)
    norel_asign = norel_r.set_index("viaje_id")["ruta_id"]
    ws_asign    = ws_r.set_index("viaje_id")["ruta_id"]
    common      = norel_asign.index.intersection(ws_asign.index)
    changed     = common[norel_asign[common] != ws_asign[common]]
    for vid in changed[:200]:
        if vid in trip_times.index:
            row_ws = ws_r[ws_r["viaje_id"] == vid]
            if not row_ws.empty:
                a = trip_times.loc[vid, "a_min"]
                dur = trip_times.loc[vid, "b_min"] - a
                y = y_ws.get(row_ws["ruta_id"].iloc[0], None)
                if y is not None:
                    ax2.broken_barh([(a, dur)], (y - 0.42, 0.84),
                                    facecolors="none", edgecolors="#FF6600", linewidth=0.7, alpha=0.6)
    leg_handles = [mpatches.Patch(color=c, label=f"Etapa {e}") for e, c in ETAPA_COLOR.items()]
    leg_handles += [mpatches.Patch(facecolor="none", edgecolor="#FF6600", label="Cambió de ruta"),
                    plt.Line2D([0], [0], marker="v", color="#C44E52", ls="none", ms=6, label="Sin cubrir")]
    ax2.legend(handles=leg_handles, loc="upper right", fontsize=8, ncol=3)
    fig.suptitle(f"C-02 · Gantt comparativo: norel vs ws\n({len(changed)} viajes cambiaron de ruta entre experimentos)",
                 fontsize=12, fontweight="bold")
    fig.tight_layout()
    _guardar(fig, "C-02_gantt_comparativo.png")

    # C-03 · Cobertura temporal de viajes
    trips_sorted = trips.sort_values("a_min").reset_index(drop=True)
    trips_sorted["y"] = range(len(trips_sorted))
    fig, axes = plt.subplots(1, 2, figsize=(14, 10), sharey=True)
    for ax, (uncov, etiq) in zip(axes, [(norel_uncov, "norel"), (ws_uncov, "ws")]):
        for _, row in trips_sorted.iterrows():
            vid = row["viaje_id"]
            color = "#C44E52" if vid in uncov else "#4C72B0"
            alpha = 1.0 if vid in uncov else 0.35
            lw    = 1.6 if vid in uncov else 0.6
            ax.plot([row["a_min"], row["b_min"]], [row["y"], row["y"]],
                    color=color, lw=lw, alpha=alpha, solid_capstyle="butt")
        ax.set_xlabel("Tiempo (min)")
        ax.set_title(f"{etiq}: {len(uncov)} sin cubrir", fontsize=10, fontweight="bold")
        ax.set_xlim(295, 1340)
        ticks = range(300, 1380, 60)
        ax.set_xticks(ticks)
        ax.set_xticklabels([f"{t//60:02d}h" for t in ticks], rotation=45, ha="right", fontsize=7)
        for d in [D1, D2, D3, D4]:
            ax.axvline(d, color="#333333", lw=0.5, ls=":", alpha=0.4)
    axes[0].set_ylabel("Viaje (ordenado por hora de inicio)")
    axes[1].legend(handles=[mpatches.Patch(color="#C44E52", label="Sin cubrir"),
                             mpatches.Patch(color="#4C72B0", alpha=0.5, label="Cubierto")],
                   loc="lower right", fontsize=8)
    fig.suptitle("C-03 · Cobertura temporal de viajes — cubiertos vs no cubiertos", fontsize=12, fontweight="bold")
    fig.tight_layout()
    _guardar(fig, "C-03_cobertura_temporal.png")

    # C-04 · Cobertura por franja horaria
    trips["hora"] = (trips["a_min"] // 60).clip(5, 22)
    horas = sorted(trips["hora"].unique())

    def contar_por_hora(uncov_set):
        uncov_h = trips[trips["viaje_id"].isin(uncov_set)].groupby("hora")["viaje_id"].count()
        cov_h   = trips[~trips["viaje_id"].isin(uncov_set)].groupby("hora")["viaje_id"].count()
        return uncov_h.reindex(horas, fill_value=0), cov_h.reindex(horas, fill_value=0)

    norel_unc_h, norel_cov_h = contar_por_hora(norel_uncov)
    ws_unc_h, ws_cov_h       = contar_por_hora(ws_uncov)
    xs = np.arange(len(horas))
    w  = 0.35
    fig, ax = plt.subplots(figsize=(13, 5))
    ax.bar(xs - w/2, norel_cov_h.values, w, color="#4C72B0", alpha=0.8, label="norel — cubierto")
    ax.bar(xs - w/2, norel_unc_h.values, w, bottom=norel_cov_h.values, color="#C44E52", alpha=0.9, label="norel — sin cubrir")
    ax.bar(xs + w/2, ws_cov_h.values,    w, color="#2166AC", alpha=0.8, label="ws — cubierto")
    ax.bar(xs + w/2, ws_unc_h.values,    w, bottom=ws_cov_h.values,    color="#D6604D", alpha=0.9, label="ws — sin cubrir")
    ax.set_xticks(xs); ax.set_xticklabels([f"{h:02d}h" for h in horas], rotation=45, ha="right")
    ax.set_xlabel("Franja horaria de inicio del viaje"); ax.set_ylabel("Número de viajes")
    ax.set_title("C-04 · Cobertura de viajes por franja horaria\n(rojo = sin cubrir, azul = cubiertos)", fontsize=11, fontweight="bold")
    ax.legend(fontsize=8, ncol=2); ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    _guardar(fig, "C-04_cobertura_por_franja.png")

    # C-05 · Longitudes de ruta
    norel_lens = norel_r.groupby("ruta_id").size()
    ws_lens    = ws_r.groupby("ruta_id").size()
    fig, ax = plt.subplots(figsize=(9, 5))
    bins = np.arange(0.5, 20.5, 1)
    ax.hist(norel_lens.values, bins=bins, alpha=0.7, color="#2166AC", label=f"norel  (μ={norel_lens.mean():.1f})")
    ax.hist(ws_lens.values,    bins=bins, alpha=0.7, color="#D6604D", label=f"ws  (μ={ws_lens.mean():.1f})")
    ax.axvline(norel_lens.mean(), color="#2166AC", ls="--", lw=1.5)
    ax.axvline(ws_lens.mean(),    color="#D6604D", ls="--", lw=1.5)
    ax.set_xlabel("Número de viajes por ruta"); ax.set_ylabel("Número de rutas")
    ax.set_title("C-05 · Distribución de longitudes de ruta (viajes/ruta)", fontsize=11, fontweight="bold")
    ax.legend(fontsize=9); ax.set_xticks(range(1, 20)); ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    _guardar(fig, "C-05_longitud_rutas.png")

    # C-06 · Duración efectiva de rutas por depósito
    def duracion_efectiva(df_r):
        g = df_r.groupby(["ruta_id", "deposito"]).agg(inicio=("a_min", "min"), fin=("b_min", "max")).reset_index()
        g["dur_h"] = (g["fin"] - g["inicio"]) / 60
        return g

    norel_dur = duracion_efectiva(norel_r)
    ws_dur    = duracion_efectiva(ws_r)
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), sharey=True)
    for ax, (df_d, etiq) in zip(axes, [(norel_dur, "norel"), (ws_dur, "ws")]):
        data_dep = [df_d[df_d["deposito"] == dep]["dur_h"].values for dep in DEP_ORDER]
        bp = ax.boxplot(data_dep, patch_artist=True, widths=0.5, medianprops=dict(color="black", lw=2))
        for patch, dep in zip(bp["boxes"], DEP_ORDER):
            patch.set_facecolor(DEP_COLOR[dep]); patch.set_alpha(0.6)
        ax.set_xticklabels([DEP_NOMBRE[d] for d in DEP_ORDER], fontsize=8, rotation=10)
        ax.set_ylabel("Duración efectiva (h)" if etiq == "norel" else "")
        ax.set_title(f"{etiq}", fontsize=10, fontweight="bold"); ax.grid(axis="y", alpha=0.3)
        for i, vals in enumerate(data_dep):
            ax.annotate(f"n={len(vals)}", (i+1, max(vals)+0.1), ha="center", fontsize=7)
    fig.suptitle("C-06 · Duración efectiva de rutas por depósito", fontsize=12, fontweight="bold")
    fig.tight_layout()
    _guardar(fig, "C-06_duracion_rutas_por_deposito.png")

    # C-07 · Asignación por depósito
    cap = {"s_0": 27, "s_1": 21, "s_2": 9}
    norel_vdep = norel_r.groupby("deposito")["viaje_id"].count().reindex(DEP_ORDER, fill_value=0)
    ws_vdep    = ws_r.groupby("deposito")["viaje_id"].count().reindex(DEP_ORDER, fill_value=0)
    n_vehs     = pd.Series(cap)
    fig, ax = plt.subplots(figsize=(9, 5))
    xs = np.arange(3); w = 0.22
    ax.bar(xs - w,   [cap[d] for d in DEP_ORDER], w*0.9, color="#AAAAAA", label="Capacidad (vehículos)")
    ax.bar(xs,       n_vehs[DEP_ORDER].values,    w*0.9, color="#2166AC", alpha=0.8, label="Vehículos usados")
    ax.bar(xs + w,   norel_vdep.values,           w*0.9, color="#4DAC26", alpha=0.8, label="Viajes cubiertos — norel")
    ax.bar(xs + w*2, ws_vdep.values,              w*0.9, color="#D6604D", alpha=0.8, label="Viajes cubiertos — ws")
    ax.set_xticks(xs + w/2); ax.set_xticklabels([DEP_NOMBRE[d] for d in DEP_ORDER], fontsize=9)
    ax.set_ylabel("Cantidad")
    ax.set_title("C-07 · Asignación por depósito: capacidad vs vehículos vs viajes cubiertos", fontsize=11, fontweight="bold")
    ax.legend(fontsize=8); ax.grid(axis="y", alpha=0.3)
    for i, dep in enumerate(DEP_ORDER):
        ax.text(i - w,   cap[dep]+1,       str(cap[dep]),       ha="center", fontsize=7)
        ax.text(i + w,   norel_vdep[dep]+1, str(norel_vdep[dep]), ha="center", fontsize=7, color="#4DAC26")
        ax.text(i + w*2, ws_vdep[dep]+1,    str(ws_vdep[dep]),    ha="center", fontsize=7, color="#D6604D")
    fig.tight_layout()
    _guardar(fig, "C-07_asignacion_por_deposito.png")

    # C-08 · Perfil de etapas
    MAX_POS = 18

    def perfil_etapas(df_r):
        df = df_r.copy()
        df["pos"] = df.groupby("ruta_id").cumcount() + 1
        piv = (df.groupby(["pos", "etapa"]).size().unstack(fill_value=0)
                 .reindex(index=range(1, MAX_POS+1), fill_value=0)
                 .reindex(columns=[0, 1, 2, 3], fill_value=0))
        totals = piv.sum(axis=1).replace(0, np.nan)
        return piv.div(totals, axis=0)

    perf_norel = perfil_etapas(norel_r)
    perf_ws    = perfil_etapas(ws_r)
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), sharey=True)
    for ax, (perf, etiq) in zip(axes, [(perf_norel, "norel"), (perf_ws, "ws")]):
        bottom = np.zeros(MAX_POS)
        for etapa in [0, 1, 2, 3]:
            vals = perf[etapa].fillna(0).values
            ax.bar(range(1, MAX_POS+1), vals, bottom=bottom, color=ETAPA_COLOR[etapa], alpha=0.85, label=f"Etapa {etapa}")
            bottom += vals
        ax.set_xlabel("Posición en la ruta")
        ax.set_ylabel("Proporción de rutas" if etiq == "norel" else "")
        ax.set_title(f"{etiq}", fontsize=10, fontweight="bold")
        ax.set_xticks(range(1, MAX_POS+1)); ax.set_ylim(0, 1); ax.grid(axis="y", alpha=0.3)
        if etiq == "ws":
            ax.legend(fontsize=8, loc="upper right")
    fig.suptitle("C-08 · Perfil de etapas a lo largo de las rutas\n"
                 "(cada posición muestra la distribución de etapas entre todas las rutas activas en esa posición)",
                 fontsize=11, fontweight="bold")
    fig.tight_layout()
    _guardar(fig, "C-08_perfil_etapas.png")

    # C-09 · Flujo de viajes entre depósitos
    norel_dep_map = norel_r.set_index("viaje_id")["deposito"]
    ws_dep_map    = ws_r.set_index("viaje_id")["deposito"]
    common_viajes = norel_dep_map.index.intersection(ws_dep_map.index)
    flujos = pd.DataFrame({"dep_norel": norel_dep_map[common_viajes], "dep_ws": ws_dep_map[common_viajes]})
    flujos["cambio_dep"] = flujos["dep_norel"] != flujos["dep_ws"]
    DEPS = DEP_ORDER
    matriz_flujo = pd.DataFrame(0, index=DEPS, columns=DEPS)
    for _, row in flujos.iterrows():
        matriz_flujo.loc[row["dep_norel"], row["dep_ws"]] += 1
    fig, axes = plt.subplots(1, 3, figsize=(14, 6))
    for ax, dep_orig in zip(axes, DEPS):
        fila = matriz_flujo.loc[dep_orig]
        bars = ax.bar(range(3), fila.values, color=[DEP_COLOR[d] for d in DEPS], alpha=0.8, edgecolor="white")
        ax.set_xticks(range(3))
        ax.set_xticklabels([DEP_NOMBRE[d].split("(")[0].strip() for d in DEPS], rotation=20, ha="right", fontsize=8)
        ax.set_ylabel("Número de viajes" if dep_orig == "s_0" else "")
        ax.set_title(f"Origen: {DEP_NOMBRE[dep_orig]}", fontsize=9, fontweight="bold", color=DEP_COLOR[dep_orig])
        ax.grid(axis="y", alpha=0.3)
        total = fila.sum()
        for i, (v, bar) in enumerate(zip(fila.values, bars)):
            if v > 0:
                ax.text(bar.get_x() + bar.get_width()/2, v + 1,
                        f"{v}\n({v/total*100:.0f}%)", ha="center", fontsize=8, fontweight="bold")
        ax.bar(DEPS.index(dep_orig), fila[dep_orig], color=DEP_COLOR[dep_orig], edgecolor="black", linewidth=2, alpha=1.0)
    n_cambio = flujos["cambio_dep"].sum(); n_total = len(flujos)
    fig.suptitle(f"C-09 · Reasignación de viajes entre depósitos (norel → ws)\n"
                 f"{n_cambio} de {n_total} viajes cubiertos en ambos cambiaron de depósito ({n_cambio/n_total*100:.1f}%)\n"
                 "Barra con borde negro = mismo depósito (sin cambio)", fontsize=11, fontweight="bold")
    fig.tight_layout()
    _guardar(fig, "C-09_flujo_depositos.png")

    print(f"\nListo. Figuras guardadas en: {out_dir}")


if __name__ == "__main__":
    BASE = Path(__file__).parent.parent
    parser = argparse.ArgumentParser(description="Bloque C — Visualizaciones de asignación MD-VSP")
    parser.add_argument("--norel-run", type=Path,
                        default=BASE / "Modelo/experimentos/exp_c1_c2_v2_5h_norel_27000/run_20260510_083833",
                        help="Directorio del run norel")
    parser.add_argument("--ws-run", type=Path,
                        default=BASE / "Modelo/experimentos/exp_c1_c2_v2_ws_norel27000/run_20260510_210127",
                        help="Directorio del run warm start")
    parser.add_argument("--instancia", type=Path,
                        default=BASE / "Entradas/instancias/instance_C1_C2.txt",
                        help="Ruta al archivo .txt de la instancia")
    parser.add_argument("--output-dir", type=Path,
                        default=BASE / "Modelo/fig_asignacion",
                        help="Directorio de salida para las figuras")
    args = parser.parse_args()
    main(args.norel_run, args.ws_run, args.instancia, args.output_dir)
