from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


def fig_linea_tiempo(outdir: Path) -> Path:
    D1, D2, D3, D4 = 240, 480, 720, 960
    Delta2, Delta3 = 200, 60
    p1a, p1b, p2, p3a, p3b = 15, 15, 30, 10, 15
    # Longitudes laborales sin pre/pos operacional
    j1_ini = p1a
    j1_fin = D2 - p3a
    j2_ini = D2 + p1b - p3a
    j2_fin = D4 - p3b
    j1_len = j1_fin - j1_ini
    j2_len = j2_fin - j2_ini

    fig = plt.figure(figsize=(13.5, 6.8))
    gs = fig.add_gridspec(2, 2, height_ratios=[4.8, 1.6], width_ratios=[3.2, 1.4])
    ax = fig.add_subplot(gs[0, :])
    ax_tbl = fig.add_subplot(gs[1, 0])
    ax_params = fig.add_subplot(gs[1, 1])
    ax.set_xlim(0, 960)
    ax.set_ylim(0, 10)
    ax.set_yticks([])
    ax.set_xlabel("Tiempo acumulado [min]")
    ax.set_title("Linea de tiempo parametrica de jornada (Modelo v3)")

    def band(x0: float, x1: float, y: float, h: float, color: str, label: str):
        x0c = max(0, x0)
        x1c = min(960, x1)
        ax.add_patch(plt.Rectangle((x0c, y), x1c - x0c, h, color=color, alpha=0.28, ec="none", label=label))

    band(D1 - Delta2, D1 + Delta2, 6.4, 1.2, "#6baed6", "Ventana break (Delta2)")
    band(D3 - Delta2, D3 + Delta2, 6.4, 1.2, "#6baed6", None)
    band(D2 - Delta3, D2 + Delta3, 4.8, 1.2, "#fdae6b", "Ventana relevo (Delta3)")

    for x, txt in [(D1, "D1=240"), (D2, "D2=480"), (D3, "D3=720"), (D4, "D4=960")]:
        ax.axvline(x=x, color="#4d4d4d", lw=1.6, ls="--")
        ax.text(x, 8.7, txt, ha="center", va="bottom", fontsize=9, color="#303030")

    # Marcas temporales derivadas de parametros P (lineas verticales)
    p_marks = [
        (D1 - p2 / 2.0, "H1"),
        (D1 + p2 / 2.0, "H2"),
        (D2 - p3a, "H3"),
        (D2 + p1b - p3a, "H4"),
        (D3 - p2 / 2.0, "H5"),
        (D3 + p2 / 2.0, "H6"),
        (D4 - p3b, "H7"),
    ]
    for idx, (x, label) in enumerate(p_marks):
        ax.axvline(x=x, color="#7b3294", lw=1.2, ls=":", alpha=0.95)
        y = 9.35 if idx % 2 == 0 else 8.95
        ax.text(x, y, label, ha="center", va="bottom", fontsize=8, color="#7b3294")

    ax.text(D2, 9.6, "Corte jornada (a) -> (b)", ha="center", fontsize=9, color="#222")

    # Lineas horizontales de longitud de jornada laboral (sin pre/pos)
    ax.annotate(
        "",
        xy=(j1_fin, 3.8),
        xytext=(j1_ini, 3.8),
        arrowprops=dict(arrowstyle="<->", color="#2ca25f", lw=2.0),
    )
    ax.text(
        (j1_ini + j1_fin) / 2,
        4.05,
        f"Jornada (a) laboral = {j1_len:.0f} min",
        ha="center",
        fontsize=9,
        color="#1b7a46",
    )

    ax.annotate(
        "",
        xy=(j2_fin, 3.2),
        xytext=(j2_ini, 3.2),
        arrowprops=dict(arrowstyle="<->", color="#238b45", lw=2.0),
    )
    ax.text(
        (j2_ini + j2_fin) / 2,
        3.45,
        f"Jornada (b) laboral = {j2_len:.0f} min",
        ha="center",
        fontsize=9,
        color="#1b7a46",
    )

    # Parametros listados en panel inferior derecho
    param_lines = [
        f"P1^(a) = {p1a} min",
        f"P3^(a) = {p3a} min",
        f"P1^(b) = {p1b} min",
        f"P3^(b) = {p3b} min",
        f"P2 = {p2} min",
        f"Delta2 = {Delta2} min",
        f"Delta3 = {Delta3} min",
    ]
    ax_params.axis("off")
    ax_params.text(
        0.03,
        0.92,
        "Parametros",
        transform=ax_params.transAxes,
        fontsize=10,
        fontweight="bold",
        color="#2f4f2f",
        ha="left",
        va="top",
    )
    for idx, line in enumerate(param_lines):
        ax_params.text(
            0.03,
            0.84 - idx * 0.11,
            f"- {line}",
            transform=ax_params.transAxes,
            fontsize=9,
            color="#2f4f2f",
            ha="left",
            va="top",
        )

    handles, labels = ax.get_legend_handles_labels()
    unique = [(h, l) for h, l in zip(handles, labels) if l]
    if unique:
        p_line = plt.Line2D([0], [0], color="#7b3294", lw=1.2, ls=":", label="Marcas derivadas de P")
        ax.legend(
            [u[0] for u in unique] + [p_line],
            [u[1] for u in unique] + ["Marcas derivadas de P"],
            loc="upper left",
            fontsize=9,
            frameon=True,
        )

    ax.set_xticks(np.arange(0, 961, 120))
    ax.grid(axis="x", alpha=0.2)

    # Tabla inferior para evitar sobrecarga de etiquetas en el grafico principal
    ax_tbl.axis("off")
    headers = ["Marca", "Definicion", "Valor [min]"]
    rows = [
        ["H1", "D1 - P2/2", f"{D1 - p2/2:.0f}"],
        ["H2", "D1 + P2/2", f"{D1 + p2/2:.0f}"],
        ["H3", "D2 - P3(a)", f"{D2 - p3a:.0f}"],
        ["H4", "D2 + P1(b) - P3(a)", f"{D2 + p1b - p3a:.0f}"],
        ["H5", "D3 - P2/2", f"{D3 - p2/2:.0f}"],
        ["H6", "D3 + P2/2", f"{D3 + p2/2:.0f}"],
        ["H7", "D4 - P3(b)", f"{D4 - p3b:.0f}"],
    ]
    table = ax_tbl.table(cellText=rows, colLabels=headers, loc="center", cellLoc="center")
    table.auto_set_font_size(False)
    table.set_fontsize(9)
    table.scale(1, 1.2)
    out = outdir / "fig_parametros_v3_timeline.png"
    fig.tight_layout()
    fig.savefig(out, dpi=180)
    plt.close(fig)
    return out


