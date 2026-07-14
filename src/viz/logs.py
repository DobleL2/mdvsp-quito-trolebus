"""
visualizar_log_gurobi.py
------------------------
Genera los 8 gráficos del Bloque A (progreso del optimizador) a partir de los
logs de Gurobi de los experimentos norel_27000 y ws_norel27000.

Uso:
    python scripts/visualizar_log_gurobi.py

Salida:
    Modelo/fig_logs/A-01_convergencia_incumbente.png
    Modelo/fig_logs/A-02_velocidad_mejora.png
    Modelo/fig_logs/A-03_dist_tamano_mejora.png
    Modelo/fig_logs/A-04_tiempo_entre_incumbentes.png
    Modelo/fig_logs/A-05_progresion_bound.png
    Modelo/fig_logs/A-06_umbrales_calidad.png
    Modelo/fig_logs/A-07_incumbentes_por_ventana.png
    Modelo/fig_logs/A-08_fases_tiempo.png
"""

from __future__ import annotations
import re
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.ticker as ticker
from pathlib import Path

# ── Rutas ─────────────────────────────────────────────────────────────────────
RAIZ = Path(__file__).parent.parent
LOG_NOREL = RAIZ / "Modelo/experimentos/exp_c1_c2_v2_5h_norel_27000/run_20260510_083833/gurobi_run_0001.log"
LOG_WS    = RAIZ / "Modelo/experimentos/exp_c1_c2_v2_ws_norel27000/run_20260510_210127/gurobi_run_0001.log"
OUT_DIR   = RAIZ / "Modelo/fig_logs"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# ── Estilo global ─────────────────────────────────────────────────────────────
COLOR_NOREL  = "#2166AC"   # azul
COLOR_WS     = "#D6604D"   # rojo-naranja
COLOR_BOUND  = "#4DAC26"   # verde
ALPHA_FILL   = 0.12
LW           = 1.8
FS_TITLE     = 13
FS_LABEL     = 11
FS_TICK      = 10
DPI          = 150

plt.rcParams.update({
    "font.family": "sans-serif",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.35,
    "grid.linestyle": "--",
})


