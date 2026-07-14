"""
graficos_capitulo4_tikz.py
---------------------------
Genera código TikZ puro (sin pgfplots, sin matplotlib) para 7 gráficos
ilustrativos del resto del Capítulo 4 (Resultados) de la tesis, a partir de
datos que YA existen como números literales en las tablas del propio
capítulo (`formato-tic/Capitulos-Anexos/cap-resultados.tex`). No lee ningún
CSV: cada función tiene sus datos hardcodeados con un comentario que cita la
tabla fuente exacta, para que cualquier cifra citada en el capítulo pueda
verificarse a simple vista contra este script.

Uso:
    python src/graficos_capitulo4_tikz.py
"""

from __future__ import annotations

import math
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "analisis" / "rutas" / "tikz"

COLOR_A0 = "colorA0"  # negro
COLOR_A1 = "colorA1"  # azul
COLOR_A2 = "colorA2"  # rojo
COLOR_A3 = "colorA3"  # verde
COLOR_A4 = "colorA4"  # naranja
COLOR_A5 = "violet"   # 6.o color (solo para gráficos de 6 configuraciones)


def _fmt(x: float) -> str:
    return f"{x:.3f}"


# ---------------------------------------------------------------------------
# 1. NoRel en C1_C2: viajes sin cubrir vs. tiempo de NoRel
# ---------------------------------------------------------------------------