def fig_pen_descanso(outdir: Path) -> Path:
    x = np.linspace(0, 60, 601)
    y = np.where(x <= 30, ((30 - x) ** 2) / 4.0, np.abs(30 - x))

    fig, ax = plt.subplots(figsize=(8.5, 4.8))
    ax.plot(x, y, color="#1f77b4", lw=2.2)
    ax.axvline(30, color="#666", ls="--", lw=1.2)
    ax.scatter([30], [0], color="#d62728", zorder=3)
    ax.set_title("Penalizacion de descanso en A2: penDescanso(x)")
    ax.set_xlabel("x = tau_ij [min]")
    ax.set_ylabel("Penalizacion")
    ax.grid(alpha=0.25)
    ax.text(1, max(y) * 0.86, r"$((30-x)^2)/4$ si $x\leq 30$", fontsize=9)
    ax.text(33, max(y) * 0.70, r"$|30-x|$ si $x>30$", fontsize=9)
    out = outdir / "fig_parametros_v3_pen_descanso.png"
    fig.tight_layout()
    fig.savefig(out, dpi=180)
    plt.close(fig)
    return out


def fig_pen_viajes(outdir: Path) -> Path:
    x = np.linspace(0, 20, 401)
    y = np.piecewise(
        x,
        [
            (0 <= x) & (x < 2),
            (2 <= x) & (x < 5),
            (5 <= x) & (x <= 10),
            (10 < x) & (x <= 13),
            x > 13,
        ],
        [
            lambda t: 45 - 15 * t,
            lambda t: 5 * (5 - t),
            0,
            lambda t: 5 * (t - 10),
            lambda t: 15 * t - 180,
        ],
    )

    fig, ax = plt.subplots(figsize=(9.2, 5.0))
    ax.plot(x, y, color="#2ca25f", lw=2.2)
    for b in [2, 5, 10, 13]:
        ax.axvline(b, color="#666", ls="--", lw=1.0, alpha=0.8)
    ax.scatter([2, 5, 10, 13], [15, 0, 0, 15], color="#d62728", zorder=3)
    ax.set_title("Penalizacion de viajes en A1: penViajes(x)")
    ax.set_xlabel("x = tau_ij [min]")
    ax.set_ylabel("Penalizacion")
    ax.set_xlim(0, 20)
    ax.set_ylim(bottom=0)
    ax.grid(alpha=0.25)
    ax.text(1.0, max(y) * 0.90, r"$45-15x$ si $0\leq x<2$", fontsize=9)
    ax.text(2.3, max(y) * 0.72, r"$5(5-x)$ si $2\leq x<5$", fontsize=9)
    ax.text(5.4, max(y) * 0.58, r"$0$ si $5\leq x\leq 10$", fontsize=9)
    ax.text(10.3, max(y) * 0.44, r"$5(x-10)$ si $10<x\leq 13$", fontsize=9)
    ax.text(14.0, max(y) * 0.30, r"$15x-180$ si $x>13$", fontsize=9)
    out = outdir / "fig_parametros_v3_pen_viajes.png"
    fig.tight_layout()
    fig.savefig(out, dpi=180)
    plt.close(fig)
    return out