# ══════════════════════════════════════════════════════════════════════════════
# Parser de log
# ══════════════════════════════════════════════════════════════════════════════
def parsear_log(path: Path) -> dict:
    """
    Extrae de un log de Gurobi:
      - incumbentes: lista de (tiempo_interpolado, obj)
      - bounds:      lista de (tiempo, bound)
      - fases:       dict con duración de presolve / NoRel / B&B
    """
    raw_eventos: list[dict] = []          # eventos en orden de aparición
    presolve_end: float | None = None
    norel_end:   float | None = None
    total_time:  float | None = None
    mip_start_obj: float | None = None
    mip_start_time: float | None = None

    with open(path) as f:
        for linea in f:
            # User MIP start (warm start) — tiene tiempo explícito
            m = re.search(r'User MIP start produced solution with objective ([\d.]+) \(([\d.]+)s\)', linea)
            if m:
                mip_start_obj  = float(m.group(1))
                mip_start_time = float(m.group(2))
                raw_eventos.append({'tipo': 'incumbente', 'obj': mip_start_obj, 't': mip_start_time})
                continue

            # Presolve time
            m = re.search(r'^Presolve time:\s+([\d.]+)s', linea)
            if m:
                presolve_end = float(m.group(1))
                continue

            # Elapsed time del NoRel (tiene tiempo explícito + bound)
            m = re.search(r'Elapsed time for NoRel heuristic:\s+([\d.]+)s \(best bound\s+([\d.]+)\)', linea)
            if m:
                t = float(m.group(1))
                b = float(m.group(2))
                raw_eventos.append({'tipo': 'bound', 't': t, 'bound': b})
                continue

            # Incumbent SIN tiempo explícito
            m = re.search(r'Found heuristic solution: objective\s+([\d.]+)', linea)
            if m:
                raw_eventos.append({'tipo': 'incumbente_raw', 'obj': float(m.group(1))})
                continue

            # NoRel complete
            if 'NoRel heuristic complete' in linea:
                # El último bound registrado es el tiempo de fin del NoRel
                last_bound = next((e for e in reversed(raw_eventos) if e['tipo'] == 'bound'), None)
                norel_end = last_bound['t'] if last_bound else None
                continue

            # Tiempo total
            m = re.search(r'Explored \d+ nodes.*in\s+([\d.]+) seconds', linea)
            if m:
                total_time = float(m.group(1))
                continue

    # ── Interpolación de tiempos para incumbentes sin timestamp ────────────────
    # Estrategia: segmentar entre eventos con tiempo conocido (bound / mip_start)
    # y distribuir linealmente los 'incumbente_raw' en cada segmento.

    # Primero construir la lista de eventos con t conocido como anclas
    anclas = [(e['t'], e.get('bound')) for e in raw_eventos if e['tipo'] == 'bound']
    if mip_start_time:
        anclas = [(mip_start_time, None)] + anclas
    else:
        anclas = [(0.0, None)] + anclas

    incumbentes_finales: list[tuple[float, float]] = []
    # Incumbente del MIP start ya tiene tiempo exacto
    for e in raw_eventos:
        if e['tipo'] == 'incumbente' and 't' in e:
            incumbentes_finales.append((e['t'], e['obj']))

    # Recorrer segmentos entre anclas para interpolar raw incumbentes
    t_anclas = [a[0] for a in anclas]
    # Construir índice de posición de cada evento en la lista raw
    i_ancla = 0
    segmento_raw: list[float] = []

    for ev in raw_eventos:
        if ev['tipo'] == 'bound':
            # Cerrar segmento: distribuir raw incumbentes entre ancla anterior y esta
            t_inicio = t_anclas[i_ancla]
            t_fin    = ev['t']
            n = len(segmento_raw)
            for k, obj in enumerate(segmento_raw):
                t_interp = t_inicio + (k + 1) / (n + 1) * (t_fin - t_inicio)
                incumbentes_finales.append((t_interp, obj))
            segmento_raw = []
            i_ancla += 1

        elif ev['tipo'] == 'incumbente_raw':
            segmento_raw.append(ev['obj'])

    # Segmento final (después del último bound)
    if segmento_raw:
        t_inicio = t_anclas[i_ancla] if i_ancla < len(t_anclas) else (norel_end or 27000)
        t_fin    = norel_end or total_time or 30600
        n = len(segmento_raw)
        for k, obj in enumerate(segmento_raw):
            t_interp = t_inicio + (k + 1) / (n + 1) * (t_fin - t_inicio)
            incumbentes_finales.append((t_interp, obj))

    incumbentes_finales.sort(key=lambda x: x[0])

    bounds_finales = [(e['t'], e['bound']) for e in raw_eventos if e['tipo'] == 'bound']

    return {
        'incumbentes': incumbentes_finales,        # [(t, obj), ...]
        'bounds': bounds_finales,                  # [(t, bound), ...]
        'presolve_end': presolve_end or 0.0,
        'norel_end': norel_end or 27000.0,
        'total_time': total_time or 30600.0,
        'mip_start_obj': mip_start_obj,
    }


# ══════════════════════════════════════════════════════════════════════════════
# Utilidades
# ══════════════════════════════════════════════════════════════════════════════
def formato_tiempo(s: float) -> str:
    h = int(s // 3600)
    m = int((s % 3600) // 60)
    return f"{h}h {m:02d}m" if h else f"{m}m"


def escala_minutos(ax, eje: str = 'x') -> None:
    """Convierte segundos a minutos en el eje indicado."""
    if eje == 'x':
        ax.xaxis.set_major_formatter(ticker.FuncFormatter(lambda v, _: f"{int(v/60)}m"))
    else:
        ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda v, _: f"{int(v/60)}m"))


def guardar(fig: plt.Figure, nombre: str) -> None:
    ruta = OUT_DIR / nombre
    fig.savefig(ruta, dpi=DPI, bbox_inches='tight')
    plt.close(fig)
    print(f"  Guardado: {ruta.name}")


