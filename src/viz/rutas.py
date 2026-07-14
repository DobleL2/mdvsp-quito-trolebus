"""
visualizar_resultados_v4.py
---------------------------
Visualiza rutas obtenidas por resolver_modelo_v4 en formato Gantt horizontal.

Entrada esperada:
  - Instancia .txt (para tiempos de viajes y estructura de jornada)
  - CSV exportado por exportar_solucion(...) con columnas:
      ruta_id, posicion, nodo

Uso:
  python scripts/visualizar_resultados_v4.py \
      --instancia Entradas/instancias/instance_C6.txt \
      --rutas-csv Modelo/experimentos/.../soluciones/run_0001_instance_C6.csv \
      --salida Modelo/gantt_C6.png
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import matplotlib.patches as mpatches
import pandas as pd

from mdvsp.instancia import leer_instancia


# ---------------------------------------------------------------------------
# Paleta y etiquetas
# ---------------------------------------------------------------------------
COLORES = {
    "PRE":   "#A0A0A0",   # gris — preoperacional
    "VIAJE": "#4472C4",   # azul — servicio
    "A1":    "#E0E0E0",   # gris — tiempo muerto (con hatch en el plot)
    "A2":    "#ED7D31",   # naranja — break largo
    "A3":    "#70AD47",   # verde — relevo de conductor
    "WAIT":  "#FF4D4D",   # rojo — espera fuera de ventana
}

ETIQUETAS = {
    "PRE":   "Preoperacional",
    "VIAJE": "Viaje (servicio)",
    "A1":    "Tiempo muerto",
    "A2":    "Break largo",
    "A3":    "Relevo conductor",
    "WAIT":  "Espera anómala",
}

# Fondo por depósito (instancias multi-depósito)
_FONDOS_DEPOSITO = ["#EEF3FB", "#FFF4EE", "#EDFAEE", "#FFF0F0", "#F5EEFF"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _min_a_hhmm(minutos: float) -> str:
    h = int(minutos) // 60
    m = int(minutos) % 60
    return f"{h:02d}:{m:02d}"


def _min_a_horas(minutos: float) -> str:
    """Formatea minutos como '1h', '1h30', etc."""
    h = int(minutos) // 60
    m = int(minutos) % 60
    if m == 0:
        return f"{h}h"
    return f"{h}h{m:02d}"


def _parse_trip_nodes(nodos: list[str]) -> list[int]:
    trips: list[int] = []
    for n in nodos:
        s = str(n)
        if s.startswith("s_") or s.startswith("t_"):
            continue
        try:
            trips.append(int(s))
        except ValueError:
            continue
    return trips


def _deposito_de_ruta(nodos: list[str]) -> int:
    """Extrae el ID de depósito de origen de la ruta (nodo s_K)."""
    for n in nodos:
        if str(n).startswith("s_"):
            try:
                return int(str(n)[2:])
            except ValueError:
                pass
    return 0


def _tipo_arco_por_fases(f_i: int, f_j: int) -> str:
    """Determina el tipo de arco a partir del cambio de etapa entre viajes consecutivos."""
    if f_i == f_j:
        return "A1"
    if f_i == 0 and f_j == 1:
        return "A2"
    if f_i == 1 and f_j == 2:
        return "A3"
    if f_i == 2 and f_j == 3:
        return "A2"
    return "WAIT"


def _build_segments_absoluto(
    trips: list[int],
    etapas: dict[int, int],
    viajes_by_id: dict,
    preop: int,
):
    """
    Devuelve lista de (tipo, start_abs, duracion) en minutos desde medianoche.
    Usa etapas reales del solver para determinar el tipo de arco.
    """
    if not trips:
        return []

    segments = []
    first = viajes_by_id[trips[0]]

    if preop > 0:
        segments.append(("PRE", first.a - preop, preop))

    segments.append(("VIAJE", first.a, first.d))

    for id_i, id_j in zip(trips[:-1], trips[1:]):
        vi = viajes_by_id[id_i]
        vj = viajes_by_id[id_j]
        tau = vj.a - vi.b
        if tau > 0:
            f_i = etapas.get(id_i, 0)
            f_j = etapas.get(id_j, 0)
            tipo = _tipo_arco_por_fases(f_i, f_j)
            segments.append((tipo, vi.b, tau))
        segments.append(("VIAJE", vj.a, vj.d))

    return segments


def _dibujar_barra(ax, tipo: str, start: float, dur: float):
    """Dibuja una barra del Gantt; A1 usa hatch para mejor visibilidad."""
    color = COLORES.get(tipo, "#cccccc")
    if tipo == "A1":
        ax.barh(y=0, width=dur, left=start,
                color=color, height=0.55,
                edgecolor="#AAAAAA", linewidth=0.5,
                hatch="///", zorder=2)
    else:
        ax.barh(y=0, width=dur, left=start,
                color=color, height=0.55,
                edgecolor="white", linewidth=0.4,
                zorder=2)


def _titulo_split(titulo: str | None, fallback: str) -> tuple[str, str]:
    """Divide titulo en (línea_principal, subtítulo). Separador: primer \\n."""
    s = titulo or fallback
    if "\n" in s:
        main, sub = s.split("\n", 1)
        return main.strip(), sub.strip()
    return s.strip(), ""


def _parsear_sin_cubrir(titulo: str | None) -> int:
    """Extrae sin_cubrir=N del string de título si existe."""
    if not titulo:
        return 0
    m = re.search(r"sin_cubrir=(\d+)", titulo)
    return int(m.group(1)) if m else 0


def _aplicar_estilo_ax(ax, dep_id: int, idx: int, n_depositos: int):
    """Aplica fondo (por depósito si hay >1), gridlines y limpia spines."""
    if n_depositos > 1:
        ax.set_facecolor(_FONDOS_DEPOSITO[dep_id % len(_FONDOS_DEPOSITO)])
    elif idx % 2 == 0:
        ax.set_facecolor("#F8F8F8")

    ax.xaxis.grid(True, which="major", color="#DDDDDD", linewidth=0.5, zorder=0)
    ax.set_axisbelow(True)
    ax.set_yticks([])
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_visible(False)


# ---------------------------------------------------------------------------
# Función principal de visualización
# ---------------------------------------------------------------------------

def visualizar(
    instancia_path: Path,
    rutas_csv: Path,
    salida: Path | None,
    max_rutas: int | None,
    titulo: str | None = None,
):
    inst = leer_instancia(instancia_path)
    df = pd.read_csv(rutas_csv)

    if not {"ruta_id", "posicion", "nodo"}.issubset(df.columns):
        raise ValueError("El CSV no tiene columnas requeridas: ruta_id, posicion, nodo")

    df = df.sort_values(["ruta_id", "posicion"]).copy()
    rutas_raw = [g["nodo"].astype(str).tolist() for _, g in df.groupby("ruta_id")]
    if max_rutas is not None:
        rutas_raw = rutas_raw[:max_rutas]
    if not rutas_raw:
        raise ValueError("No se encontraron rutas en el CSV")

    etapas: dict[int, int] = {}
    if "etapa" in df.columns:
        for _, row in df.iterrows():
            try:
                etapas[int(row["nodo"])] = int(row["etapa"])
            except (ValueError, TypeError):
                pass

    viajes_by_id = {v.id: v for v in inst.viajes}
    preop = inst.estructura_ruta.dur3 if inst.estructura_ruta is not None else 0

    all_trips = [_parse_trip_nodes(r) for r in rutas_raw]
    all_segs  = [
        _build_segments_absoluto(trips, etapas, viajes_by_id, preop)
        for trips in all_trips
    ]
    depositos = [_deposito_de_ruta(r) for r in rutas_raw]

    # Ordenar rutas por hora de inicio (patrón temporal natural)
    orden = sorted(range(len(all_segs)),
                   key=lambda i: all_segs[i][0][1] if all_segs[i] else float("inf"))
    all_trips = [all_trips[i] for i in orden]
    all_segs  = [all_segs[i]  for i in orden]
    depositos = [depositos[i] for i in orden]

    n_depositos = len(set(depositos))

    all_starts = [s[1] for segs in all_segs for s in segs]
    all_ends   = [s[1] + s[2] for segs in all_segs for s in segs]
    if not all_starts:
        raise ValueError("No hay segmentos para visualizar")

    t_min = min(all_starts) - 10
    span  = max(all_ends) - t_min
    t_max = max(all_ends) + max(30, span * 0.12)   # espacio generoso para texto

    # ── Layout ───────────────────────────────────────────────────────────────
    n = len(all_segs)
    row_h = 1.3
    fig_h = max(3.5, n * row_h + 1.8)
    fig, axs = plt.subplots(
        n, 1,
        figsize=(15, fig_h),
        sharex=True,
        gridspec_kw={"hspace": 0.15},
    )
    if n == 1:
        axs = [axs]

    hitos: list[tuple[float, str]] = []
    if inst.estructura_ruta is not None:
        er = inst.estructura_ruta
        hitos = [(er.D1, "D₁"), (er.D2, "D₂"), (er.D3, "D₃"), (er.D4, "D₄")]

    tipos_usados: set[str] = set()

    for idx, (ax, trips, segs, dep) in enumerate(
        zip(axs, all_trips, all_segs, depositos), start=1
    ):
        _aplicar_estilo_ax(ax, dep, idx, n_depositos)

        if not segs:
            dep_lbl = f"\n(dep {dep})" if n_depositos > 1 else ""
            ax.set_ylabel(f"R{idx}{dep_lbl}", rotation=0, ha="right", va="center",
                          fontsize=9, labelpad=8)
            ax.set_xlim(t_min, t_max)
            continue

        ruta_start = segs[0][1]
        ruta_end   = segs[-1][1] + segs[-1][2]

        for tipo, start, dur in segs:
            _dibujar_barra(ax, tipo, start, dur)
            tipos_usados.add(tipo)

        # Hitos — etiqueta solo en el primer subplot
        for xv, label in hitos:
            if ruta_start <= xv <= ruta_end + 30:
                ax.axvline(x=xv, color="#C00000", linestyle="--",
                           linewidth=1.0, alpha=0.75, zorder=3)
                if idx == 1:
                    ax.text(xv + 1, 0.92, label,
                            color="#C00000", fontsize=7.5, fontweight="bold",
                            va="top", ha="left",
                            transform=ax.get_xaxis_transform())

        dur_total = ruta_end - ruta_start
        n_trips   = len(trips)
        ax.text(ruta_end + 4, 0,
                f"{n_trips} viajes  |  {dur_total:.0f} min",
                va="center", ha="left", fontsize=8, color="#444444")

        dep_lbl = f"\n(dep {dep})" if n_depositos > 1 else ""
        ax.set_ylabel(f"R{idx}{dep_lbl}", rotation=0, ha="right", va="center",
                      fontsize=9, labelpad=8)
        ax.set_xlim(t_min, t_max)

    # ── Eje X ────────────────────────────────────────────────────────────────
    axs[-1].xaxis.set_major_locator(ticker.MultipleLocator(60))
    axs[-1].xaxis.set_minor_locator(ticker.MultipleLocator(30))
    axs[-1].xaxis.set_major_formatter(
        ticker.FuncFormatter(lambda x, _: _min_a_hhmm(x))
    )
    axs[-1].tick_params(axis="x", labelsize=9)
    axs[-1].set_xlabel("Hora del día", fontsize=11, labelpad=6)

    # ── Título con jerarquía ─────────────────────────────────────────────────
    titulo_principal, subtitulo = _titulo_split(titulo, f"Gantt de rutas — {instancia_path.stem}")
    fig.suptitle(titulo_principal, fontsize=13, fontweight="bold", y=0.995)
    if subtitulo:
        fig.text(0.5, 0.978, subtitulo, ha="center", fontsize=9,
                 color="#555555", transform=fig.transFigure)

    # ── Viajes sin cubrir ────────────────────────────────────────────────────
    n_sc = _parsear_sin_cubrir(titulo)
    if n_sc > 0:
        fig.text(0.01, 0.002,
                 f"Atención: {n_sc} viaje(s) sin cubrir en esta solución",
                 ha="left", fontsize=8, color="#C00000",
                 transform=fig.transFigure)

    # ── Leyenda ──────────────────────────────────────────────────────────────
    orden_leyenda = ["VIAJE", "PRE", "A1", "A2", "A3", "WAIT"]
    handles = []
    for k in orden_leyenda:
        if k not in tipos_usados:
            continue
        if k == "A1":
            p = mpatches.Patch(facecolor=COLORES[k], edgecolor="#AAAAAA",
                               hatch="///", label=ETIQUETAS[k])
        else:
            p = mpatches.Patch(color=COLORES[k], label=ETIQUETAS[k])
        handles.append(p)
    if hitos:
        handles.append(
            plt.Line2D([0], [0], color="#C00000", linestyle="--",
                       linewidth=1.2, label="Hito de jornada (D₁–D₄)")
        )
    fig.legend(
        handles=handles,
        loc="lower center",
        ncol=len(handles),
        fontsize=9,
        frameon=True,
        bbox_to_anchor=(0.5, 0.0),
        bbox_transform=fig.transFigure,
    )

    plt.tight_layout(rect=[0.0, 0.055, 1.0, 0.965])

    if salida is not None:
        salida.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(salida, dpi=180, bbox_inches="tight")
        print(f"Figura guardada en: {salida}")
    else:
        plt.show()

    plt.close(fig)


# ---------------------------------------------------------------------------
# Visualización comparativa (ruta completa, eje relativo)
# ---------------------------------------------------------------------------

def visualizar_primer_viaje(
    instancia_path: Path,
    rutas_csv: Path,
    salida: Path | None,
    max_rutas: int | None = None,
    titulo: str | None = None,
    relativo: bool = True,
):
    """Muestra la ruta completa de cada vehículo en eje relativo (x=0 = inicio de ruta)
    para comparar estructura entre rutas.

    relativo=True: todas las rutas desplazadas a x=0.
    relativo=False: eje x en tiempo absoluto HH:MM.
    """
    inst = leer_instancia(instancia_path)
    df = pd.read_csv(rutas_csv)

    if not {"ruta_id", "posicion", "nodo"}.issubset(df.columns):
        raise ValueError("El CSV no tiene columnas requeridas: ruta_id, posicion, nodo")

    df = df.sort_values(["ruta_id", "posicion"]).copy()
    rutas_raw = [g["nodo"].astype(str).tolist() for _, g in df.groupby("ruta_id")]
    if max_rutas is not None:
        rutas_raw = rutas_raw[:max_rutas]
    if not rutas_raw:
        raise ValueError("No se encontraron rutas en el CSV")

    etapas: dict[int, int] = {}
    if "etapa" in df.columns:
        for _, row in df.iterrows():
            try:
                etapas[int(row["nodo"])] = int(row["etapa"])
            except (ValueError, TypeError):
                pass

    viajes_by_id = {v.id: v for v in inst.viajes}
    preop = inst.estructura_ruta.dur3 if inst.estructura_ruta is not None else 0

    all_trips = [_parse_trip_nodes(r) for r in rutas_raw]
    all_segs  = [
        _build_segments_absoluto(trips, etapas, viajes_by_id, preop)
        for trips in all_trips
    ]
    depositos = [_deposito_de_ruta(r) for r in rutas_raw]

    # Ordenar por duración total (de mayor a menor) para facilitar comparación
    def _duracion(segs):
        if not segs:
            return 0
        return segs[-1][1] + segs[-1][2] - segs[0][1]

    orden = sorted(range(len(all_segs)), key=lambda i: -_duracion(all_segs[i]))
    all_trips = [all_trips[i] for i in orden]
    all_segs  = [all_segs[i]  for i in orden]
    depositos = [depositos[i] for i in orden]

    n_depositos = len(set(depositos))

    # En modo relativo desplazamos cada ruta para que empiece en 0
    offsets: list[float] = []
    if relativo:
        segs_plot = []
        for segs in all_segs:
            if not segs:
                segs_plot.append([])
                offsets.append(0.0)
                continue
            offset = segs[0][1]
            offsets.append(offset)
            segs_plot.append([(tipo, start - offset, dur) for tipo, start, dur in segs])
    else:
        segs_plot = all_segs
        offsets = [segs[0][1] if segs else 0.0 for segs in all_segs]

    all_starts = [s[1] for segs in segs_plot for s in segs]
    all_ends   = [s[1] + s[2] for segs in segs_plot for s in segs]
    if not all_starts:
        raise ValueError("No hay segmentos para visualizar")

    t_min = min(all_starts) - 5
    span  = max(all_ends) - t_min
    t_max = max(all_ends) + max(30, span * 0.12)

    hitos_abs: list[tuple[float, str]] = []
    if inst.estructura_ruta is not None:
        er = inst.estructura_ruta
        hitos_abs = [(er.D1, "D₁"), (er.D2, "D₂"), (er.D3, "D₃"), (er.D4, "D₄")]

    n = len(segs_plot)
    row_h = 1.2
    fig_h = max(3.5, n * row_h + 1.8)
    fig, axs = plt.subplots(
        n, 1,
        figsize=(13, fig_h),
        sharex=True,
        gridspec_kw={"hspace": 0.15},
    )
    if n == 1:
        axs = [axs]

    tipos_usados: set[str] = set()
    hitos_dibujados = False

    for idx, (ax, trips, segs, offset, dep) in enumerate(
        zip(axs, all_trips, segs_plot, offsets, depositos), start=1
    ):
        _aplicar_estilo_ax(ax, dep, idx, n_depositos)

        if not segs:
            dep_lbl = f"\n(dep {dep})" if n_depositos > 1 else ""
            ax.set_ylabel(f"R{idx}{dep_lbl}", rotation=0, ha="right", va="center",
                          fontsize=9, labelpad=8)
            ax.set_xlim(t_min, t_max)
            continue

        for tipo, start, dur in segs:
            _dibujar_barra(ax, tipo, start, dur)
            tipos_usados.add(tipo)

        ruta_end = segs[-1][1] + segs[-1][2]
        n_trips  = len(trips)
        ax.text(ruta_end + 3, 0,
                f"{n_trips} viajes  |  {ruta_end:.0f} min",
                va="center", ha="left", fontsize=8, color="#444444")

        # Hitos desplazados por offset de la ruta
        for xv_abs, label in hitos_abs:
            xv = xv_abs - offset if relativo else xv_abs
            if t_min <= xv <= ruta_end + 30:
                ax.axvline(x=xv, color="#C00000", linestyle="--",
                           linewidth=1.0, alpha=0.75, zorder=3)
                # En relativo, etiquetar cada hito en cada ruta (posición varía por ruta)
                # En absoluto, solo en primer subplot
                if relativo or idx == 1:
                    ax.text(xv + 1, 0.92, label,
                            color="#C00000", fontsize=7, fontweight="bold",
                            va="top", ha="left",
                            transform=ax.get_xaxis_transform())
                hitos_dibujados = True

        dep_lbl = f"\n(dep {dep})" if n_depositos > 1 else ""
        ax.set_ylabel(f"R{idx}{dep_lbl}", rotation=0, ha="right", va="center",
                      fontsize=9, labelpad=8)
        ax.set_xlim(t_min, t_max)

    # ── Eje X ────────────────────────────────────────────────────────────────
    axs[-1].xaxis.set_major_locator(ticker.MultipleLocator(60))
    axs[-1].xaxis.set_minor_locator(ticker.MultipleLocator(30))
    if relativo:
        axs[-1].xaxis.set_major_formatter(
            ticker.FuncFormatter(lambda x, _: _min_a_horas(x))
        )
        axs[-1].set_xlabel("Tiempo desde inicio de ruta", fontsize=11, labelpad=6)
    else:
        axs[-1].xaxis.set_major_formatter(
            ticker.FuncFormatter(lambda x, _: _min_a_hhmm(x))
        )
        axs[-1].set_xlabel("Hora del día", fontsize=11, labelpad=6)
    axs[-1].tick_params(axis="x", labelsize=9)

    # ── Título con jerarquía ─────────────────────────────────────────────────
    modo_str = "relativo" if relativo else "absoluto"
    fallback = f"Rutas comparativas ({modo_str}) — {instancia_path.stem}"
    titulo_in = titulo or fallback
    if titulo and "\n" in titulo:
        main_raw, sub_raw = titulo.split("\n", 1)
        titulo_principal = main_raw.strip()
        subtitulo = f"{sub_raw.strip()}  ·  comparativo {modo_str}"
    else:
        titulo_principal = titulo_in
        subtitulo = f"comparativo {modo_str}"

    fig.suptitle(titulo_principal, fontsize=12, fontweight="bold", y=0.995)
    fig.text(0.5, 0.978, subtitulo, ha="center", fontsize=9,
             color="#555555", transform=fig.transFigure)

    # ── Leyenda ──────────────────────────────────────────────────────────────
    orden_leyenda = ["VIAJE", "PRE", "A1", "A2", "A3", "WAIT"]
    handles = []
    for k in orden_leyenda:
        if k not in tipos_usados:
            continue
        if k == "A1":
            p = mpatches.Patch(facecolor=COLORES[k], edgecolor="#AAAAAA",
                               hatch="///", label=ETIQUETAS[k])
        else:
            p = mpatches.Patch(color=COLORES[k], label=ETIQUETAS[k])
        handles.append(p)
    if hitos_dibujados:
        lbl = "Hito de jornada (D₁–D₄, por ruta)" if relativo else "Hito de jornada (D₁–D₄)"
        handles.append(
            plt.Line2D([0], [0], color="#C00000", linestyle="--",
                       linewidth=1.2, label=lbl)
        )
    fig.legend(
        handles=handles,
        loc="lower center",
        ncol=len(handles),
        fontsize=9,
        frameon=True,
        bbox_to_anchor=(0.5, 0.0),
        bbox_transform=fig.transFigure,
    )

    plt.tight_layout(rect=[0.0, 0.055, 1.0, 0.965])

    if salida is not None:
        salida.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(salida, dpi=180, bbox_inches="tight")
        print(f"Figura guardada en: {salida}")
    else:
        plt.show()

    plt.close(fig)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Gantt de rutas — modelo v4")
    parser.add_argument("--instancia", required=True, type=Path)
    parser.add_argument("--rutas-csv", required=True, type=Path)
    parser.add_argument("--salida",    type=Path, default=None)
    parser.add_argument("--max-rutas", type=int,  default=None)
    parser.add_argument("--titulo",    type=str,  default=None)
    args = parser.parse_args()

    visualizar(args.instancia, args.rutas_csv, args.salida, args.max_rutas, args.titulo)


if __name__ == "__main__":
    main()
