"""
Bloque B — Visualizaciones del dígrafo de compatibilidad temporal
Genera B-01 a B-08 en Modelo/fig_grafo/
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd
import seaborn as sns

from viz.utils import (
    TIPO_COLOR,
    TIPO_LABEL,
    cargar_variables,
    guardar,
    parsear_instancia,
    uncovered_set,
)

# ---------------------------------------------------------------------------
# Carga de datos
# ---------------------------------------------------------------------------

def cargar_arcos(run_dir: Path) -> pd.DataFrame:
    """Carga CSV de arcos, filtra tipos A1-A3, convierte i/j a int."""
    csvs = list(run_dir.glob("grafo_run_*_arcos.csv"))
    if not csvs:
        raise FileNotFoundError(f"No se encontró CSV de arcos en {run_dir}")
    df = pd.read_csv(csvs[0], low_memory=False)
    df = df[df["l"].isin([1, 2, 3])].copy()
    df["i"] = pd.to_numeric(df["i"], errors="coerce")
    df["j"] = pd.to_numeric(df["j"], errors="coerce")
    df = df.dropna(subset=["i", "j"])
    df["i"] = df["i"].astype(int)
    df["j"] = df["j"].astype(int)
    return df


def _cargar_datos(norel_run: Path, ws_run: Path, instancia: Path):
    trips = parsear_instancia(instancia)
    arcos = cargar_arcos(norel_run)

    norel_vars = cargar_variables(norel_run)
    ws_vars    = cargar_variables(ws_run)

    norel_uncov = uncovered_set(norel_vars)
    ws_uncov    = uncovered_set(ws_vars)
    cronicos    = norel_uncov & ws_uncov

    trip_hora = trips.set_index("viaje_id")["a_min"].apply(lambda m: m / 60)

    print(f"  Arcos A1/A2/A3: {len(arcos):,}")
    print(f"  Viajes: {len(trips)}")
    print(f"  Crónicos sin cubrir: {sorted(cronicos)}")

    return trips, arcos, norel_uncov, ws_uncov, cronicos, trip_hora


# ---------------------------------------------------------------------------
# Visualizaciones
# ---------------------------------------------------------------------------

def main(norel_run: Path, ws_run: Path, instancia: Path, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    print("Cargando datos...")
    trips, arcos, norel_uncov, ws_uncov, cronicos, trip_hora = _cargar_datos(
        norel_run, ws_run, instancia
    )

    horas   = list(range(5, 23))
    trip_a  = trips.set_index("viaje_id")["a_min"]
    all_trips = set(trips["viaje_id"])

    print("\nGenerando gráficos...")

    # -----------------------------------------------------------------------
    # B-01 · Histograma de τ por tipo de arco
    # -----------------------------------------------------------------------
    fig, axes = plt.subplots(1, 3, figsize=(13, 4), sharey=False)
    bins = np.linspace(0, 150, 31)

    for ax, l in zip(axes, [1, 2, 3]):
        sub = arcos[arcos["l"] == l]["tau"]
        ax.hist(sub, bins=bins, color=TIPO_COLOR[l], alpha=0.85, edgecolor="white", linewidth=0.4)
        tau_ref = {1: None, 2: 30, 3: 20}[l]
        if tau_ref:
            ax.axvline(tau_ref, color="black", ls="--", lw=1.4,
                       label=f"τ objetivo = {tau_ref} min")
            ax.legend(fontsize=8)
        ax.set_title(TIPO_LABEL[l], fontsize=10, fontweight="bold")
        ax.set_xlabel("Tiempo muerto τ (min)")
        ax.set_ylabel("Número de arcos" if l == 1 else "")
        ax.yaxis.set_major_formatter(
            plt.FuncFormatter(lambda x, _: f"{int(x/1000)}k" if x >= 1000 else str(int(x)))
        )

    fig.suptitle("B-01 · Distribución de tiempos muertos τ por tipo de arco",
                 fontsize=12, fontweight="bold")
    fig.tight_layout()
    guardar(fig, out_dir, "B-01_histograma_tau.png")

    # -----------------------------------------------------------------------
    # B-02 · Función de costo vs τ por tipo de arco (scatter + tendencia)
    # -----------------------------------------------------------------------
    rng = np.random.default_rng(42)
    MUESTRA = 8000

    fig, axes = plt.subplots(1, 3, figsize=(13, 4), sharey=False, sharex=True)

    for ax, l in zip(axes, [1, 2, 3]):
        sub = arcos[arcos["l"] == l][["tau", "costo"]].dropna()
        idx = rng.choice(len(sub), size=min(MUESTRA, len(sub)), replace=False)
        mue = sub.iloc[idx]
        ax.scatter(mue["tau"], mue["costo"], color=TIPO_COLOR[l], alpha=0.15,
                   s=5, linewidths=0, label="muestra")
        mue_sorted = mue.sort_values("tau")
        tendencia  = mue_sorted.groupby(
            pd.cut(mue_sorted["tau"], bins=np.arange(0, 155, 5))
        )["costo"].median()
        bin_centers = [iv.mid for iv in tendencia.index]
        ax.plot(bin_centers, tendencia.values, color="black", lw=1.8, label="mediana por bin")
        ax.set_title(TIPO_LABEL[l], fontsize=10, fontweight="bold")
        ax.set_xlabel("Tiempo muerto τ (min)")
        ax.set_ylabel("Costo del arco" if l == 1 else "")
        ax.legend(fontsize=7)

    fig.suptitle("B-02 · Costo de arco vs τ por tipo", fontsize=12, fontweight="bold")
    fig.tight_layout()
    guardar(fig, out_dir, "B-02_costo_vs_tau.png")

    # -----------------------------------------------------------------------
    # B-03 · Heatmap de densidad del grafo: franja origen vs destino
    # -----------------------------------------------------------------------
    arcos_h = arcos.copy()
    arcos_h["h_i"] = arcos_h["i"].map(trip_a)
    arcos_h["h_j"] = arcos_h["j"].map(trip_a)
    arcos_h = arcos_h.dropna(subset=["h_i", "h_j"])
    arcos_h["h_i"] = (arcos_h["h_i"] // 60).astype(int).clip(5, 22)
    arcos_h["h_j"] = (arcos_h["h_j"] // 60).astype(int).clip(5, 22)

    pivot = arcos_h.groupby(["h_i", "h_j"]).size().unstack(fill_value=0)
    pivot = pivot.reindex(index=horas, columns=horas, fill_value=0)

    fig, ax = plt.subplots(figsize=(9, 7))
    log_data = np.log10(pivot.values + 1)
    im = ax.imshow(log_data, aspect="auto", origin="upper",
                   cmap="Blues", vmin=0, vmax=log_data.max())
    cbar = fig.colorbar(im, ax=ax, shrink=0.8)
    cbar.set_label("log₁₀(n° arcos + 1)", fontsize=9)
    ax.set_xticks(range(len(horas)))
    ax.set_xticklabels([f"{h:02d}h" for h in horas], rotation=45, ha="right")
    ax.set_yticks(range(len(horas)))
    ax.set_yticklabels([f"{h:02d}h" for h in horas])
    ax.set_xlabel("Hora de inicio del viaje destino j")
    ax.set_ylabel("Hora de inicio del viaje origen i")
    ax.set_title(
        "B-03 · Densidad del grafo: franja horaria origen → destino\n(A₁ + A₂ + A₃, escala log)",
        fontsize=11, fontweight="bold",
    )
    fig.tight_layout()
    guardar(fig, out_dir, "B-03_heatmap_densidad_grafo.png")

    # -----------------------------------------------------------------------
    # B-04 · Distribución de grado de entrada y salida por viaje
    # -----------------------------------------------------------------------
    grado_out = arcos.groupby("i").size().reindex(all_trips, fill_value=0)
    grado_in  = arcos.groupby("j").size().reindex(all_trips, fill_value=0)

    def clasificar(vid):
        if vid in cronicos:    return "crónico (ambos)"
        if vid in norel_uncov: return "solo en norel"
        if vid in ws_uncov:    return "solo en ws"
        return "cubierto siempre"

    colores_clase = {
        "cubierto siempre":  "#4C72B0",
        "solo en norel":     "#DD8452",
        "solo en ws":        "#55A868",
        "crónico (ambos)":   "#C44E52",
    }

    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    bins_grado = np.arange(0, grado_in.max() + 50, 50)

    for ax, (grado, titulo) in zip(axes, [(grado_in, "Grado de entrada"),
                                           (grado_out, "Grado de salida")]):
        ax.hist(grado.values, bins=bins_grado, color="#BBBBBB", alpha=0.7,
                label="todos los viajes")
        cron_vals = grado[list(cronicos)].values
        for v in cron_vals:
            ax.axvline(v, color=colores_clase["crónico (ambos)"], alpha=0.7, lw=1.2)
        ax.axvline(cron_vals[0], color=colores_clase["crónico (ambos)"], lw=1.2,
                   label="viaje crónico")
        ax.set_xlabel(f"{titulo} (# arcos A₁+A₂+A₃)")
        ax.set_ylabel("Número de viajes")
        ax.set_title(f"B-04 · {titulo}", fontsize=10, fontweight="bold")
        ax.legend(fontsize=8)
        for vid in sorted(cronicos):
            g = grado[vid]
            ax.annotate(str(vid), xy=(g, 0.5), fontsize=6, color="#C44E52", ha="center")

    fig.suptitle(
        "B-04 · Grado de entrada y salida por viaje\n"
        "(líneas rojas = viajes crónicos sin cubrir)",
        fontsize=11, fontweight="bold",
    )
    fig.tight_layout()
    guardar(fig, out_dir, "B-04_grado_entrada_salida.png")

    # -----------------------------------------------------------------------
    # B-05 · Grado de entrada: crónicos vs resto (boxplot comparativo)
    # -----------------------------------------------------------------------
    grupos = {
        "Cubiertos\n(ambos)":     [],
        "Descubiertos\n(solo uno)": [],
        "Crónicos\n(ambos desc.)":  [],
    }
    solo_uno = (norel_uncov | ws_uncov) - cronicos

    for vid in all_trips:
        g = grado_in[vid]
        if vid in cronicos:
            grupos["Crónicos\n(ambos desc.)"].append((vid, g))
        elif vid in solo_uno:
            grupos["Descubiertos\n(solo uno)"].append((vid, g))
        else:
            grupos["Cubiertos\n(ambos)"].append((vid, g))

    fig, ax = plt.subplots(figsize=(9, 5))
    data_bp   = [[g for _, g in v] for v in grupos.values()]
    labels_bp = list(grupos.keys())
    bp = ax.boxplot(data_bp, patch_artist=True, widths=0.5,
                    medianprops=dict(color="black", lw=2))
    colores_bp = ["#4C72B0", "#DD8452", "#C44E52"]
    for patch, color in zip(bp["boxes"], colores_bp):
        patch.set_facecolor(color); patch.set_alpha(0.6)

    cron_g   = [g for _, g in grupos["Crónicos\n(ambos desc.)"]]
    cron_ids = [vid for vid, _ in grupos["Crónicos\n(ambos desc.)"]]
    ax.scatter([3] * len(cron_g), cron_g, color="#C44E52", zorder=5, s=40)
    for vid, g in zip(cron_ids, cron_g):
        ax.annotate(str(vid), (3.12, g), fontsize=7, va="center", color="#C44E52")

    ax.set_xticklabels(labels_bp, fontsize=9)
    ax.set_ylabel("Grado de entrada (# arcos A₁+A₂+A₃)")
    ax.set_title(
        "B-05 · Grado de entrada por categoría de cobertura\n"
        "(puntos = viajes crónicos individuales)",
        fontsize=11, fontweight="bold",
    )
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    guardar(fig, out_dir, "B-05_grado_cronicos_vs_resto.png")

    # -----------------------------------------------------------------------
    # B-06 · Densidad de compatibilidad por franja horaria
    # -----------------------------------------------------------------------
    compat_frac = {}
    for h in horas:
        trips_h = trips[trips["a_min"].apply(lambda m: int(m // 60)) == h]["viaje_id"].values
        if len(trips_h) == 0:
            compat_frac[h] = (0, 0, 0, 0)
            continue
        mask = arcos_h["h_i"] == h
        sub  = arcos_h[mask]
        n_a1 = sub[sub["l"] == 1]["j"].nunique()
        n_a2 = sub[sub["l"] == 2]["j"].nunique()
        n_a3 = sub[sub["l"] == 3]["j"].nunique()
        n_total = sub["j"].nunique()
        compat_frac[h] = (n_a1, n_a2, n_a3, n_total)

    n_trips_por_hora = trips.groupby(
        trips["a_min"].apply(lambda m: int(m // 60))
    )["viaje_id"].count().reindex(horas, fill_value=0)

    fig, axes = plt.subplots(2, 1, figsize=(12, 7), sharex=True)

    axes[0].bar(horas, n_trips_por_hora.values, color="#AAAAAA", label="total viajes")
    for vid in norel_uncov:
        h = int(trip_a[vid] // 60)
        axes[0].axvline(h, color="#C44E52", alpha=0.4, lw=0.8)
    axes[0].set_ylabel("Número de viajes")
    axes[0].set_title(
        "Viajes por franja horaria (barras rojas = franjas con viajes sin cubrir)", fontsize=9
    )
    axes[0].legend(fontsize=8)

    n_dest = {l: [] for l in [1, 2, 3]}
    for h in horas:
        n_a1, n_a2, n_a3, _ = compat_frac[h]
        n_dest[1].append(n_a1); n_dest[2].append(n_a2); n_dest[3].append(n_a3)

    xs = np.array(horas)
    for offset, l in zip([-0.25, 0, 0.25], [1, 2, 3]):
        axes[1].bar(xs + offset, n_dest[l], width=0.25, color=TIPO_COLOR[l],
                    alpha=0.8, label=TIPO_LABEL[l])
    axes[1].set_xlabel("Hora de inicio del viaje origen")
    axes[1].set_ylabel("Destinos únicos alcanzables")
    axes[1].set_title(
        "Destinos únicos alcanzables por arco de tipo A₁/A₂/A₃ desde cada franja", fontsize=9
    )
    axes[1].legend(fontsize=8, ncol=3)
    axes[1].set_xticks(horas)
    axes[1].set_xticklabels([f"{h:02d}h" for h in horas], rotation=45, ha="right")

    fig.suptitle("B-06 · Conectividad de salida por franja horaria",
                 fontsize=12, fontweight="bold")
    fig.tight_layout()
    guardar(fig, out_dir, "B-06_conectividad_por_franja.png")

    # -----------------------------------------------------------------------
    # B-07 · Distribución de costos por tipo de arco (violin + boxplot)
    # -----------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(8, 5))

    data_vio = [arcos[arcos["l"] == l]["costo"].values for l in [1, 2, 3]]
    labels_v = [TIPO_LABEL[l] for l in [1, 2, 3]]

    parts = ax.violinplot(data_vio, positions=[1, 2, 3], showmedians=True,
                          showextrema=False, widths=0.6)
    for body, l in zip(parts["bodies"], [1, 2, 3]):
        body.set_facecolor(TIPO_COLOR[l])
        body.set_alpha(0.7)
    parts["cmedians"].set_color("black"); parts["cmedians"].set_lw(2)

    ax.boxplot(data_vio, positions=[1, 2, 3], widths=0.12,
               patch_artist=True, showcaps=False,
               medianprops=dict(visible=False),
               whiskerprops=dict(lw=1.2),
               boxprops=dict(facecolor="white", linewidth=1.2))

    for i, (l, d) in enumerate(zip([1, 2, 3], data_vio)):
        ax.annotate(
            f"med={int(np.median(d))}\np90={int(np.percentile(d, 90))}",
            xy=(i + 1, np.percentile(d, 95) + 20),
            ha="center", fontsize=7, color="#333333",
        )

    ax.set_xticks([1, 2, 3]); ax.set_xticklabels(labels_v, fontsize=9)
    ax.set_ylabel("Costo del arco")
    ax.set_title("B-07 · Distribución de costos por tipo de arco",
                 fontsize=11, fontweight="bold")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    guardar(fig, out_dir, "B-07_distribucion_costos_tipo.png")

    # -----------------------------------------------------------------------
    # B-08 · Red reducida: subgrafo de los viajes sin cubrir (norel) + 1 hop
    # -----------------------------------------------------------------------
    mask = arcos["i"].isin(norel_uncov) | arcos["j"].isin(norel_uncov)
    sub_arcos = arcos[mask & (arcos["l"] == 1)].copy()

    G = nx.DiGraph()
    G.add_nodes_from(norel_uncov, categoria="sin_cubrir")
    vecinos = (set(sub_arcos["i"]) | set(sub_arcos["j"])) - norel_uncov
    for v in vecinos:
        G.add_node(v, categoria="vecino")
    for _, row in sub_arcos.iterrows():
        G.add_edge(int(row["i"]), int(row["j"]), tau=row["tau"])

    rng2 = np.random.default_rng(99)
    pos = {}
    for nd in G.nodes:
        x = float(trip_hora[nd]) if nd in trip_hora.index else 5.0
        pos[nd] = (x, rng2.uniform(0, 1))

    node_colors = [
        "#C44E52" if G.nodes[n]["categoria"] == "sin_cubrir" else "#CCCCCC"
        for n in G.nodes
    ]
    node_sizes = [
        120 if G.nodes[n]["categoria"] == "sin_cubrir" else 20
        for n in G.nodes
    ]

    fig, ax = plt.subplots(figsize=(14, 6))
    nx.draw_networkx_nodes(G, pos, ax=ax, node_color=node_colors,
                           node_size=node_sizes, alpha=0.85)
    nx.draw_networkx_edges(G, pos, ax=ax, edge_color="#AAAAAA",
                           alpha=0.25, arrows=True,
                           arrowsize=6, width=0.4, connectionstyle="arc3,rad=0.1")
    labels_cron = {n: str(n) for n in norel_uncov if n in G.nodes}
    nx.draw_networkx_labels(G, pos, labels=labels_cron, ax=ax,
                            font_size=7, font_color="white", font_weight="bold")

    ax.set_xlabel("Hora de inicio del viaje (h)")
    ax.set_title(
        f"B-08 · Subgrafo A₁ de los {len(norel_uncov)} viajes sin cubrir (norel) + vecinos directos\n"
        f"Nodos rojos = sin cubrir  |  grises = vecinos  |  {G.number_of_edges():,} arcos mostrados",
        fontsize=11, fontweight="bold",
    )
    leg_elements = [
        mpatches.Patch(facecolor="#C44E52", label=f"Viaje sin cubrir ({len(norel_uncov)})"),
        mpatches.Patch(facecolor="#CCCCCC", label=f"Vecino directo ({len(vecinos)})"),
    ]
    ax.legend(handles=leg_elements, loc="upper left", fontsize=8)
    ax.set_xlim(4.5, 23)
    ax.set_xticks(horas)
    ax.set_xticklabels([f"{h:02d}h" for h in horas])
    fig.tight_layout()
    guardar(fig, out_dir, "B-08_subgrafo_viajes_sin_cubrir.png")

    print(f"\nListo. Figuras guardadas en: {out_dir}")


if __name__ == "__main__":
    BASE = Path(__file__).parent.parent
    parser = argparse.ArgumentParser(
        description="Bloque B — visualizaciones del dígrafo de compatibilidad temporal"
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
        default=BASE / "Modelo/fig_grafo",
    )
    args = parser.parse_args()
    main(args.norel_run, args.ws_run, args.instancia, args.output_dir)