# ══════════════════════════════════════════════════════════════════════════════
# Cargar datos
# ══════════════════════════════════════════════════════════════════════════════
print("Parseando logs...")
datos_norel = parsear_log(LOG_NOREL)
datos_ws    = parsear_log(LOG_WS)

t_norel,  obj_norel  = zip(*datos_norel['incumbentes'])
t_ws,     obj_ws     = zip(*datos_ws['incumbentes'])
tb_norel, b_norel    = zip(*datos_norel['bounds'])
tb_ws,    b_ws       = zip(*datos_ws['bounds'])

t_norel  = np.array(t_norel);   obj_norel = np.array(obj_norel)
t_ws     = np.array(t_ws);      obj_ws    = np.array(obj_ws)
tb_norel = np.array(tb_norel);  b_norel   = np.array(b_norel)
tb_ws    = np.array(tb_ws);     b_ws      = np.array(b_ws)

T_TOTAL = 30_600.0

# ══════════════════════════════════════════════════════════════════════════════
# A-01 · Convergencia del incumbente en el tiempo
# ══════════════════════════════════════════════════════════════════════════════
print("\nGenerando gráficos...")

fig, ax = plt.subplots(figsize=(11, 5))

ax.step(t_norel, obj_norel / 1e3, where='post', color=COLOR_NOREL, lw=LW,
        label='norel_27000  (inicio: 8 480k → final: 313.6k)')
ax.step(t_ws,    obj_ws    / 1e3, where='post', color=COLOR_WS,    lw=LW,
        label='ws_norel27000 (inicio: 313.5k → final: 258.7k)')

# Líneas verticales de fases
for t_fase, label, ls in [
    (datos_norel['presolve_end'], 'Fin presolve (norel)', ':'),
    (datos_norel['norel_end'],    'Fin NoRel (norel)',    '--'),
    (datos_ws['presolve_end'],    'Fin presolve (ws)',    ':'),
    (datos_ws['norel_end'],       'Fin NoRel (ws)',       '--'),
]:
    ax.axvline(t_fase, color='gray', lw=0.8, ls=ls, alpha=0.6)

# Anotaciones de valores finales
ax.annotate(f"313.6k", xy=(T_TOTAL, obj_norel[-1]/1e3), xytext=(T_TOTAL - 3200, obj_norel[-1]/1e3 + 8),
            fontsize=9, color=COLOR_NOREL,
            arrowprops=dict(arrowstyle='->', color=COLOR_NOREL, lw=0.8))
ax.annotate(f"258.7k", xy=(T_TOTAL, obj_ws[-1]/1e3), xytext=(T_TOTAL - 3200, obj_ws[-1]/1e3 - 18),
            fontsize=9, color=COLOR_WS,
            arrowprops=dict(arrowstyle='->', color=COLOR_WS, lw=0.8))

ax.set_yscale('log')
ax.set_xlabel("Tiempo de CPU (segundos)", fontsize=FS_LABEL)
ax.set_ylabel("Mejor incumbente (×1 000)", fontsize=FS_LABEL)
ax.set_title("A-01 · Convergencia del incumbente", fontsize=FS_TITLE, fontweight='bold')
ax.legend(fontsize=9, loc='upper right')
ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda v, _: f"{v:.0f}k"))
ax.set_xlim(0, T_TOTAL)
fig.tight_layout()
guardar(fig, "A-01_convergencia_incumbente.png")


# ══════════════════════════════════════════════════════════════════════════════
# A-02 · Velocidad instantánea de mejora del incumbente
# ══════════════════════════════════════════════════════════════════════════════
def velocidad_mejora(t_arr, obj_arr, ventana=5):
    """Derivada discreta suavizada con rolling average."""
    deltas_t   = np.diff(t_arr)
    deltas_obj = np.diff(obj_arr)            # negativo = mejora
    deltas_t   = np.where(deltas_t < 0.1, 0.1, deltas_t)
    velocidad  = -deltas_obj / deltas_t      # positivo = mejora
    # Suavizado por rolling average
    kernel = np.ones(ventana) / ventana
    vel_suave = np.convolve(velocidad, kernel, mode='same')
    t_mid  = (t_arr[:-1] + t_arr[1:]) / 2
    return t_mid, vel_suave

