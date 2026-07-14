"""
graficos_analisis_tikz.py
--------------------------
Genera código TikZ puro (sin pgfplots, sin matplotlib) para 4 gráficos de la
sección "Análisis de resultados" de la tesis, a partir de los CSV ya
calculados por `src/analisis_rutas.py`:

  1. Histogramas de tau por tipo de arco (A1/A2/A3), 2x2 por instancia.
  2. Scatter de margen (D1j/D2j - T_final) por ruta, agrupado por experimento.
  3. Scatter de viajes por ruta vs. duración de reloj, coloreado por instancia.
  4. Boxplot pareado A2_pre vs. A2_post, por instancia.

No dibuja nada: calcula bins/cuartiles/coordenadas con pandas/numpy y escribe
el cuerpo de un `tikzpicture` completo (coordenadas ya expresadas en cm) en
archivos .tex bajo analisis/rutas/tikz/, listos para pegar dentro de un
\\begin{figure}...\\end{figure} en cap-resultados.tex.

Uso:
    python src/graficos_analisis_tikz.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
RUTAS_DIR = REPO_ROOT / "analisis" / "rutas"
OUT_DIR = RUTAS_DIR / "tikz"

# Colores ya definidos en el preámbulo de documento_tic.tex
COLOR_A1 = "colorA1"  # azul
COLOR_A2 = "colorA2"  # rojo
COLOR_A3 = "colorA3"  # verde
COLOR_A4 = "colorA4"  # naranja

EXPS_PRINCIPALES = ["E150", "E151", "E152", "E154"]
INSTANCIA_POR_EXP = {
    "E150": "C4", "E151": "C6", "E152": "C4\\_C6",
    "E153": "C1\\_C2", "E154": "C1\\_C2",
}


def cargar_datos() -> tuple[pd.DataFrame, pd.DataFrame]:
    arcos = pd.read_csv(RUTAS_DIR / "detalle_arcos.csv")
    rutas = pd.read_csv(RUTAS_DIR / "detalle_rutas.csv")
    return arcos, rutas


def _fmt(x: float) -> str:
    return f"{x:.3f}"


# ---------------------------------------------------------------------------
# Plot 1: Histogramas de tau por tipo de arco (2x2)
# ---------------------------------------------------------------------------

def generar_histogramas_tau(arcos: pd.DataFrame) -> str:
    edges = np.arange(0, 65, 5)  # 12 bins de ancho 5: [0,5) ... [55,60]
    n_bins = len(edges) - 1

    W, H = 4.4, 2.6
    gap_x, gap_y = 1.0, 1.1
    origins = {
        "E150": (0.0, H + gap_y),
        "E151": (W + gap_x, H + gap_y),
        "E152": (0.0, 0.0),
        "E154": (W + gap_x, 0.0),
    }

    slot_w = W / n_bins
    bar_w = slot_w * 0.27
    bar_gap = slot_w * 0.04
    left_margin = (slot_w - 3 * bar_w - 2 * bar_gap) / 2

    tipos = [("A1", COLOR_A1), ("A2", COLOR_A2), ("A3", COLOR_A3)]

    lines: list[str] = []
    lines.append(r"\begin{tikzpicture}[x=1cm, y=1cm]")

    for exp_id in EXPS_PRINCIPALES:
        ox, oy = origins[exp_id]
        sub_exp = arcos[arcos.exp_id == exp_id]

        counts_por_tipo = {}
        max_count = 1
        for tipo, _color in tipos:
            vals = sub_exp.loc[sub_exp.tipo == tipo, "tau"].to_numpy()
            counts, _ = np.histogram(vals, bins=edges)
            counts_por_tipo[tipo] = counts
            if counts.max() > max_count:
                max_count = int(counts.max())

        scale_y = H / (max_count * 1.15)

        lines.append(f"% ---- Panel {exp_id} ({INSTANCIA_POR_EXP[exp_id]}) ----")
        # Marco del panel
        lines.append(
            f"\\draw[black!55, thick] ({_fmt(ox)},{_fmt(oy)}) -- "
            f"({_fmt(ox + W)},{_fmt(oy)});"
        )
        lines.append(
            f"\\draw[black!55, thick] ({_fmt(ox)},{_fmt(oy)}) -- "
            f"({_fmt(ox)},{_fmt(oy + H)});"
        )
        # Ticks eje x cada 10 min (cada 2 bins)
        for tick in range(0, 61, 10):
            tx = ox + (tick / 60) * W
            lines.append(
                f"\\draw[black!45] ({_fmt(tx)},{_fmt(oy)}) -- "
                f"({_fmt(tx)},{_fmt(oy - 0.08)});"
            )
            lines.append(
                f"\\node[below, font=\\tiny, black!60] at "
                f"({_fmt(tx)},{_fmt(oy - 0.10)}) {{{tick}}};"
            )
        # Título del panel
        lines.append(
            f"\\node[above, font=\\small\\bfseries, black!70] at "
            f"({_fmt(ox + W / 2)},{_fmt(oy + H + 0.12)}) "
            f"{{{exp_id} ({INSTANCIA_POR_EXP[exp_id]})}};"
        )
        # Barras agrupadas por bin
        for i in range(n_bins):
            bin_x0 = ox + i * slot_w + left_margin
            for k, (tipo, color) in enumerate(tipos):
                cnt = int(counts_por_tipo[tipo][i])
                if cnt == 0:
                    continue
                bx0 = bin_x0 + k * (bar_w + bar_gap)
                bh = cnt * scale_y
                lines.append(
                    f"\\fill[{color}!75] ({_fmt(bx0)},{_fmt(oy)}) rectangle "
                    f"({_fmt(bx0 + bar_w)},{_fmt(oy + bh)});"
                )
        lines.append("")

    # Leyenda compartida (debajo de los paneles)
    ly = -0.55
    lines.append(
        f"\\node[draw=gray!45, fill=white, rounded corners=3pt, inner sep=4pt,\n"
        f"      anchor=north west, align=left, font=\\scriptsize] at (0,{_fmt(ly)}) {{%\n"
        f"  \\textcolor{{{COLOR_A1}!75}}{{\\rule[0.6ex]{{5mm}}{{2pt}}}}\\; Espera $A_1$ \\quad\n"
        f"  \\textcolor{{{COLOR_A2}!75}}{{\\rule[0.6ex]{{5mm}}{{2pt}}}}\\; Pausa para descanso $A_2$ \\quad\n"
        f"  \\textcolor{{{COLOR_A3}!75}}{{\\rule[0.6ex]{{5mm}}{{2pt}}}}\\; Relevo $A_3$\n"
        f"}};"
    )
    lines.append(r"\end{tikzpicture}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Plot 2: Scatter margen (D1j/D2j - T_final) por ruta
# ---------------------------------------------------------------------------

def generar_scatter_margen(rutas: pd.DataFrame) -> str:
    exps = ["E150", "E151", "E152", "E153", "E154"]
    xmin, xmax = -160.0, 250.0
    W = 11.0
    scale_x = W / (xmax - xmin)
    row_h = 0.8
    row_y = {exp: (len(exps) - 1 - i) * row_h for i, exp in enumerate(exps)}

    rng = np.random.default_rng(0)

    lines: list[str] = []
    lines.append(r"\begin{tikzpicture}[x=1cm, y=1cm]")

    top_y = row_y[exps[0]] + row_h * 0.55
    bot_y = row_y[exps[-1]] - row_h * 0.55

    # Línea vertical en margen=0
    x0 = (0 - xmin) * scale_x
    lines.append(
        f"\\draw[gray!55, thin, dashed] ({_fmt(x0)},{_fmt(bot_y - 0.3)}) -- "
        f"({_fmt(x0)},{_fmt(top_y + 0.3)});"
    )
    lines.append(
        f"\\node[above, font=\\tiny\\bfseries, black!55, align=center] at "
        f"({_fmt(x0)},{_fmt(top_y + 0.55)}) {{margen $=0$}};"
    )
    lines.append(
        f"\\node[above, font=\\tiny, black!50, align=center] at "
        f"({_fmt(x0 - 1.9)},{_fmt(top_y + 0.28)}) {{$\\leftarrow$ excede el objetivo}};"
    )
    lines.append(
        f"\\node[above, font=\\tiny, black!50, align=center] at "
        f"({_fmt(x0 + 2.0)},{_fmt(top_y + 0.28)}) {{penalización activa $\\rightarrow$}};"
    )

    # Filas por experimento
    for exp in exps:
        y = row_y[exp]
        lines.append(
            f"\\draw[gray!25, thin] ({_fmt((xmin - xmin) * scale_x)},{_fmt(y)}) -- "
            f"({_fmt((xmax - xmin) * scale_x)},{_fmt(y)});"
        )
        lines.append(
            f"\\node[left, font=\\tiny\\bfseries, black!70] at "
            f"({_fmt(-0.15)},{_fmt(y)}) {{{exp}}};"
        )

    # Puntos (una fila por ruta)
    for exp in exps:
        sub = rutas[rutas.exp_id == exp]
        y0 = row_y[exp]
        for _, row in sub.iterrows():
            if row.clasificacion not in ("corta", "larga"):
                continue
            x = (row.margen_D_min - xmin) * scale_x
            jitter = rng.uniform(-0.28, 0.28)
            y = y0 + jitter
            color = COLOR_A1 if row.clasificacion == "corta" else COLOR_A4
            lines.append(
                f"\\fill[{color}!80] ({_fmt(x)},{_fmt(y)}) circle (0.045);"
            )

    # Eje x
    axis_y = bot_y - 0.55
    lines.append(
        f"\\draw[->, black!60, thick] ({_fmt((xmin - xmin) * scale_x)},{_fmt(axis_y)}) -- "
        f"({_fmt((xmax - xmin) * scale_x + 0.3)},{_fmt(axis_y)});"
    )
    for tick in range(-150, 251, 50):
        tx = (tick - xmin) * scale_x
        lines.append(
            f"\\draw[black!45] ({_fmt(tx)},{_fmt(axis_y)}) -- "
            f"({_fmt(tx)},{_fmt(axis_y - 0.08)});"
        )
        lines.append(
            f"\\node[below, font=\\tiny, black!60] at "
            f"({_fmt(tx)},{_fmt(axis_y - 0.10)}) {{{tick}}};"
        )
    lines.append(
        f"\\node[below, font=\\small] at "
        f"({_fmt((xmax - xmin) * scale_x / 2)},{_fmt(axis_y - 0.45)}) "
        f"{{Margen respecto al objetivo de cierre [min] "
        f"($D_{{\\mathrm{{1jor}}}}$ si corta, $D_{{\\mathrm{{2jor}}}}$ si larga, menos $T$ final)}};"
    )

    # Leyenda
    ly = axis_y - 0.9
    lines.append(
        f"\\node[draw=gray!45, fill=white, rounded corners=3pt, inner sep=4pt,\n"
        f"      anchor=north west, align=left, font=\\scriptsize] at (0,{_fmt(ly)}) {{%\n"
        f"  \\textcolor{{{COLOR_A1}!80}}{{\\textbullet}}\\; Ruta de una jornada \\quad\n"
        f"  \\textcolor{{{COLOR_A4}!80}}{{\\textbullet}}\\; Ruta de dos jornadas\n"
        f"}};"
    )
    lines.append(r"\end{tikzpicture}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Plot 3: Scatter viajes por ruta vs. duración de reloj
# ---------------------------------------------------------------------------

def generar_scatter_viajes_duracion(rutas: pd.DataFrame) -> str:
    xmin, xmax = 3, 19
    ymin, ymax = 460, 1070
    W, H = 8.5, 6.0
    scale_x = W / (xmax - xmin)
    scale_y = H / (ymax - ymin)

    instancias = [
        ("C4", COLOR_A1), ("C6", COLOR_A2),
        ("C4\\_C6", COLOR_A3), ("C1\\_C2", COLOR_A4),
    ]
    rutas = rutas.copy()
    rutas["instancia_lbl"] = rutas["instancia"].str.replace("_", "\\_", regex=False)

    rng = np.random.default_rng(0)

    lines: list[str] = []
    lines.append(r"\begin{tikzpicture}[x=1cm, y=1cm]")

    # Ejes
    lines.append(r"\draw[->, black!60, thick] (0,0) -- "
                  f"({_fmt(W + 0.3)},0) node[right, font=\\small] {{Viajes por ruta}};")
    lines.append(r"\draw[->, black!60, thick] (0,0) -- "
                  f"(0,{_fmt(H + 0.3)}) node[above, font=\\small, align=center] "
                  r"{Duración de\\reloj [min]};")
    for tick in range(4, 19, 2):
        tx = (tick - xmin) * scale_x
        lines.append(f"\\draw[black!45] ({_fmt(tx)},0) -- ({_fmt(tx)},-0.08);")
        lines.append(f"\\node[below, font=\\tiny, black!60] at ({_fmt(tx)},-0.12) {{{tick}}};")
    for tick in range(500, 1051, 100):
        ty = (tick - ymin) * scale_y
        lines.append(f"\\draw[black!45] (0,{_fmt(ty)}) -- (-0.08,{_fmt(ty)});")
        lines.append(f"\\node[left, font=\\tiny, black!60] at (-0.12,{_fmt(ty)}) {{{tick}}};")

    # Puntos
    for instancia, color in instancias:
        sub = rutas[rutas.instancia_lbl == instancia]
        for _, row in sub.iterrows():
            x = (row.n_viajes - xmin) * scale_x + rng.uniform(-0.05, 0.05)
            y = (row.dur_reloj_min - ymin) * scale_y + rng.uniform(-0.05, 0.05)
            lines.append(f"\\fill[{color}!80] ({_fmt(x)},{_fmt(y)}) circle (0.045);")

    # Leyenda
    ly = H + 0.9
    entries = " \\quad\n  ".join(
        f"\\textcolor{{{color}!80}}{{\\textbullet}}\\; {inst}"
        for inst, color in instancias
    )
    lines.append(
        f"\\node[draw=gray!45, fill=white, rounded corners=3pt, inner sep=4pt,\n"
        f"      anchor=south west, align=left, font=\\scriptsize] at (1.8,{_fmt(H + 0.45)}) {{%\n"
        f"  {entries}\n"
        f"}};"
    )
    lines.append(r"\end{tikzpicture}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Plot 4: Boxplot pareado A2_pre vs. A2_post
# ---------------------------------------------------------------------------

def _quartiles(vals: np.ndarray) -> tuple[float, float, float, float, float]:
    return (
        float(np.min(vals)),
        float(np.quantile(vals, 0.25)),
        float(np.median(vals)),
        float(np.quantile(vals, 0.75)),
        float(np.max(vals)),
    )


def generar_boxplot_a2(arcos: pd.DataFrame) -> str:
    exps = EXPS_PRINCIPALES
    group_spacing = 2.2
    box_offset = 0.35
    box_w = 0.5
    H = 5.0
    scale_y = H / 60.0

    a2 = arcos[arcos.tipo == "A2"]

    lines: list[str] = []
    lines.append(r"\begin{tikzpicture}[x=1cm, y=1cm]")

    # Eje y y línea guía en tau=30 (ideal de A2)
    lines.append(f"\\draw[->, black!60, thick] (-0.6,0) -- (-0.6,{_fmt(H + 0.3)}) "
                  r"node[above, font=\small] {$\tau$ [min]};")
    for tick in range(0, 61, 10):
        ty = tick * scale_y
        lines.append(f"\\draw[black!45] (-0.6,{_fmt(ty)}) -- (-0.68,{_fmt(ty)});")
        lines.append(f"\\node[left, font=\\tiny, black!60] at (-0.72,{_fmt(ty)}) {{{tick}}};")
    ideal_y = 30 * scale_y
    lines.append(
        f"\\draw[black!35, dashed, thin] (-0.6,{_fmt(ideal_y)}) -- "
        f"({_fmt((len(exps) - 1) * group_spacing + 1.0)},{_fmt(ideal_y)});"
    )
    lines.append(
        f"\\node[right, font=\\tiny, black!50] at "
        f"({_fmt((len(exps) - 1) * group_spacing + 1.0)},{_fmt(ideal_y)}) {{$\\tau^*=30$}};"
    )

    for g, exp in enumerate(exps):
        xg = g * group_spacing
        for subtipo, dx, color in (
            ("A2_pre", -box_offset, f"{COLOR_A2}!50"),
            ("A2_post", box_offset, f"{COLOR_A2}!90"),
        ):
            vals = a2.loc[(a2.exp_id == exp) & (a2.subtipo == subtipo), "tau"].to_numpy()
            if len(vals) == 0:
                continue
            vmin, q1, med, q3, vmax = _quartiles(vals)
            x = xg + dx
            x0, x1 = x - box_w / 2, x + box_w / 2
            y_min, y_q1, y_med, y_q3, y_max = (
                vmin * scale_y, q1 * scale_y, med * scale_y, q3 * scale_y, vmax * scale_y,
            )
            # Bigotes
            lines.append(f"\\draw[black!65, thick] ({_fmt(x)},{_fmt(y_min)}) -- ({_fmt(x)},{_fmt(y_q1)});")
            lines.append(f"\\draw[black!65, thick] ({_fmt(x)},{_fmt(y_q3)}) -- ({_fmt(x)},{_fmt(y_max)});")
            lines.append(f"\\draw[black!65] ({_fmt(x - box_w / 4)},{_fmt(y_min)}) -- ({_fmt(x + box_w / 4)},{_fmt(y_min)});")
            lines.append(f"\\draw[black!65] ({_fmt(x - box_w / 4)},{_fmt(y_max)}) -- ({_fmt(x + box_w / 4)},{_fmt(y_max)});")
            # Caja
            lines.append(f"\\fill[{color}] ({_fmt(x0)},{_fmt(y_q1)}) rectangle ({_fmt(x1)},{_fmt(y_q3)});")
            lines.append(f"\\draw[black!70, thin] ({_fmt(x0)},{_fmt(y_q1)}) rectangle ({_fmt(x1)},{_fmt(y_q3)});")
            # Mediana
            lines.append(f"\\draw[black!85, very thick] ({_fmt(x0)},{_fmt(y_med)}) -- ({_fmt(x1)},{_fmt(y_med)});")

        lines.append(
            f"\\node[below, font=\\small, black!70] at ({_fmt(xg)},-0.15) "
            f"{{{INSTANCIA_POR_EXP[exp]}}};"
        )

    # Leyenda
    ly = H + 0.7
    lines.append(
        f"\\node[draw=gray!45, fill=white, rounded corners=3pt, inner sep=4pt,\n"
        f"      anchor=south west, align=left, font=\\scriptsize] at (0.8,{_fmt(ly)}) {{%\n"
        f"  \\textcolor{{{COLOR_A2}!50}}{{\\rule[0.6ex]{{5mm}}{{2pt}}}}\\; Antes del relevo ($A_2$ etapa $0\\to1$) \\quad\n"
        f"  \\textcolor{{{COLOR_A2}!90}}{{\\rule[0.6ex]{{5mm}}{{2pt}}}}\\; Después del relevo ($A_2$ etapa $2\\to3$)\n"
        f"}};"
    )
    lines.append(r"\end{tikzpicture}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main() -> None:
    arcos, rutas = cargar_datos()
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    plots = {
        "histogramas_tau.tex": generar_histogramas_tau(arcos),
        "scatter_margen.tex": generar_scatter_margen(rutas),
        "scatter_viajes_duracion.tex": generar_scatter_viajes_duracion(rutas),
        "boxplot_a2.tex": generar_boxplot_a2(arcos),
    }
    for nombre, contenido in plots.items():
        destino = OUT_DIR / nombre
        destino.write_text(contenido, encoding="utf-8")
        print(f"Escrito: {destino}")


if __name__ == "__main__":
    main()