def fig_pen_ventana_tramos_v4(outdir: Path) -> Path:
    # Valores ilustrativos de referencia para v4
    m1 = 15.0
    m2 = 20.0
    b1 = 1.0
    b2 = 3.0
    b3 = 6.0

    x_max = m1 + m2 + 40.0
    x = np.linspace(0, x_max, 1201)
    y = np.piecewise(
        x,
        [
            x <= m1,
            (x > m1) & (x <= m1 + m2),
            x > m1 + m2,
        ],
        [
            lambda t: b1 * t,
            lambda t: b1 * m1 + b2 * (t - m1),
            lambda t: b1 * m1 + b2 * m2 + b3 * (t - m1 - m2),
        ],
    )

    fig, ax = plt.subplots(figsize=(9.6, 5.2))
    ax.plot(x, y, color="#c0392b", lw=2.4, label="Penalizacion acumulada")

    x1 = m1
    x2 = m1 + m2
    y1 = b1 * m1
    y2 = b1 * m1 + b2 * m2

    ax.axvline(x1, color="#555", ls="--", lw=1.2)
    ax.axvline(x2, color="#555", ls="--", lw=1.2)
    ax.scatter([x1, x2], [y1, y2], color="#1f77b4", zorder=3)

    ax.text(m1 * 0.35, max(y) * 0.18, r"Zona 1: $\beta_{\omega}^{1}$", fontsize=9)
    ax.text(m1 + m2 * 0.2, max(y) * 0.34, r"Zona 2: $\beta_{\omega}^{2}$", fontsize=9)
    ax.text(x2 + 8, max(y) * 0.70, r"Zona 3: $\beta_{\omega}^{3}$", fontsize=9)

    ax.text(1, max(y) * 0.05, rf"$m_\omega^1={m1:.0f}$, $m_\omega^2={m2:.0f}$", fontsize=9)
    ax.text(1, max(y) * 0.11, rf"$\beta_\omega^1={b1:.0f}$, $\beta_\omega^2={b2:.0f}$, $\beta_\omega^3={b3:.0f}$", fontsize=9)

    ax.set_title("Penalizacion por zonas de violacion suave (v4)")
    ax.set_xlabel(r"Violacion total $\varepsilon_{i\omega}$")
    ax.set_ylabel("Penalizacion acumulada")
    ax.set_xlim(0, x_max)
    ax.set_ylim(bottom=0)
    ax.grid(alpha=0.25)
    ax.legend(loc="upper left", frameon=True, fontsize=9)

    out = outdir / "fig_parametros_v4_pen_ventana_tramos.png"
    fig.tight_layout()
    fig.savefig(out, dpi=180)
    plt.close(fig)
    return out