fig, axes = plt.subplots(2, 1, figsize=(11, 6), sharex=True)

for ax, (t_arr, obj_arr), color, nombre in [
    (axes[0], (t_norel, obj_norel), COLOR_NOREL, 'norel_27000'),
    (axes[1], (t_ws,    obj_ws),    COLOR_WS,    'ws_norel27000'),
]:
    t_mid, vel = velocidad_mejora(t_arr, obj_arr, ventana=7)
    ax.fill_between(t_mid, 0, vel, where=vel > 0, color=color, alpha=0.4)
    ax.plot(t_mid, vel, color=color, lw=1.2, label=nombre)
    ax.axvline(datos_norel['norel_end'] if nombre == 'norel_27000' else datos_ws['norel_end'],
               color='gray', lw=0.8, ls='--', alpha=0.7, label='Fin NoRel')
    ax.set_ylabel("−ΔObj/Δt  (unid/s)", fontsize=FS_LABEL - 1)
    ax.set_yscale('symlog', linthresh=1)
    ax.legend(fontsize=9, loc='upper right')
    ax.set_ylim(bottom=0)

axes[1].set_xlabel("Tiempo de CPU (segundos)", fontsize=FS_LABEL)
fig.suptitle("A-02 · Velocidad instantánea de mejora del incumbente", fontsize=FS_TITLE, fontweight='bold')
fig.tight_layout()
guardar(fig, "A-02_velocidad_mejora.png")


# ══════════════════════════════════════════════════════════════════════════════
# A-03 · Distribución del tamaño de cada mejora
# ══════════════════════════════════════════════════════════════════════════════
def saltos_mejora(obj_arr):
    saltos = -np.diff(obj_arr)           # positivo = mejora
    return saltos[saltos > 0]            # filtrar empates o retrocesos

saltos_norel = saltos_mejora(obj_norel)
saltos_ws    = saltos_mejora(obj_ws)

fig, axes = plt.subplots(1, 2, figsize=(12, 5), sharey=False)

bins = np.logspace(0, 6, 40)

for ax, saltos, color, nombre, total in [
    (axes[0], saltos_norel, COLOR_NOREL, 'norel_27000',  len(saltos_norel)),
    (axes[1], saltos_ws,    COLOR_WS,    'ws_norel27000', len(saltos_ws)),
]:
    ax.hist(saltos, bins=bins, color=color, alpha=0.75, edgecolor='white', linewidth=0.4)
    ax.set_xscale('log')
    ax.set_xlabel("Magnitud de la mejora (unidades obj)", fontsize=FS_LABEL)
    ax.set_ylabel("Frecuencia", fontsize=FS_LABEL)
    ax.set_title(f"{nombre}\n(n={total} mejoras)", fontsize=FS_LABEL, fontweight='bold', color=color)

    # Percentiles
    for pct, ls in [(50, '--'), (90, ':')]:
        v = np.percentile(saltos, pct)
        ax.axvline(v, color='black', lw=1, ls=ls,
                   label=f'p{pct}: {v:,.0f}')
    ax.legend(fontsize=8)

fig.suptitle("A-03 · Distribución del tamaño de cada mejora del incumbente", fontsize=FS_TITLE, fontweight='bold')
fig.tight_layout()
guardar(fig, "A-03_dist_tamano_mejora.png")


# ══════════════════════════════════════════════════════════════════════════════
# A-04 · Tiempo entre incumbentes consecutivos
# ══════════════════════════════════════════════════════════════════════════════
dt_norel = np.diff(t_norel)
dt_ws    = np.diff(t_ws)

fig, axes = plt.subplots(1, 2, figsize=(12, 5), sharey=False)

bins_t = np.logspace(-1, 4, 40)