def generar_norel_timeline() -> str:
    # Fuente: tab:norel (E099/E142/E143/E144, columna "sin cub."), prosa
    # líneas ~1120-1128 de cap-resultados.tex.
    puntos = [(0, 792), (90, 209), (240, 74), (450, 51)]

    W, H = 9.0, 5.0
    xmin, xmax = 0, 470
    ymin, ymax = 0, 950
    scale_x = W / (xmax - xmin)
    scale_y = H / (ymax - ymin)

    def X(x):
        return (x - xmin) * scale_x

    def Y(y):
        return (y - ymin) * scale_y

    lines: list[str] = []
    lines.append(r"\begin{tikzpicture}[x=1cm, y=1cm]")
    lines.append(f"\\draw[->, black!60, thick] (0,0) -- ({_fmt(W + 0.3)},0) "
                  r"node[right, font=\small] {NoRel [min]};")
    lines.append(f"\\draw[->, black!60, thick] (0,0) -- (0,{_fmt(H + 0.3)}) "
                  r"node[above, font=\small, align=center] {Viajes\\sin cubrir};")
    for tick in (0, 200, 400, 600, 800):
        ty = Y(tick)
        lines.append(f"\\draw[black!45] (0,{_fmt(ty)}) -- (-0.08,{_fmt(ty)});")
        lines.append(f"\\node[left, font=\\tiny, black!60] at (-0.12,{_fmt(ty)}) {{{tick}}};")
    for x_val, _ in puntos:
        tx = X(x_val)
        lines.append(f"\\draw[black!45] ({_fmt(tx)},0) -- ({_fmt(tx)},-0.08);")
        lines.append(f"\\node[below, font=\\tiny, black!60] at ({_fmt(tx)},-0.12) {{{x_val}}};")

    coords = " -- ".join(f"({_fmt(X(x))},{_fmt(Y(y))})" for x, y in puntos)
    lines.append(f"\\draw[{COLOR_A2}!80, thick] {coords};")
    for x_val, y_val in puntos:
        lines.append(f"\\fill[{COLOR_A2}!80] ({_fmt(X(x_val))},{_fmt(Y(y_val))}) circle (0.06);")
        anchor = "right" if x_val == 0 else "above"
        lx, ly_ = (X(x_val) + 0.2, Y(y_val)) if x_val == 0 else (X(x_val), Y(y_val) + 0.15)
        lines.append(
            f"\\node[{anchor}, font=\\small, black!70] at "
            f"({_fmt(lx)},{_fmt(ly_)}) {{{y_val}}};"
        )

    for (x0, y0), (x1, y1) in zip(puntos[:-1], puntos[1:]):
        delta = y1 - y0
        mx = (X(x0) + X(x1)) / 2
        my = (Y(y0) + Y(y1)) / 2
        lines.append(
            f"\\node[below, font=\\tiny, {COLOR_A1}!70!black, align=center] at "
            f"({_fmt(mx)},{_fmt(my - 0.35)}) {{${delta:+d}$}};"
        )

    lines.append(r"\end{tikzpicture}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 2. Tamaño del grafo |A| vs. número de viajes |N| (log-log)
# ---------------------------------------------------------------------------

def generar_grafo_escalabilidad() -> str:
    # Fuente: tab:arcos_grafo (líneas ~651-661 de cap-resultados.tex).
    puntos = [
        ("C4\\_mini\\_mini", 20, 187),
        ("C4\\_mini", 35, 364),
        ("C4", 50, 604),
        ("C6", 60, 825),
        ("C4\\_C6", 110, 2632),
        ("C1\\_C2", 848, 374664),
    ]

    W, H = 8.5, 6.0
    xmin, xmax = 1.2, 3.0
    ymin, ymax = 2.0, 5.7
    scale_x = W / (xmax - xmin)
    scale_y = H / (ymax - ymin)

    def X(n):
        return (math.log10(n) - xmin) * scale_x

    def Y(a):
        return (math.log10(a) - ymin) * scale_y

    lines: list[str] = []
    lines.append(r"\begin{tikzpicture}[x=1cm, y=1cm]")
    lines.append(f"\\draw[->, black!60, thick] (0,0) -- ({_fmt(W + 0.3)},0) "
                  r"node[right, font=\small] {$|N|$ (escala log)};")
    lines.append(f"\\draw[->, black!60, thick] (0,0) -- (0,{_fmt(H + 0.3)}) "
                  r"node[above, font=\small, align=center] {$|A|$\\(escala log)};")

    for n_tick in (20, 50, 100, 200, 500, 848):
        tx = X(n_tick)
        lines.append(f"\\draw[black!45] ({_fmt(tx)},0) -- ({_fmt(tx)},-0.08);")
        lines.append(f"\\node[below, font=\\tiny, black!60] at ({_fmt(tx)},-0.12) {{{n_tick}}};")
    for a_tick, lbl in ((100, "100"), (1000, "1k"), (10000, "10k"),
                        (100000, "100k"), (374664, "375k")):
        ty = Y(a_tick)
        lines.append(f"\\draw[black!45] (0,{_fmt(ty)}) -- (-0.08,{_fmt(ty)});")
        lines.append(f"\\node[left, font=\\tiny, black!60] at (-0.12,{_fmt(ty)}) {{{lbl}}};")

    coords = " -- ".join(f"({_fmt(X(n))},{_fmt(Y(a))})" for _lbl, n, a in puntos)
    lines.append(f"\\draw[{COLOR_A3}!75, thick] {coords};")
    offsets = [
        (0.05, 0.32), (-0.55, 0.30), (0.05, -0.42),
        (0.55, 0.15), (0.50, 0.35), (-0.60, 0.35),
    ]
    for (lbl, n, a), (dx, dy) in zip(puntos, offsets):
        x, y = X(n), Y(a)
        lines.append(f"\\fill[{COLOR_A3}!85] ({_fmt(x)},{_fmt(y)}) circle (0.06);")
        lines.append(
            f"\\node[font=\\tiny, black!65, align=center] at "
            f"({_fmt(x + dx)},{_fmt(y + dy)}) {{{lbl}}};"
        )

    lines.append(
        f"\\node[below, font=\\tiny, black!50] at ({_fmt(W / 2)},{_fmt(-0.55)}) "
        f"{{Nota: ambos ejes en escala logarítmica; el salto {{$187\\to374{{,}}664$}} "
        f"arcos son 3 órdenes de magnitud.}};"
    )
    lines.append(r"\end{tikzpicture}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 3. Gap B&C 2h vs. 5h por instancia
# ---------------------------------------------------------------------------

def generar_bc_2h_5h() -> str:
    # Fuente: tab:bc (líneas ~976-985 de cap-resultados.tex). C1_C2
    # omitida (gap ~100% en ambas corridas, no informativo).
    datos = [
        ("C4", 14.3, 12.6),
        ("C6", 48.8, 46.3),
        ("C4\\_C6", 30.2, 30.1),
    ]
    return _barras_agrupadas_2series(
        datos,
        serie1_color=f"{COLOR_A1}!50", serie1_label="B\\&C 2~h",
        serie2_color=f"{COLOR_A1}!90", serie2_label="B\\&C 5~h",
        ymax=55, y_label="Gap [\\%]",
    )


# ---------------------------------------------------------------------------
# 5. Gap B&C vs. NoRel-C vs. NoRel-D por instancia
# ---------------------------------------------------------------------------

def generar_norel_gap_comparativo() -> str:
    # Fuente: tab:norel_gap (líneas ~1053-1058 de cap-resultados.tex).
    datos = [
        ("C4", 14.3, 14.8, 14.5),
        ("C6", 48.8, 52.3, 50.9),
        ("C4\\_C6", 30.2, 29.7, 29.6),
    ]
    return _barras_agrupadas_3series(
        datos,
        colores=(f"{COLOR_A1}!80", f"{COLOR_A2}!80", f"{COLOR_A4}!80"),
        etiquetas=("B\\&C 2~h", "NoRel 90+30", "NoRel 240+60"),
        ymax=58, y_label="Gap [\\%]",
    )


def _barras_agrupadas_2series(
    datos: list[tuple[str, float, float]],
    serie1_color: str, serie1_label: str,
    serie2_color: str, serie2_label: str,
    ymax: float, y_label: str,
) -> str:
    group_w = 2.2
    bar_w = 0.65
    bar_gap = 0.08
    H = 5.0
    scale_y = H / ymax

    lines: list[str] = []
    lines.append(r"\begin{tikzpicture}[x=1cm, y=1cm]")
    lines.append(f"\\draw[->, black!60, thick] (0,0) -- (0,{_fmt(H + 0.3)}) "
                  f"node[above, font=\\small] {{{y_label}}};")
    for tick in range(0, int(ymax) + 1, 10):
        ty = tick * scale_y
        lines.append(f"\\draw[black!45] (0,{_fmt(ty)}) -- (-0.08,{_fmt(ty)});")
        lines.append(f"\\node[left, font=\\tiny, black!60] at (-0.12,{_fmt(ty)}) {{{tick}}};")

    for g, (nombre, v1, v2) in enumerate(datos):
        xg = g * group_w
        x1 = xg - bar_w - bar_gap / 2
        x2 = xg + bar_gap / 2
        h1, h2 = v1 * scale_y, v2 * scale_y
        lines.append(f"\\fill[{serie1_color}] ({_fmt(x1)},0) rectangle ({_fmt(x1 + bar_w)},{_fmt(h1)});")
        lines.append(f"\\node[above, font=\\tiny, black!70] at ({_fmt(x1 + bar_w / 2)},{_fmt(h1 + 0.1)}) {{{v1}}};")
        lines.append(f"\\fill[{serie2_color}] ({_fmt(x2)},0) rectangle ({_fmt(x2 + bar_w)},{_fmt(h2)});")
        lines.append(f"\\node[above, font=\\tiny, black!70] at ({_fmt(x2 + bar_w / 2)},{_fmt(h2 + 0.1)}) {{{v2}}};")
        lines.append(f"\\node[below, font=\\small, black!70] at ({_fmt(xg)},-0.15) {{{nombre}}};")

    ly = H + 0.7
    lines.append(
        f"\\node[draw=gray!45, fill=white, rounded corners=3pt, inner sep=4pt,\n"
        f"      anchor=south west, align=left, font=\\scriptsize] at (0,{_fmt(ly)}) {{%\n"
        f"  \\textcolor{{{serie1_color}}}{{\\rule[0.6ex]{{5mm}}{{2pt}}}}\\; {serie1_label} \\quad\n"
        f"  \\textcolor{{{serie2_color}}}{{\\rule[0.6ex]{{5mm}}{{2pt}}}}\\; {serie2_label}\n"
        f"}};"
    )
    lines.append(r"\end{tikzpicture}")
    return "\n".join(lines)


def _barras_agrupadas_3series(
    datos: list[tuple[str, float, float, float]],
    colores: tuple[str, str, str],
    etiquetas: tuple[str, str, str],
    ymax: float, y_label: str,
) -> str:
    group_w = 2.6
    bar_w = 0.55
    gap = 0.05
    H = 5.0
    scale_y = H / ymax
    c1, c2, c3 = colores
    l1, l2, l3 = etiquetas

    lines: list[str] = []
    lines.append(r"\begin{tikzpicture}[x=1cm, y=1cm]")
    lines.append(f"\\draw[->, black!60, thick] (0,0) -- (0,{_fmt(H + 0.3)}) "
                  f"node[above, font=\\small] {{{y_label}}};")
    for tick in range(0, int(ymax) + 1, 10):
        ty = tick * scale_y
        lines.append(f"\\draw[black!45] (0,{_fmt(ty)}) -- (-0.08,{_fmt(ty)});")
        lines.append(f"\\node[left, font=\\tiny, black!60] at (-0.12,{_fmt(ty)}) {{{tick}}};")

    for g, (nombre, v1, v2, v3) in enumerate(datos):
        xg = g * group_w
        x1 = xg - 1.5 * bar_w - gap
        x2 = xg - bar_w / 2
        x3 = xg + 0.5 * bar_w + gap
        for x, v, c in ((x1, v1, c1), (x2, v2, c2), (x3, v3, c3)):
            h = v * scale_y
            lines.append(f"\\fill[{c}] ({_fmt(x)},0) rectangle ({_fmt(x + bar_w)},{_fmt(h)});")
            lines.append(f"\\node[above, font=\\tiny, black!70] at ({_fmt(x + bar_w / 2)},{_fmt(h + 0.1)}) {{{v}}};")
        lines.append(f"\\node[below, font=\\small, black!70] at ({_fmt(xg)},-0.15) {{{nombre}}};")

    ly = H + 0.7
    lines.append(
        f"\\node[draw=gray!45, fill=white, rounded corners=3pt, inner sep=4pt,\n"
        f"      anchor=south west, align=left, font=\\scriptsize] at (0,{_fmt(ly)}) {{%\n"
        f"  \\textcolor{{{c1}}}{{\\rule[0.6ex]{{5mm}}{{2pt}}}}\\; {l1} \\quad\n"
        f"  \\textcolor{{{c2}}}{{\\rule[0.6ex]{{5mm}}{{2pt}}}}\\; {l2} \\quad\n"
        f"  \\textcolor{{{c3}}}{{\\rule[0.6ex]{{5mm}}{{2pt}}}}\\; {l3}\n"
        f"}};"
    )
    lines.append(r"\end{tikzpicture}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 4. Gap MIPFocus/Cuts por instancia (6 configuraciones x 3 instancias)
# ---------------------------------------------------------------------------

def generar_mipfocus_gap() -> str:
    # Fuente: tab:mipfocus (líneas ~840-849 de cap-resultados.tex).
    configs = ["mf0", "mf1", "mf2", "mf3", "cuts2", "cuts3"]
    c4 = [17.6, 32.4, 18.0, 14.3, 16.0, 15.8]
    c6 = [52.2, 54.8, 52.5, 48.8, 52.3, 50.5]
    c4c6 = [30.2, 33.4, 30.6, 30.2, 30.3, 30.5]

    group_w = 1.7
    bar_w = 0.42
    gap = 0.03
    H = 5.2
    ymax = 60
    scale_y = H / ymax
    colores = (COLOR_A1, COLOR_A2, COLOR_A3)

    lines: list[str] = []
    lines.append(r"\begin{tikzpicture}[x=1cm, y=1cm]")
    lines.append(f"\\draw[->, black!60, thick] (0,0) -- (0,{_fmt(H + 0.3)}) "
                  r"node[above, font=\small] {Gap [\%]};")
    for tick in range(0, ymax + 1, 10):
        ty = tick * scale_y
        lines.append(f"\\draw[black!45] (0,{_fmt(ty)}) -- (-0.08,{_fmt(ty)});")
        lines.append(f"\\node[left, font=\\tiny, black!60] at (-0.12,{_fmt(ty)}) {{{tick}}};")

    for g, cfg in enumerate(configs):
        xg = g * group_w
        vals = (c4[g], c6[g], c4c6[g])
        x0 = xg - 1.5 * bar_w - gap
        for k, (v, c) in enumerate(zip(vals, colores)):
            x = x0 + k * (bar_w + gap)
            h = v * scale_y
            lines.append(f"\\fill[{c}!80] ({_fmt(x)},0) rectangle ({_fmt(x + bar_w)},{_fmt(h)});")
        lines.append(f"\\node[below, font=\\small, black!70] at ({_fmt(xg)},-0.15) {{{cfg}}};")

    ly = H + 0.7
    lines.append(
        f"\\node[draw=gray!45, fill=white, rounded corners=3pt, inner sep=4pt,\n"
        f"      anchor=south west, align=left, font=\\scriptsize] at (0,{_fmt(ly)}) {{%\n"
        f"  \\textcolor{{{COLOR_A1}!80}}{{\\rule[0.6ex]{{5mm}}{{2pt}}}}\\; C4 \\quad\n"
        f"  \\textcolor{{{COLOR_A2}!80}}{{\\rule[0.6ex]{{5mm}}{{2pt}}}}\\; C6 \\quad\n"
        f"  \\textcolor{{{COLOR_A3}!80}}{{\\rule[0.6ex]{{5mm}}{{2pt}}}}\\; C4\\_C6\n"
        f"}};"
    )
    lines.append(r"\end{tikzpicture}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 6. Calibración de alpha: gap y cobertura
# ---------------------------------------------------------------------------

def generar_alpha_calibracion() -> str:
    # Fuente: tab:alpha (líneas ~698-707 de cap-resultados.tex).
    alphas = [1000, 5000, 10000, 50000]
    gaps = [5.5, 19.1, 16.1, 14.3]
    sin_cubrir = [30, 2, 0, 0]

    W, H = 7.5, 5.0
    xmin, xmax = 2.9, 4.8
    ymin, ymax = 0, 22
    scale_x = W / (xmax - xmin)
    scale_y = H / (ymax - ymin)

    def X(a):
        return (math.log10(a) - xmin) * scale_x

    def Y(v):
        return (v - ymin) * scale_y

    lines: list[str] = []
    lines.append(r"\begin{tikzpicture}[x=1cm, y=1cm]")
    lines.append(f"\\draw[->, black!60, thick] (0,0) -- ({_fmt(W + 0.3)},0) "
                  r"node[right, font=\small] {$\alpha$ (escala log)};")
    lines.append(f"\\draw[->, black!60, thick] (0,0) -- (0,{_fmt(H + 0.3)}) "
                  r"node[above, font=\small] {Gap [\%]};")
    for a in alphas:
        tx = X(a)
        lbl = f"{a // 1000}k" if a >= 1000 else str(a)
        lines.append(f"\\draw[black!45] ({_fmt(tx)},0) -- ({_fmt(tx)},-0.08);")
        lines.append(f"\\node[below, font=\\tiny, black!60] at ({_fmt(tx)},-0.12) {{{lbl}}};")
    for tick in (0, 5, 10, 15, 20):
        ty = Y(tick)
        lines.append(f"\\draw[black!45] (0,{_fmt(ty)}) -- (-0.08,{_fmt(ty)});")
        lines.append(f"\\node[left, font=\\tiny, black!60] at (-0.12,{_fmt(ty)}) {{{tick}}};")

    coords = " -- ".join(f"({_fmt(X(a))},{_fmt(Y(g))})" for a, g in zip(alphas, gaps))
    lines.append(f"\\draw[{COLOR_A2}!80, thick] {coords};")
    for i, (a, g, sc) in enumerate(zip(alphas, gaps, sin_cubrir)):
        x, y = X(a), Y(g)
        lines.append(f"\\fill[{COLOR_A2}!85] ({_fmt(x)},{_fmt(y)}) circle (0.06);")
        anchor = "below" if i == 0 else "above"
        ly_ = y - 0.55 if i == 0 else y + 0.2
        lines.append(
            f"\\node[{anchor}, font=\\tiny, black!70, align=center] at ({_fmt(x)},{_fmt(ly_)}) "
            f"{{gap${{=}}{g}\\%$\\\\sin cub.${{=}}{sc}$}};"
        )
    lines.append(r"\end{tikzpicture}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 7. Tiempo de cómputo por configuración en instancias mini (log-y)
# ---------------------------------------------------------------------------

def generar_mini_tiempos() -> str:
    # Fuente: tab:mini (líneas ~918-930 de cap-resultados.tex).
    configs = ["mf0", "mf1", "mf2", "mf3", "cuts2", "cuts3"]
    c4_mini = [46.9, 321.7, 63.6, 58.4, 94.7, 66.0]
    c4_mini_mini = [6.5, 10.5, 6.5, 14.5, 6.0, 9.3]

    group_w = 1.8
    bar_w = 0.55
    gap = 0.06
    H = 5.2
    ymin, ymax = 0.6, 2.6  # log10(4) .. log10(400)
    scale_y = H / (ymax - ymin)

    def Y(t):
        return (math.log10(t) - ymin) * scale_y

    lines: list[str] = []
    lines.append(r"\begin{tikzpicture}[x=1cm, y=1cm]")
    lines.append(f"\\draw[->, black!60, thick] (0,0) -- (0,{_fmt(H + 0.3)}) "
                  r"node[above, font=\small, align=center] {Tiempo [s]\\(escala log)};")
    for t_tick in (5, 10, 50, 100, 300):
        ty = Y(t_tick)
        lines.append(f"\\draw[black!45] (0,{_fmt(ty)}) -- (-0.08,{_fmt(ty)});")
        lines.append(f"\\node[left, font=\\tiny, black!60] at (-0.12,{_fmt(ty)}) {{{t_tick}}};")

    for g, cfg in enumerate(configs):
        xg = g * group_w
        x1 = xg - bar_w - gap / 2
        x2 = xg + gap / 2
        h1, h2 = Y(c4_mini[g]), Y(c4_mini_mini[g])
        lines.append(f"\\fill[{COLOR_A1}!80] ({_fmt(x1)},0) rectangle ({_fmt(x1 + bar_w)},{_fmt(h1)});")
        lines.append(f"\\node[above, font=\\tiny, black!70] at ({_fmt(x1 + bar_w / 2)},{_fmt(h1 + 0.1)}) {{{c4_mini[g]}}};")
        lines.append(f"\\fill[{COLOR_A4}!80] ({_fmt(x2)},0) rectangle ({_fmt(x2 + bar_w)},{_fmt(h2)});")
        lines.append(f"\\node[above, font=\\tiny, black!70] at ({_fmt(x2 + bar_w / 2)},{_fmt(h2 + 0.1)}) {{{c4_mini_mini[g]}}};")
        lines.append(f"\\node[below, font=\\small, black!70] at ({_fmt(xg)},-0.15) {{{cfg}}};")

    ly = H + 0.5
    lines.append(
        f"\\node[draw=gray!45, fill=white, rounded corners=3pt, inner sep=4pt,\n"
        f"      anchor=south west, align=left, font=\\scriptsize] at (1.6,{_fmt(ly)}) {{%\n"
        f"  \\textcolor{{{COLOR_A1}!80}}{{\\rule[0.6ex]{{5mm}}{{2pt}}}}\\; C4\\_mini (35~viajes) \\quad\n"
        f"  \\textcolor{{{COLOR_A4}!80}}{{\\rule[0.6ex]{{5mm}}{{2pt}}}}\\; C4\\_mini\\_mini (20~viajes)\n"
        f"}};"
    )
    lines.append(r"\end{tikzpicture}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    plots = {
        "norel_timeline.tex": generar_norel_timeline(),
        "grafo_escalabilidad.tex": generar_grafo_escalabilidad(),
        "bc_2h_5h.tex": generar_bc_2h_5h(),
        "mipfocus_gap.tex": generar_mipfocus_gap(),
        "norel_gap_comparativo.tex": generar_norel_gap_comparativo(),
        "alpha_calibracion.tex": generar_alpha_calibracion(),
        "mini_tiempos.tex": generar_mini_tiempos(),
    }
    for nombre, contenido in plots.items():
        destino = OUT_DIR / nombre
        destino.write_text(contenido, encoding="utf-8")
        print(f"Escrito: {destino}")


if __name__ == "__main__":
    main()