def fig_v4_logica_ri_didactica(outdir: Path) -> Path:
    # a_i := sum x_itk4 (retorno desde i), b_i := y_i1 (etapa 1)
    cases = [(0, 0), (0, 1), (1, 0), (1, 1)]

    fig, axes = plt.subplots(1, 2, figsize=(12.2, 5.2), sharex=True, sharey=True)
    titles = [
        "Panel A: Solo restriccion (17)",
        "Panel B: Restricciones (17)+(18)+(19)",
    ]

    for p, ax in enumerate(axes):
        ax.set_title(titles[p], fontsize=10)
        ax.set_xlim(-0.5, 1.5)
        ax.set_ylim(-0.5, 1.5)
        ax.set_xticks([0, 1])
        ax.set_yticks([0, 1])
        ax.set_xlabel(r"$a_i = \sum x_{it_k4}^k$")
        ax.set_ylabel(r"$b_i = y_{i1}$")
        ax.grid(alpha=0.25)

        for a, b in cases:
            if p == 0:
                # solo r >= a + b -1
                if a == 1 and b == 1:
                    txt = "r_i = 1"
                    color = "#2ca25f"
                else:
                    txt = "r_i in {0,1}"
                    color = "#fdae6b"
            else:
                # r <= a, r <= b, r >= a+b-1 -> r = a AND b
                if a == 1 and b == 1:
                    txt = "r_i = 1"
                    color = "#2ca25f"
                else:
                    txt = "r_i = 0"
                    color = "#9ecae1"

            ax.add_patch(plt.Rectangle((a - 0.45, b - 0.45), 0.9, 0.9, color=color, alpha=0.7, ec="#333"))
            ax.text(a, b, txt, ha="center", va="center", fontsize=9, color="#111")

    fig.suptitle("Control de tipo de jornada: necesidad de cotas superior e inferior para r_i", fontsize=12)
    fig.tight_layout(rect=[0, 0, 1, 0.95])
    out = outdir / "fig_v4_logica_ri_didactica.png"
    fig.savefig(out, dpi=180)
    plt.close(fig)
    return out


def fig_v4_logica_ri_matematica(outdir: Path) -> Path:
    fig, ax = plt.subplots(figsize=(10.0, 3.8))
    ax.axis("off")

    headers = [
        r"$a_i=\sum x_{it_k4}^k$",
        r"$b_i=y_{i1}$",
        r"Con (17): $r_i\geq a_i+b_i-1$",
        r"Con (17)+(18)+(19)",
    ]
    rows = [
        ["0", "0", r"$r_i\in\{0,1\}$", r"$r_i=0$"],
        ["0", "1", r"$r_i\in\{0,1\}$", r"$r_i=0$"],
        ["1", "0", r"$r_i\in\{0,1\}$", r"$r_i=0$"],
        ["1", "1", r"$r_i=1$", r"$r_i=1$"],
    ]

    table = ax.table(cellText=rows, colLabels=headers, loc="center", cellLoc="center")
    table.auto_set_font_size(False)
    table.set_fontsize(10)
    table.scale(1.2, 1.6)

    ax.set_title("Tabla de verdad de r_i como AND logico", fontsize=12, pad=12)
    out = outdir / "fig_v4_logica_ri_matematica.png"
    fig.tight_layout()
    fig.savefig(out, dpi=180)
    plt.close(fig)
    return out


def main() -> None:
    outdir = Path(__file__).resolve().parent.parent / "Modelo" / "fig_modelamiento"
    outdir.mkdir(parents=True, exist_ok=True)
    a = fig_linea_tiempo(outdir)
    b = fig_pen_descanso(outdir)
    c = fig_pen_viajes(outdir)
    d = fig_pen_ventana_tramos_v4(outdir)
    e = fig_v4_logica_ri_didactica(outdir)
    f = fig_v4_logica_ri_matematica(outdir)
    print(f"Generadas:\n- {a}\n- {b}\n- {c}\n- {d}\n- {e}\n- {f}")


if __name__ == "__main__":
    main()