for ax, dt, color, nombre in [
    (axes[0], dt_norel, COLOR_NOREL, 'norel_27000'),
    (axes[1], dt_ws,    COLOR_WS,    'ws_norel27000'),
]:
    ax.hist(dt, bins=bins_t, color=color, alpha=0.75, edgecolor='white', linewidth=0.4)
    ax.set_xscale('log')
    ax.set_xlabel("Intervalo entre incumbentes (s)", fontsize=FS_LABEL)
    ax.set_ylabel("Frecuencia", fontsize=FS_LABEL)
    mediana = np.median(dt)
    media   = np.mean(dt)
    ax.axvline(mediana, color='black', lw=1.2, ls='--', label=f'Mediana: {mediana:.0f}s')
    ax.axvline(media,   color='black', lw=1.2, ls=':',  label=f'Media:   {media:.0f}s')
    ax.legend(fontsize=8)
    ax.set_title(f"{nombre}", fontsize=FS_LABEL, fontweight='bold', color=color)

fig.suptitle("A-04 · Tiempo entre incumbentes consecutivos", fontsize=FS_TITLE, fontweight='bold')
fig.tight_layout()
guardar(fig, "A-04_tiempo_entre_incumbentes.png")


# ══════════════════════════════════════════════════════════════════════════════
# A-05 · Progresión del best bound vs incumbente
# ══════════════════════════════════════════════════════════════════════════════
fig, axes = plt.subplots(1, 2, figsize=(13, 5), sharey=False)

for ax, (t_inc, obj_inc), (tb, bnd), color, nombre in [
    (axes[0], (t_norel, obj_norel), (tb_norel, b_norel), COLOR_NOREL, 'norel_27000'),
    (axes[1], (t_ws,    obj_ws),    (tb_ws,    b_ws),    COLOR_WS,    'ws_norel27000'),
]:
    # Incumbente (eje Y izquierdo, escala log)
    ax.step(t_inc, obj_inc / 1e3, where='post', color=color, lw=LW, label='Incumbente (UB)')
    ax.fill_between(t_inc, obj_inc / 1e3, bnd[-1] / 1e3,
                    step='post', color=color, alpha=ALPHA_FILL, label='Gap activo')

    # Bound (mismo eje, escala log — se verá muy abajo)
    ax.step(tb, np.array(bnd) / 1e3, where='post', color=COLOR_BOUND, lw=LW,
            ls='--', label='Best bound (LB)')

    ax.set_yscale('log')
    ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda v, _: f"{v:.1f}k"))
    ax.set_xlabel("Tiempo de CPU (s)", fontsize=FS_LABEL)
    ax.set_ylabel("Valor (×1 000)", fontsize=FS_LABEL)
    ax.set_title(f"{nombre}", fontsize=FS_LABEL, fontweight='bold', color=color)
    ax.legend(fontsize=8, loc='upper right')

    # Anotación brecha final
    gap_pct = (obj_inc[-1] - bnd[-1]) / abs(obj_inc[-1]) * 100
    ax.annotate(f"Gap final\n{gap_pct:.1f}%",
                xy=(t_inc[-1], (obj_inc[-1] * bnd[-1]) ** 0.5 / 1e3),
                fontsize=9, ha='right', color='dimgray')

fig.suptitle("A-05 · Progresión del best bound (LB) vs incumbente (UB)", fontsize=FS_TITLE, fontweight='bold')
fig.tight_layout()
guardar(fig, "A-05_progresion_bound.png")


# ══════════════════════════════════════════════════════════════════════════════
# A-06 · Tiempo para alcanzar umbrales de calidad
# ══════════════════════════════════════════════════════════════════════════════
UMBRALES = [8_000_000, 500_000, 400_000, 350_000, 320_000, 310_000, 290_000,
            280_000, 270_000, 265_000, 260_000, 259_000]
ETIQUETAS = ["8M", "500k", "400k", "350k", "320k", "310k", "290k",
             "280k", "270k", "265k", "260k", "259k"]

def tiempo_para_umbral(t_arr, obj_arr, umbral):
    """Primer tiempo en que obj <= umbral. None si no se alcanza."""
    idx = np.where(obj_arr <= umbral)[0]
    return t_arr[idx[0]] if len(idx) > 0 else None

fig, ax = plt.subplots(figsize=(12, 5))

y_pos = np.arange(len(UMBRALES))
bar_w = 0.35

tiempos_norel = [tiempo_para_umbral(t_norel, obj_norel, u) for u in UMBRALES]
tiempos_ws    = [tiempo_para_umbral(t_ws,    obj_ws,    u) for u in UMBRALES]

for i, (tn, tw, etiq) in enumerate(zip(tiempos_norel, tiempos_ws, ETIQUETAS)):
    if tn is not None:
        ax.barh(y_pos[i] + bar_w/2, tn, bar_w, color=COLOR_NOREL, alpha=0.8)
        ax.text(tn + 200, y_pos[i] + bar_w/2, f"{tn/60:.0f}m", va='center', fontsize=8.5, color=COLOR_NOREL)
    else:
        ax.barh(y_pos[i] + bar_w/2, T_TOTAL, bar_w, color=COLOR_NOREL, alpha=0.25,
                hatch='//', label='No alcanzado' if i == 0 else '')
        ax.text(T_TOTAL * 0.5, y_pos[i] + bar_w/2, "no alcanzado", va='center',
                ha='center', fontsize=8, color=COLOR_NOREL, style='italic')

    if tw is not None:
        ax.barh(y_pos[i] - bar_w/2, tw, bar_w, color=COLOR_WS, alpha=0.8)
        ax.text(tw + 200, y_pos[i] - bar_w/2, f"{tw/60:.0f}m", va='center', fontsize=8.5, color=COLOR_WS)
    else:
        ax.barh(y_pos[i] - bar_w/2, T_TOTAL, bar_w, color=COLOR_WS, alpha=0.25,
                hatch='//')
        ax.text(T_TOTAL * 0.5, y_pos[i] - bar_w/2, "no alcanzado", va='center',
                ha='center', fontsize=8, color=COLOR_WS, style='italic')

ax.set_yticks(y_pos)
ax.set_yticklabels(ETIQUETAS, fontsize=FS_TICK)
ax.set_xlabel("Tiempo para alcanzar el umbral (segundos)", fontsize=FS_LABEL)
ax.set_xlim(0, T_TOTAL * 1.05)
ax.set_title("A-06 · Tiempo para alcanzar umbrales de calidad del incumbente", fontsize=FS_TITLE, fontweight='bold')

patch_n = mpatches.Patch(color=COLOR_NOREL, alpha=0.8, label='norel_27000')
patch_w = mpatches.Patch(color=COLOR_WS,    alpha=0.8, label='ws_norel27000')
ax.legend(handles=[patch_n, patch_w], fontsize=9, loc='lower right')
ax.axvline(T_TOTAL, color='black', lw=0.8, ls=':', alpha=0.5)
fig.tight_layout()
guardar(fig, "A-06_umbrales_calidad.png")


# ══════════════════════════════════════════════════════════════════════════════
# A-07 · Incumbentes encontrados por ventana de tiempo
# ══════════════════════════════════════════════════════════════════════════════
VENTANA = 1_000   # segundos

bordes = np.arange(0, T_TOTAL + VENTANA, VENTANA)
centros = (bordes[:-1] + bordes[1:]) / 2

conteo_norel, _ = np.histogram(t_norel, bins=bordes)
conteo_ws,    _ = np.histogram(t_ws,    bins=bordes)

fig, ax = plt.subplots(figsize=(13, 5))

bar_w = VENTANA * 0.42
ax.bar(centros - bar_w/2, conteo_norel, bar_w, color=COLOR_NOREL, alpha=0.8, label='norel_27000')
ax.bar(centros + bar_w/2, conteo_ws,    bar_w, color=COLOR_WS,    alpha=0.8, label='ws_norel27000')

# Línea de fin de NoRel
ax.axvline(datos_norel['norel_end'], color=COLOR_NOREL, lw=1.2, ls='--', alpha=0.6)
ax.axvline(datos_ws['norel_end'],    color=COLOR_WS,    lw=1.2, ls='--', alpha=0.6)
ax.text(datos_norel['norel_end'] + 100, ax.get_ylim()[1] * 0.95,
        'Fin NoRel\nnorel', fontsize=7.5, color=COLOR_NOREL, va='top')
ax.text(datos_ws['norel_end']    + 100, ax.get_ylim()[1] * 0.80,
        'Fin NoRel\nws', fontsize=7.5, color=COLOR_WS, va='top')

ax.set_xlabel("Tiempo de CPU (segundos)", fontsize=FS_LABEL)
ax.set_ylabel(f"Incumbentes en ventana de {VENTANA}s", fontsize=FS_LABEL)
ax.set_title("A-07 · Incumbentes encontrados por ventana temporal", fontsize=FS_TITLE, fontweight='bold')
ax.legend(fontsize=9)
ax.set_xlim(0, T_TOTAL)
fig.tight_layout()
guardar(fig, "A-07_incumbentes_por_ventana.png")


# ══════════════════════════════════════════════════════════════════════════════
# A-08 · Retrato de fases de tiempo
# ══════════════════════════════════════════════════════════════════════════════
fig, axes = plt.subplots(2, 1, figsize=(13, 4), sharex=True)

COLORES_FASE = {
    'User MIP start': '#B2DF8A',
    'Presolve':       '#A6CEE3',
    'NoRel':          '#1F78B4',
    'B&B':            '#FB9A99',
}

for ax, datos, color_exp, nombre, inc_data in [
    (axes[0], datos_norel, COLOR_NOREL, 'norel_27000', (t_norel, obj_norel)),
    (axes[1], datos_ws,    COLOR_WS,    'ws_norel27000', (t_ws, obj_ws)),
]:
    # Fases como barras horizontales
    fases = []
    if datos['mip_start_obj'] is not None:
        fases.append(('User MIP start', 0, datos['presolve_end']))
        fases.append(('Presolve', datos['presolve_end'], datos['presolve_end']))
    else:
        fases.append(('Presolve', 0, datos['presolve_end']))

    fases.append(('NoRel', datos['presolve_end'], datos['norel_end']))
    fases.append(('B&B',   datos['norel_end'],    datos['total_time']))

    for nombre_fase, t_ini, t_fin in fases:
        dur = t_fin - t_ini
        ax.barh(0, dur, left=t_ini, height=0.5,
                color=COLORES_FASE[nombre_fase], edgecolor='white', lw=0.5)
        if dur > 800:
            ax.text(t_ini + dur / 2, 0,
                    f"{nombre_fase}\n{formato_tiempo(dur)}",
                    ha='center', va='center', fontsize=8.5, fontweight='bold')

    # Incumbentes como puntos sobre la barra
    t_inc_arr, obj_inc_arr = inc_data
    ax2 = ax.twinx()
    ax2.step(t_inc_arr, obj_inc_arr / 1e3, where='post',
             color=color_exp, lw=1.5, alpha=0.85)
    ax2.set_yscale('log')
    ax2.set_ylabel("Incumb. (k)", fontsize=8, color=color_exp)
    ax2.yaxis.set_major_formatter(ticker.FuncFormatter(lambda v, _: f"{v:.0f}k"))
    ax2.tick_params(axis='y', labelcolor=color_exp, labelsize=7)

    ax.set_yticks([])
    ax.set_ylabel(nombre, fontsize=FS_LABEL - 1, color=color_exp, fontweight='bold')
    ax.set_xlim(0, T_TOTAL)

axes[1].set_xlabel("Tiempo de CPU (segundos)", fontsize=FS_LABEL)

# Leyenda de fases
parches = [mpatches.Patch(color=c, label=n) for n, c in COLORES_FASE.items()]
axes[0].legend(handles=parches, fontsize=8, loc='upper right', ncol=4)

fig.suptitle("A-08 · Fases de tiempo y evolución del incumbente", fontsize=FS_TITLE, fontweight='bold')
fig.tight_layout()
guardar(fig, "A-08_fases_tiempo.png")

print(f"\nListo. Figuras guardadas en: {OUT_DIR}")
