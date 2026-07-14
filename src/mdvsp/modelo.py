"""
resolver_modelo_v4.py
---------------------
Implementacion del MILP MD-VSP con pausas laborales (modelo_v4.tex) usando Gurobi.

Formulacion implementada:
  - Variables: x, z, T, P, y, eps, r
  - Restricciones: base v2 con extensiones v4
  - Tipos de arco: A_0, A_1, A_2, A_3, A_4
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
import csv
from datetime import datetime

import gurobipy as gp
from gurobipy import GRB


from mdvsp.instancia import EstructuraRuta, Instancia, leer_instancia
from mdvsp.grafo import ParametrosGrafo, construir_grafo, nodo_fuente, nodo_sumidero
from mdvsp.constantes import STATUS_OPTIMO, STATUS_SUBOPTIMO, STATUS_LIMITE, STATUS_INTERRUMPIDO, STATUS_INFACTIBLE
from mdvsp.warm_start import cargar_warm_start, inyectar_warm_start


@dataclass
class ParametrosSolver:
    alpha: float = 1000.0
    beta_h1: tuple[float, ...] = (10.0, 10.0, 10.0, 10.0, 10.0, 10.0, 10.0, 10.0, 10.0)
    beta_h2: tuple[float, ...] = (20.0, 20.0, 20.0, 20.0, 20.0, 20.0, 20.0, 20.0, 20.0)
    beta_h3: tuple[float, ...] = (40.0, 40.0, 40.0, 40.0, 40.0, 40.0, 40.0, 40.0, 40.0)
    m_h1: tuple[float, ...] = (15.0, 15.0, 15.0, 15.0, 15.0, 15.0, 15.0, 15.0, 15.0)
    m_h2: tuple[float, ...] = (20.0, 20.0, 20.0, 20.0, 20.0, 20.0, 20.0, 20.0, 20.0)
    m_h3: tuple[float, ...] = (60.0, 60.0, 60.0, 60.0, 60.0, 60.0, 60.0, 60.0, 60.0)
    f_k: float = 100.0
    Delta_2: float = 200.0
    Delta_3: float = 60.0
    P1a: float = 15.0
    P1b: float = 15.0
    P2: float = 30.0
    P3a: float = 10.0
    P3b: float = 15.0
    D1j: float = -1.0
    D2j: float = -1.0
    max_jornadas_cortas: int = 2
    time_limit: float = 300.0
    mip_gap: float = 1e-4
    threads: int = 0
    verbose: bool = False
    mip_focus: int = 1
    heuristics: float = 0.2
    presolve: int = -1
    cuts: int = -1
    norel_heur_time: float = 0.0
    grafo_output_path: str = ""
    log_level: str = "info"  # minimal | info | debug
    gurobi_log_file: str = ""
    gurobi_console: bool = True
    warm_start_rutas_csv: str = ""
    warm_start_variables_csv: str = ""
    n_iter_relajacion: int = 0      # 0 = deshabilitado (o cap de seguridad si iterar_hasta_infactible=True)
    umbral_fijacion: float = 1.0    # fijar x[a] si val_LP >= umbral (modo umbral)
    k_fijacion: int = 0             # >0 = fijar los K mayores por iteración (modo top-K)
    iterar_hasta_infactible: bool = False  # True = iterar hasta que LP sea infactible; n_iter_relajacion actúa como cap (0=sin cap)
    relax_log_file: str = ""        # ruta al archivo de log de iteraciones LP (vacío = solo stdout)
    fix_iter_hard_injection: bool = True    # True = fijar LB=UB=1 en el MIP (en lugar de Start)
    fix_iter_rollback_lifo: bool = True     # True = rollback LIFO variable a variable si hay infactibilidad
    fix_iter_rollback_check_time: float = 30.0  # segundos por intento de factibilidad durante rollback
    seed: int = 0                              # semilla aleatoria de Gurobi (0 = default)


@dataclass
class Resultado:
    status: int
    status_str: str
    obj_value: Optional[float]
    obj_bound: Optional[float]
    gap: Optional[float]
    n_vehiculos: dict[int, int]
    viajes_sin_cubrir: list[int]
    rutas: list[list]
    tiempo_cpu: float
    etapa_por_viaje: dict[int, int]
    tiempo_por_viaje: dict[int, float]
    # Variables adicionales del modelo (todos los viajes)
    viajes: list[int]                      # lista completa de IDs de viajes (N)
    y_por_viaje: dict[int, list[float]]    # {i: [y_0, y_1, y_2, y_3]}
    eps_por_viaje: dict[int, list[float]]  # {i: [eps_w0_h1, ..., eps_w8_h3]} (27 valores)
    r_por_viaje: dict[int, float]          # {i: r_i}
    num_vars: int = 0
    num_constrs: int = 0
    num_nodes: int = 0
    lp_root_bound: Optional[float] = None

    def resumen(self) -> str:
        lineas = [
            "=" * 57,
            "  RESULTADO DE OPTIMIZACION (v4)",
            "=" * 57,
            f"  Estado            : {self.status_str}",
            f"  Valor objetivo    : {self.obj_value:.4f}" if self.obj_value is not None else "  Valor objetivo    : N/A",
            f"  Cota inferior     : {self.obj_bound:.4f}" if self.obj_bound is not None else "  Cota inferior     : N/A",
            f"  Gap MIP           : {100*self.gap:.4f}%" if self.gap is not None else "  Gap MIP           : N/A",
            f"  Tiempo CPU        : {self.tiempo_cpu:.2f} s",
            "-" * 57,
            f"  Viajes sin cubrir : {len(self.viajes_sin_cubrir)}"
            + (f" -> {self.viajes_sin_cubrir}" if self.viajes_sin_cubrir else " (todos cubiertos)"),
            "-" * 57,
            "  Vehiculos por deposito:",
        ]
        total = 0
        for k, cnt in sorted(self.n_vehiculos.items()):
            lineas.append(f"    Deposito {k}: {cnt} vehiculos")
            total += cnt
        lineas.append(f"    TOTAL      : {total} vehiculos")
        lineas += ["-" * 57, f"  Rutas encontradas : {len(self.rutas)}"]
        for idx, ruta in enumerate(self.rutas, start=1):
            lineas.append(f"    Ruta {idx:>3}: {' -> '.join(str(n) for n in ruta)}")
        lineas.append("=" * 57)
        return "\n".join(lineas)


_LEVEL_ORDER = {"minimal": 0, "info": 1, "debug": 2}


def _log(log_level: str, level: str, msg: str) -> None:
    if _LEVEL_ORDER.get(level, 1) <= _LEVEL_ORDER.get(log_level, 1):
        ts = datetime.now().strftime("%H:%M:%S")
        print(f"[{ts}][{level.upper()}] {msg}")


# ---------------------------------------------------------------------------
# Contenedor de datos del modelo (evita 35+ parámetros entre subfunciones)
# ---------------------------------------------------------------------------

@dataclass
class _DatosModelo:
    G: object
    N: list
    K: list
    capacidad_por_k: dict
    viaje_por_id: dict
    D1: float
    D2: float
    D3: float
    D4: float
    D1j: float
    D2j: float
    P1a: float
    P1b: float
    P2: float
    P3a: float
    P3b: float
    Delta_2: float
    Delta_3: float
    alpha: float
    f_k: float
    beta_h1: list
    beta_h2: list
    beta_h3: list
    m_h1: list
    m_h2: list
    m_h3: list
    max_jornadas_cortas: int
    Pi_T: float
    Pi_P: float
    arcos: dict
    A0: list
    A1: list
    A2: list
    A3: list
    A4: list
    A_all: list
    delta_plus: dict
    delta_minus: dict
    delta_plus_sk: dict
    arcos_a4_por_i: dict


# ---------------------------------------------------------------------------
# Subfunciones privadas de resolver()
# ---------------------------------------------------------------------------

def _preparar_datos(
    instancia: Instancia,
    params_grafo: ParametrosGrafo,
    params_solver: ParametrosSolver,
) -> _DatosModelo:
    _log(params_solver.log_level, "info", "Construyendo grafo v4")
    G = construir_grafo(instancia, params_grafo)

    if params_solver.grafo_output_path:
        from mdvsp.grafo import arcos_df, resumen_grafo
        base = Path(params_solver.grafo_output_path)
        base.parent.mkdir(parents=True, exist_ok=True)
        arcos_df(G).to_csv(f"{base}_arcos.csv", index=False)
        Path(f"{base}_resumen.txt").write_text(resumen_grafo(G, instancia), encoding="utf-8")

    N = [v.id for v in instancia.viajes]
    K = [d.id for d in instancia.depositos]
    capacidad_por_k = {d.id: d.capacidad for d in instancia.depositos}
    viaje_por_id = {v.id: v for v in instancia.viajes}
    ER: Optional[EstructuraRuta] = instancia.estructura_ruta

    if ER is not None:
        D1, D2, D3, D4 = ER.D1, ER.D2, ER.D3, ER.D4
    else:
        D1, D2, D3, D4 = 240, 480, 720, 960

    P1a = params_solver.P1a
    P1b = params_solver.P1b
    P2 = params_solver.P2
    P3a = params_solver.P3a
    P3b = params_solver.P3b
    Delta_2 = params_solver.Delta_2
    Delta_3 = params_solver.Delta_3
    alpha = params_solver.alpha
    beta_h1 = list(params_solver.beta_h1)
    beta_h2 = list(params_solver.beta_h2)
    beta_h3 = list(params_solver.beta_h3)
    m_h1 = list(params_solver.m_h1)
    m_h2 = list(params_solver.m_h2)
    m_h3 = list(params_solver.m_h3)
    f_k = params_solver.f_k
    max_jornadas_cortas = params_solver.max_jornadas_cortas

    if len(beta_h1) != 9 or len(beta_h2) != 9 or len(beta_h3) != 9:
        raise ValueError("beta_h1, beta_h2 y beta_h3 deben tener largo 9 (omega=0..8)")
    if len(m_h1) != 9 or len(m_h2) != 9 or len(m_h3) != 9:
        raise ValueError("m_h1, m_h2 y m_h3 deben tener largo 9 (omega=0..8)")

    D1j = params_solver.D1j if params_solver.D1j >= 0 else (D2 - P3a)
    D2j = params_solver.D2j if params_solver.D2j >= 0 else (D4 - P3b)
    Pi_T = 2 * D4
    # Big-M para propagacion de P (P in {0,1,2,3} via onehot_P). Debe cubrir
    # el peor caso P[i]=3, p_inc=1, P[j]=0 (arco no usado, x=0): se necesita
    # Pi_P >= 3+1-0 = 4. Con Pi_P=3 la restriccion queda sub-relajada en ese
    # caso limite (viola por exactamente 1), aunque el ub=Pi_P del propio P
    # no se ve afectado porque onehot_P ya fuerza P en {0,1,2,3}.
    Pi_P = 4

    arcos: dict[tuple, dict] = {}
    for u, v, _key, data in G.edges(keys=True, data=True):
        arcos[(u, v, data["k"], data["l"])] = data

    A0 = [a for a in arcos if a[3] == 0]
    A1 = [a for a in arcos if a[3] == 1]
    A2 = [a for a in arcos if a[3] == 2]
    A3 = [a for a in arcos if a[3] == 3]
    A4 = [a for a in arcos if a[3] == 4]
    A_all = A0 + A1 + A2 + A3 + A4

    _log(
        params_solver.log_level, "debug",
        f"Arcos por tipo: A0={len(A0)}, A1={len(A1)}, A2={len(A2)}, A3={len(A3)}, A4={len(A4)}, total={len(A_all)}",
    )

    delta_plus = {(i, k): [] for i in N for k in K}
    delta_minus = {(i, k): [] for i in N for k in K}
    delta_plus_sk = {k: [] for k in K}
    arcos_a4_por_i: dict[int, list[tuple]] = {i: [] for i in N}

    for arc in A_all:
        u, v, k, l = arc
        if u in N:
            delta_plus[(u, k)].append(arc)
        if v in N:
            delta_minus[(v, k)].append(arc)
        if l == 0 and isinstance(u, str) and u == nodo_fuente(k):
            delta_plus_sk[k].append(arc)
        if l == 4 and u in N:
            arcos_a4_por_i[u].append(arc)

    _log(
        params_solver.log_level, "debug",
        (
            f"Parametros efectivos: D=({D1},{D2},{D3},{D4}), "
            f"P1a={P1a}, P1b={P1b}, P2={P2}, P3a={P3a}, P3b={P3b}, "
            f"Delta2={Delta_2}, Delta3={Delta_3}, alpha={alpha}, f_k={f_k}, "
            f"D1j={D1j}, D2j={D2j}, max_jornadas_cortas={max_jornadas_cortas}"
        ),
    )

    return _DatosModelo(
        G=G, N=N, K=K, capacidad_por_k=capacidad_por_k, viaje_por_id=viaje_por_id,
        D1=D1, D2=D2, D3=D3, D4=D4, D1j=D1j, D2j=D2j,
        P1a=P1a, P1b=P1b, P2=P2, P3a=P3a, P3b=P3b,
        Delta_2=Delta_2, Delta_3=Delta_3,
        alpha=alpha, f_k=f_k,
        beta_h1=beta_h1, beta_h2=beta_h2, beta_h3=beta_h3,
        m_h1=m_h1, m_h2=m_h2, m_h3=m_h3,
        max_jornadas_cortas=max_jornadas_cortas,
        Pi_T=Pi_T, Pi_P=Pi_P,
        arcos=arcos, A0=A0, A1=A1, A2=A2, A3=A3, A4=A4, A_all=A_all,
        delta_plus=delta_plus, delta_minus=delta_minus,
        delta_plus_sk=delta_plus_sk, arcos_a4_por_i=arcos_a4_por_i,
    )


def _relajacion_iterativa(
    m: gp.Model,
    params: ParametrosSolver,
    log_fn,
) -> tuple[list[str], set[str]]:
    """
    Resuelve la relajación LP iterativamente fijando variables x.

    Modos de fijación:
      - umbral (k_fijacion=0): fija x[a] si val_LP >= umbral_fijacion
      - top-K  (k_fijacion>0): fija los K arcos libres con mayor valor LP

    Modos de parada:
      - iteraciones fijas (iterar_hasta_infactible=False): corre n_iter_relajacion iteraciones
      - hasta infactible  (iterar_hasta_infactible=True):  corre hasta que la LP sea infactible
        o no queden candidatos; n_iter_relajacion actúa como cap de seguridad (0=sin cap)

    Warm start: cuando iterar_hasta_infactible=True, se inyectan los arcos fijados
    en la última iteración FACTIBLE (N-1), no los que causaron la infactibilidad.
    """
    umbral = params.umbral_fijacion

    # Si hay relax_log_file, crear un log_fn que escribe a stdout Y al archivo
    if params.relax_log_file:
        Path(params.relax_log_file).parent.mkdir(parents=True, exist_ok=True)
        _relax_file = open(params.relax_log_file, "w", encoding="utf-8", buffering=1)  # noqa: SIM115
        _orig_log_fn = log_fn
        def log_fn(msg: str) -> None:  # noqa: E306
            _orig_log_fn(msg)
            ts = datetime.now().strftime("%H:%M:%S")
            _relax_file.write(f"[{ts}] {msg}\n")
    else:
        _relax_file = None

    if params.iterar_hasta_infactible:
        cap = params.n_iter_relajacion if params.n_iter_relajacion > 0 else 10**9
        loop_range = range(1, cap + 1)
    else:
        loop_range = range(1, params.n_iter_relajacion + 1)

    m_lp = m.relax()
    m_lp.Params.OutputFlag = 0
    m_lp.Params.TimeLimit = GRB.INFINITY  # no heredar time_limit del MIP

    n_x_total = sum(1 for v in m.getVars() if v.VarName.startswith("x["))
    log_fn(f"  variables x en el grafo: {n_x_total}")

    ultima_sol_valida = False
    n_fijadas_acum = 0
    last_feasible_fixed: set[str] = set()  # snapshot pre-fijación de la última iter factible
    fixed_stack: list[str] = []

    for it in loop_range:
        m_lp.optimize()

        lp_status = m_lp.Status
        lp_time = m_lp.Runtime
        status_str = {GRB.OPTIMAL: "OPTIMO", GRB.SUBOPTIMAL: "SUBOPTIMO"}.get(lp_status, f"status={lp_status}")

        if lp_status not in (GRB.OPTIMAL, GRB.SUBOPTIMAL):
            log_fn(f"  iter {it}: LP {status_str} ({lp_time:.1f}s) — deteniendo")
            break

        ultima_sol_valida = True
        obj_lp = m_lp.ObjVal  # capturar antes de modificar el modelo

        # Snapshot de variables fijadas ANTES de añadir las nuevas (para warm start N-1)
        last_feasible_fixed = {
            v.VarName for v in m_lp.getVars()
            if v.VarName.startswith("x[") and v.LB >= 1.0 - 1e-6
        }

        # Distribución de variables x no-cero libres (no fijadas aún)
        RANGOS = [(1e-6, 0.1), (0.1, 0.3), (0.3, 0.5),
                  (0.5, 0.7), (0.7, 0.9), (0.9, 1.0 - 1e-6), (1.0 - 1e-6, 2.0)]
        ETIQ   = ["(0,.1]", "(.1,.3]", "(.3,.5]",
                  "(.5,.7]", "(.7,.9]", "(.9,1)", "=1"]
        x_libres_vals = [v.X for v in m_lp.getVars()
                         if v.VarName.startswith("x[") and v.LB < 1.0 - 1e-6]
        x_nonzero = [val for val in x_libres_vals if val > 1e-6]
        hist = [sum(1 for val in x_nonzero if lo <= val < hi) for lo, hi in RANGOS]
        hist_str = "  ".join(f"{e}:{n}" for e, n in zip(ETIQ, hist) if n > 0) or "(ninguna)"
        if x_nonzero:
            dist_summary = (
                f"dist no-cero (N={len(x_nonzero)}, "
                f"max={max(x_nonzero):.4f}, media={sum(x_nonzero)/len(x_nonzero):.4f}): "
                f"{hist_str}"
            )
        else:
            dist_summary = "dist no-cero (N=0): sin variables fraccionarias libres"

        # Seleccionar variables a fijar según el modo elegido
        x_candidatas = [
            v for v in m_lp.getVars()
            if v.VarName.startswith("x[") and v.LB < 1.0 - 1e-6 and v.X > 1e-6
        ]

        if params.k_fijacion > 0:
            # Modo top-K: fijar los K arcos libres con mayor valor LP
            x_candidatas.sort(key=lambda v: v.X, reverse=True)
            a_fijar = x_candidatas[:params.k_fijacion]
            val_rango = (
                f"[{a_fijar[-1].X:.4f}, {a_fijar[0].X:.4f}]" if a_fijar else "[]"
            )
        else:
            # Modo umbral original
            a_fijar = [v for v in x_candidatas if v.X >= umbral - 1e-6]
            val_rango = f">={umbral}"

        n_nuevas = 0
        for v in a_fijar:
            v.LB = 1.0
            v.UB = 1.0
            n_nuevas += 1
            fixed_stack.append(v.VarName)

        # Sin candidatos: en modo hasta-infactible no tiene sentido continuar
        if n_nuevas == 0 and params.iterar_hasta_infactible:
            log_fn(f"  iter {it}: LP {status_str} ({lp_time:.1f}s)  obj={obj_lp:.1f}  sin candidatos — deteniendo")
            break

        m_lp.update()
        n_fijadas_acum += n_nuevas

        log_fn(
            f"  iter {it}: LP {status_str} ({lp_time:.1f}s)  obj={obj_lp:.1f}"
            f"  fijadas_nuevas={n_nuevas} (val {val_rango})  total={n_fijadas_acum}/{n_x_total}"
        )
        log_fn(f"    {dist_summary}")

    if not ultima_sol_valida:
        log_fn("  sin solución LP válida — warm start omitido")
        if _relax_file is not None:
            _relax_file.close()
        return [], set()

    # En modo hasta-infactible: usar snapshot N-1 (pre-infactibilidad)
    # En modo iteraciones fijas: usar LB actual (todos los fijados acumulados)
    if params.iterar_hasta_infactible:
        lp_x1 = last_feasible_fixed
        log_fn(f"  warm start (N-1): {len(lp_x1)} arcos del último estado factible")
    else:
        lp_x1 = {v.VarName for v in m_lp.getVars()
                  if v.VarName.startswith("x[") and v.LB >= 1.0 - 1e-6}

    n_inyectadas = len(lp_x1)
    log_fn(f"  candidatos para inyección al MIP: {n_inyectadas} arcos x=1")

    if _relax_file is not None:
        _relax_file.close()

    return fixed_stack, lp_x1


def _aplicar_fijaciones_duras_con_rollback(
    m: gp.Model,
    fixed_stack: list[str],
    fixed_n_minus_1: set[str],
    params: ParametrosSolver,
) -> int:
    """Aplica LB=UB=1 al MIP y hace rollback LIFO variable a variable si queda infactible."""
    if not fixed_n_minus_1:
        _log(params.log_level, "info", "Fix-Iter hard injection: sin arcos candidatos")
        return 0

    x_vars = {v.VarName: v for v in m.getVars() if v.VarName.startswith("x[")}

    selected = [name for name in fixed_stack if name in fixed_n_minus_1 and name in x_vars]
    selected_set = set(selected)
    for name in selected:
        v = x_vars[name]
        v.LB = 1.0
        v.UB = 1.0
    m.update()

    _log(
        params.log_level, "info",
        f"Fix-Iter hard injection: fijadas iniciales={len(selected_set)} (LB=UB=1)",
    )

    if params.fix_iter_rollback_check_time <= 0:
        return len(selected_set)

    original_time_limit = m.Params.TimeLimit
    original_output = m.Params.OutputFlag
    try:
        m.Params.OutputFlag = 0
        m.Params.TimeLimit = params.fix_iter_rollback_check_time

        pop_count = 0
        while True:
            m.optimize()
            if m.Status not in (GRB.INFEASIBLE, GRB.INF_OR_UNBD):
                _log(
                    params.log_level, "info",
                    f"Fix-Iter hard injection: factibilidad OK tras rollback; status={m.Status}, fijas_finales={len(selected_set)}",
                )
                break

            if not params.fix_iter_rollback_lifo or not selected:
                _log(
                    params.log_level, "info",
                    "Fix-Iter hard injection: infactible y sin más rollback posible",
                )
                break

            last = selected.pop()
            if last not in selected_set:
                continue
            v = x_vars[last]
            v.LB = 0.0
            v.UB = 1.0
            selected_set.remove(last)
            pop_count += 1
            m.update()
            _log(
                params.log_level, "info",
                f"Fix-Iter rollback LIFO: pop#{pop_count} -> {last} | fijas_restantes={len(selected_set)}",
            )
    finally:
        m.Params.TimeLimit = original_time_limit
        m.Params.OutputFlag = original_output

    return len(selected_set)


def _crear_y_configurar_modelo(params_solver: ParametrosSolver) -> gp.Model:
    m = gp.Model("MD-VSP-pausas-v4")
    wants_output = bool(params_solver.gurobi_log_file) or params_solver.gurobi_console
    m.Params.OutputFlag = int(wants_output)
    m.Params.LogToConsole = int(params_solver.gurobi_console)
    if params_solver.gurobi_log_file:
        m.Params.LogFile = params_solver.gurobi_log_file
    m.Params.MIPGap = params_solver.mip_gap
    if params_solver.time_limit > 0:
        m.Params.TimeLimit = params_solver.time_limit
    if params_solver.threads > 0:
        m.Params.Threads = params_solver.threads
    m.Params.MIPFocus = params_solver.mip_focus
    m.Params.Heuristics = params_solver.heuristics
    m.Params.Presolve = params_solver.presolve
    m.Params.Cuts = params_solver.cuts
    if params_solver.norel_heur_time > 0:
        m.Params.NoRelHeurTime = params_solver.norel_heur_time
    m.Params.Seed = params_solver.seed
    return m


def _crear_variables(m: gp.Model, datos: _DatosModelo) -> dict:
    N, A_all, Pi_P, Pi_T = datos.N, datos.A_all, datos.Pi_P, datos.Pi_T
    x = m.addVars(A_all, vtype=GRB.BINARY, name="x")
    z = m.addVars(N, vtype=GRB.BINARY, name="z")
    T = m.addVars(N, lb=0, ub=Pi_T, vtype=GRB.INTEGER, name="T")
    P = m.addVars(N, lb=0, ub=Pi_P, vtype=GRB.INTEGER, name="P")
    y = m.addVars([(i, q) for i in N for q in range(4)], vtype=GRB.BINARY, name="y")
    eps = m.addVars(
        [(i, w, h) for i in N for w in range(9) for h in (1, 2, 3)],
        lb=0.0, vtype=GRB.CONTINUOUS, name="eps",
    )
    r = m.addVars(N, vtype=GRB.BINARY, name="r")
    return {"x": x, "z": z, "T": T, "P": P, "y": y, "eps": eps, "r": r}


def _construir_objetivo(m: gp.Model, vs: dict, datos: _DatosModelo) -> None:
    x, z, eps = vs["x"], vs["z"], vs["eps"]
    N, A0, A_all = datos.N, datos.A0, datos.A_all
    f_k, alpha = datos.f_k, datos.alpha
    beta_h1, beta_h2, beta_h3 = datos.beta_h1, datos.beta_h2, datos.beta_h3
    arcos = datos.arcos

    obj_fijo   = gp.quicksum(f_k * x[arc] for arc in A0)
    obj_oper   = gp.quicksum(arcos[arc]["costo"] * x[arc] for arc in A_all)
    obj_no_cob = alpha * gp.quicksum(z[i] for i in N)
    obj_ventana = gp.quicksum(
        beta_h1[w] * eps[i, w, 1] + beta_h2[w] * eps[i, w, 2] + beta_h3[w] * eps[i, w, 3]
        for i in N for w in range(9)
    )
    m.setObjective(obj_fijo + obj_oper + obj_no_cob + obj_ventana, GRB.MINIMIZE)


def _rest_flujo_cobertura(m: gp.Model, vs: dict, datos: _DatosModelo) -> None:
    x, z = vs["x"], vs["z"]
    N, K, A_all = datos.N, datos.K, datos.A_all
    delta_plus, delta_minus = datos.delta_plus, datos.delta_minus
    delta_plus_sk, capacidad_por_k = datos.delta_plus_sk, datos.capacidad_por_k

    for i in N:
        salientes = [arc for arc in A_all if arc[0] == i]
        m.addConstr(gp.quicksum(x[arc] for arc in salientes) == 1 - z[i], name=f"cob_{i}")

    for i in N:
        for k in K:
            m.addConstr(
                gp.quicksum(x[arc] for arc in delta_plus[(i, k)])
                == gp.quicksum(x[arc] for arc in delta_minus[(i, k)]),
                name=f"flujo_{i}_{k}",
            )

    for k in K:
        m.addConstr(
            gp.quicksum(x[arc] for arc in delta_plus_sk[k]) <= capacidad_por_k[k],
            name=f"cap_{k}",
        )


def _rest_T_P_propagacion(m: gp.Model, vs: dict, datos: _DatosModelo) -> None:
    x, T, P = vs["x"], vs["T"], vs["P"]
    A0, A1, A2, A3 = datos.A0, datos.A1, datos.A2, datos.A3
    viaje_por_id = datos.viaje_por_id
    P1a, Pi_P, Pi_T = datos.P1a, datos.Pi_P, datos.Pi_T

    for arc in A0:
        sk, j, _k, _l = arc
        dj = viaje_por_id[j].d
        m.addConstr(T[j] >= dj + P1a - Pi_T * (1 - x[arc]), name=f"T0lo_{sk}_{j}")
        m.addConstr(T[j] <= dj + P1a + Pi_T * (1 - x[arc]), name=f"T0hi_{sk}_{j}")
        m.addConstr(P[j] >= -Pi_P * (1 - x[arc]), name=f"P0lo_{sk}_{j}")
        m.addConstr(P[j] <= Pi_P * (1 - x[arc]), name=f"P0hi_{sk}_{j}")

    for arc_set, tag, p_inc in ((A1, "1", 0), (A2, "2", 1), (A3, "3", 1)):
        for arc in arc_set:
            i, j, k, _l = arc
            bij = viaje_por_id[j].b - viaje_por_id[i].b
            m.addConstr(T[j] >= T[i] + bij - Pi_T * (1 - x[arc]), name=f"T{tag}lo_{i}_{j}_{k}")
            m.addConstr(T[j] <= T[i] + bij + Pi_T * (1 - x[arc]), name=f"T{tag}hi_{i}_{j}_{k}")
            m.addConstr(P[j] >= P[i] + p_inc - Pi_P * (1 - x[arc]), name=f"P{tag}lo_{i}_{j}_{k}")
            m.addConstr(P[j] <= P[i] + p_inc + Pi_P * (1 - x[arc]), name=f"P{tag}hi_{i}_{j}_{k}")


def _rest_onehot(m: gp.Model, vs: dict, datos: _DatosModelo) -> None:
    P, y, z = vs["P"], vs["y"], vs["z"]
    N = datos.N

    for i in N:
        m.addConstr(gp.quicksum(y[i, q] for q in range(4)) == 1 - z[i], name=f"onehot_sum_{i}")
        m.addConstr(P[i] == y[i, 1] + 2 * y[i, 2] + 3 * y[i, 3], name=f"onehot_P_{i}")


def _rest_compat(m: gp.Model, vs: dict, datos: _DatosModelo) -> None:
    x, y = vs["x"], vs["y"]
    A2, A3, A4 = datos.A2, datos.A3, datos.A4

    for arc in A3:
        i, j, k, _l = arc
        m.addConstr(x[arc] <= y[i, 1], name=f"compat3_{i}_{j}_{k}")
    for arc in A2:
        i, j, k, _l = arc
        m.addConstr(x[arc] <= y[i, 0] + y[i, 2], name=f"compat2_{i}_{j}_{k}")
    for arc in A4:
        i, j, k, _l = arc
        m.addConstr(x[arc] <= y[i, 1] + y[i, 3], name=f"compat4_{i}_{j}_{k}")


def _rest_ventanas(m: gp.Model, vs: dict, datos: _DatosModelo) -> None:
    T, y, eps = vs["T"], vs["y"], vs["eps"]
    N = datos.N
    viaje_por_id = datos.viaje_por_id
    D1, D2, D3, D4 = datos.D1, datos.D2, datos.D3, datos.D4
    P1b, P2, P3a, P3b = datos.P1b, datos.P2, datos.P3a, datos.P3b
    Delta_2, Pi_T = datos.Delta_2, datos.Pi_T

    for i in N:
        di = viaje_por_id[i].d
        m.addConstr(
            T[i] <= (D1 - P2 / 2 + Delta_2) + Pi_T * (1 - y[i, 0])
            + gp.quicksum(eps[i, 0, h] for h in (1, 2, 3)),
            name=f"vent_0_{i}",
        )
        m.addConstr(
            T[i] - di >= (D1 + P2 / 2 - Delta_2) - Pi_T * (1 - y[i, 1])
            - gp.quicksum(eps[i, 1, h] for h in (1, 2, 3)),
            name=f"vent_1lo_{i}",
        )
        m.addConstr(
            T[i] <= (D2 - P3a) + Pi_T * (1 - y[i, 1])
            + gp.quicksum(eps[i, 2, h] for h in (1, 2, 3)),
            name=f"vent_1hi_{i}",
        )
        m.addConstr(
            T[i] - di >= (D2 + P1b - P3a) - Pi_T * (1 - y[i, 2])
            - gp.quicksum(eps[i, 3, h] for h in (1, 2, 3)),
            name=f"vent_2lo_{i}",
        )
        m.addConstr(
            T[i] <= (D3 - P2 / 2 + Delta_2) + Pi_T * (1 - y[i, 2])
            + gp.quicksum(eps[i, 4, h] for h in (1, 2, 3)),
            name=f"vent_2hi_{i}",
        )
        m.addConstr(
            T[i] - di >= (D3 + P2 / 2 - Delta_2) - Pi_T * (1 - y[i, 3])
            - gp.quicksum(eps[i, 5, h] for h in (1, 2, 3)),
            name=f"vent_3lo_{i}",
        )
        m.addConstr(
            T[i] <= (D4 - P3b) + Pi_T * (1 - y[i, 3])
            + gp.quicksum(eps[i, 6, h] for h in (1, 2, 3)),
            name=f"vent_3hi_{i}",
        )


def _rest_early(m: gp.Model, vs: dict, datos: _DatosModelo) -> None:
    x, T, y, eps = vs["x"], vs["T"], vs["y"], vs["eps"]
    N = datos.N
    arcos_a4_por_i = datos.arcos_a4_por_i
    D1j, D2j, Pi_T = datos.D1j, datos.D2j, datos.Pi_T

    for i in N:
        m.addConstr(
            D1j - T[i] <= Pi_T * (1 - y[i, 1])
            + Pi_T * (1 - gp.quicksum(x[arc] for arc in arcos_a4_por_i[i]))
            + gp.quicksum(eps[i, 7, h] for h in (1, 2, 3)),
            name=f"early_short_{i}",
        )
        m.addConstr(
            D2j - T[i] <= Pi_T * (1 - y[i, 3])
            + Pi_T * (1 - gp.quicksum(x[arc] for arc in arcos_a4_por_i[i]))
            + gp.quicksum(eps[i, 8, h] for h in (1, 2, 3)),
            name=f"early_long_{i}",
        )


def _rest_tiempo_pausas(m: gp.Model, vs: dict, datos: _DatosModelo) -> None:
    _rest_T_P_propagacion(m, vs, datos)
    _rest_onehot(m, vs, datos)
    _rest_compat(m, vs, datos)
    _rest_ventanas(m, vs, datos)
    _rest_early(m, vs, datos)


def _rest_violaciones(m: gp.Model, vs: dict, datos: _DatosModelo) -> None:
    x, y, eps, r = vs["x"], vs["y"], vs["eps"], vs["r"]
    N = datos.N
    m_h1, m_h2, m_h3 = datos.m_h1, datos.m_h2, datos.m_h3
    arcos_a4_por_i = datos.arcos_a4_por_i
    max_jornadas_cortas = datos.max_jornadas_cortas

    for i in N:
        for w in range(9):
            m.addConstr(eps[i, w, 1] <= m_h1[w], name=f"eps_h1_{i}_{w}")
            m.addConstr(eps[i, w, 2] <= m_h2[w], name=f"eps_h2_{i}_{w}")
            m.addConstr(eps[i, w, 3] <= m_h3[w], name=f"eps_h3_{i}_{w}")

    for i in N:
        for arc in arcos_a4_por_i[i]:
            m.addConstr(r[i] >= x[arc] + y[i, 1] - 1, name=f"r_lb_{i}_{arc[2]}")
        m.addConstr(r[i] <= gp.quicksum(x[arc] for arc in arcos_a4_por_i[i]), name=f"r_ub1_{i}")
        m.addConstr(r[i] <= y[i, 1], name=f"r_ub2_{i}")
    m.addConstr(gp.quicksum(r[i] for i in N) <= max_jornadas_cortas, name="r_total")


def _agregar_restricciones(m: gp.Model, vs: dict, datos: _DatosModelo) -> None:
    _rest_flujo_cobertura(m, vs, datos)
    _rest_tiempo_pausas(m, vs, datos)
    _rest_violaciones(m, vs, datos)


def _optimizar_modelo(m: gp.Model, params_solver: ParametrosSolver) -> tuple[str, Optional[float]]:
    _log(params_solver.log_level, "info", "Iniciando optimizacion Gurobi")

    lp_root_bound: list[Optional[float]] = [None]

    def _cb(model: gp.Model, where: int) -> None:
        if where == GRB.Callback.MIPNODE and lp_root_bound[0] is None:
            if int(model.cbGet(GRB.Callback.MIPNODE_NODCNT)) == 0:
                if int(model.cbGet(GRB.Callback.MIPNODE_STATUS)) == GRB.OPTIMAL:
                    lp_root_bound[0] = model.cbGet(GRB.Callback.MIPNODE_OBJBND)

    try:
        m.optimize(_cb)
    except KeyboardInterrupt:
        _log(params_solver.log_level, "info", "Interrupcion recibida — recuperando mejor solucion encontrada")

    status_map = {
        GRB.OPTIMAL: STATUS_OPTIMO,
        GRB.INFEASIBLE: STATUS_INFACTIBLE,
        GRB.INF_OR_UNBD: "INF o NO ACOTADO",
        GRB.UNBOUNDED: "NO ACOTADO",
        GRB.TIME_LIMIT: STATUS_LIMITE,
        GRB.SUBOPTIMAL: STATUS_SUBOPTIMO,
    }
    status_str = status_map.get(m.Status, f"Codigo {m.Status}")
    _log(
        params_solver.log_level, "info",
        f"Optimizacion finalizada: status={status_str}, sol_count={m.SolCount}, "
        f"runtime={m.Runtime:.2f}s, lp_root={lp_root_bound[0]}, nodes={int(m.NodeCount)}",
    )
    return status_str, lp_root_bound[0]


def _extraer_resultado(
    m: gp.Model,
    datos: _DatosModelo,
    vs: dict,
    status_str: str,
    params_solver: ParametrosSolver,
    num_vars: int = 0,
    num_constrs: int = 0,
    lp_root_bound: Optional[float] = None,
) -> Resultado:
    x, z, T, P, y, eps, r = vs["x"], vs["z"], vs["T"], vs["P"], vs["y"], vs["eps"], vs["r"]
    N, K, A_all = datos.N, datos.K, datos.A_all
    delta_plus_sk = datos.delta_plus_sk

    num_nodes = int(m.NodeCount)

    if m.SolCount == 0:
        _log(params_solver.log_level, "info", "Sin solucion factible encontrada")
        return Resultado(
            status=m.Status,
            status_str=status_str,
            obj_value=None,
            obj_bound=m.ObjBound if hasattr(m, "ObjBound") else None,
            gap=None,
            n_vehiculos={k: 0 for k in K},
            viajes_sin_cubrir=list(N),
            rutas=[],
            tiempo_cpu=m.Runtime,
            etapa_por_viaje={},
            tiempo_por_viaje={},
            viajes=list(N),
            y_por_viaje={},
            eps_por_viaje={},
            r_por_viaje={},
            num_vars=num_vars,
            num_constrs=num_constrs,
            num_nodes=num_nodes,
            lp_root_bound=lp_root_bound,
        )

    obj_val = m.ObjVal
    obj_bnd = m.ObjBound
    gap = abs(obj_val - obj_bnd) / (abs(obj_val) + 1e-10)
    tol = 0.5

    n_vehiculos = {k: round(sum(x[arc].X for arc in delta_plus_sk[k])) for k in K}
    viajes_sin_cubrir = [i for i in N if z[i].X > tol]
    arcos_activos = {arc for arc in A_all if x[arc].X > tol}
    rutas = _extraer_rutas(K, arcos_activos)
    etapa_por_viaje = {i: int(round(P[i].X)) for i in N if z[i].X <= tol}
    tiempo_por_viaje = {i: T[i].X for i in N if z[i].X <= tol}
    y_por_viaje = {i: [y[i, q].X for q in range(4)] for i in N}
    eps_por_viaje = {i: [eps[i, w, h].X for w in range(9) for h in (1, 2, 3)] for i in N}
    r_por_viaje = {i: r[i].X for i in N}

    total_veh = sum(n_vehiculos.values())
    _log(
        params_solver.log_level, "info",
        f"Resumen solucion: obj={obj_val:.4f}, gap={gap:.4f}, vehiculos={total_veh}, "
        f"sin_cubrir={len(viajes_sin_cubrir)}, rutas={len(rutas)}",
    )
    if total_veh == 0 or len(rutas) == 0:
        _log(
            params_solver.log_level, "info",
            "Alerta: solucion degenerada (sin rutas activas / vehiculos=0). "
            "Revisar conectividad y/o parametros.",
        )

    return Resultado(
        status=m.Status,
        status_str=status_str,
        obj_value=obj_val,
        obj_bound=obj_bnd,
        gap=gap,
        n_vehiculos=n_vehiculos,
        viajes_sin_cubrir=viajes_sin_cubrir,
        rutas=rutas,
        tiempo_cpu=m.Runtime,
        etapa_por_viaje=etapa_por_viaje,
        tiempo_por_viaje=tiempo_por_viaje,
        viajes=list(N),
        y_por_viaje=y_por_viaje,
        eps_por_viaje=eps_por_viaje,
        r_por_viaje=r_por_viaje,
        num_vars=num_vars,
        num_constrs=num_constrs,
        num_nodes=num_nodes,
        lp_root_bound=lp_root_bound,
    )


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------

def resolver(
    instancia: Instancia,
    params_grafo: ParametrosGrafo | None = None,
    params_solver: ParametrosSolver | None = None,
) -> Resultado:
    if params_grafo is None:
        params_grafo = ParametrosGrafo()
    if params_solver is None:
        params_solver = ParametrosSolver()

    datos = _preparar_datos(instancia, params_grafo, params_solver)
    m = _crear_y_configurar_modelo(params_solver)
    vs = _crear_variables(m, datos)
    _construir_objetivo(m, vs, datos)
    _agregar_restricciones(m, vs, datos)
    m.update()

    num_vars = m.NumVars
    num_constrs = m.NumConstrs
    _log(
        params_solver.log_level, "info",
        f"Modelo listo: vars={num_vars}, constrs={num_constrs}, N={len(datos.N)}, K={len(datos.K)}",
    )

    fix_iter_stack: list[str] = []
    fix_iter_n_minus_1: set[str] = set()

    if params_solver.n_iter_relajacion > 0 or params_solver.iterar_hasta_infactible:
        modo_fij = (
            f"top-K={params_solver.k_fijacion}"
            if params_solver.k_fijacion > 0
            else f"umbral={params_solver.umbral_fijacion}"
        )
        if params_solver.iterar_hasta_infactible:
            cap_str = f"cap={params_solver.n_iter_relajacion}" if params_solver.n_iter_relajacion > 0 else "sin-cap"
            modo_iter = f"hasta-infactible ({cap_str})"
        else:
            modo_iter = f"{params_solver.n_iter_relajacion} iter"
        _log(
            params_solver.log_level, "info",
            f"Relajacion iterativa: {modo_iter}, fijacion={modo_fij}",
        )
        fix_iter_stack, fix_iter_n_minus_1 = _relajacion_iterativa(
            m, params_solver,
            lambda msg: _log(params_solver.log_level, "info", msg),
        )

        if params_solver.fix_iter_hard_injection:
            _aplicar_fijaciones_duras_con_rollback(
                m,
                fixed_stack=fix_iter_stack,
                fixed_n_minus_1=fix_iter_n_minus_1,
                params=params_solver,
            )
        else:
            n_inyectadas = 0
            for v in m.getVars():
                if v.VarName in fix_iter_n_minus_1:
                    v.Start = 1.0
                    n_inyectadas += 1
            _log(
                params_solver.log_level, "info",
                f"Fix-Iter warm start: {n_inyectadas} arcos x=1 inyectados con Start",
            )

    if params_solver.warm_start_rutas_csv and params_solver.warm_start_variables_csv:
        ws_rutas = Path(params_solver.warm_start_rutas_csv)
        ws_vars = Path(params_solver.warm_start_variables_csv)
        if not ws_rutas.exists():
            _log(params_solver.log_level, "info", f"Warm start omitido: no existe '{ws_rutas}'")
        elif not ws_vars.exists():
            _log(params_solver.log_level, "info", f"Warm start omitido: no existe '{ws_vars}'")
        else:
            _log(params_solver.log_level, "info", f"Cargando warm start desde '{ws_rutas.parent}'")
            arcos_set = set(datos.arcos.keys())
            x_s, z_s, T_s, P_s, y_s, eps_s, r_s, ws_stats = cargar_warm_start(
                ws_rutas, ws_vars, instancia, arcos_set
            )
            _log(params_solver.log_level, "info", ws_stats.resumen())
            if ws_stats.es_inyectable:
                inyectar_warm_start(
                    vs["x"], vs["z"], vs["T"], vs["P"], vs["y"], vs["eps"], vs["r"],
                    x_s, z_s, T_s, P_s, y_s, eps_s, r_s,
                )
                _log(
                    params_solver.log_level, "info",
                    f"Warm start inyectado: {ws_stats.n_arcos_validos}/{ws_stats.n_arcos_warmstart} "
                    f"arcos validos, {ws_stats.n_trips_cubiertos} viajes cubiertos",
                )
            else:
                _log(
                    params_solver.log_level, "info",
                    "Warm start descartado: instancia incompatible o ningun arco valido en el grafo actual",
                )

    status_str, lp_root_bound = _optimizar_modelo(m, params_solver)
    return _extraer_resultado(m, datos, vs, status_str, params_solver,
                              num_vars=num_vars, num_constrs=num_constrs,
                              lp_root_bound=lp_root_bound)


def exportar_solucion(res: Resultado, ruta_base: str | Path) -> tuple[Path, Path, Path]:
    ruta_base = Path(ruta_base)
    ruta_base.parent.mkdir(parents=True, exist_ok=True)

    csv_path = ruta_base.with_suffix(".csv")
    md_path = ruta_base.with_suffix(".md")

    # Mapa viaje → (ruta_id, posicion) para usar en el CSV de variables
    posicion_map: dict[int, tuple[int, int]] = {}
    for r_id, ruta in enumerate(res.rutas, start=1):
        for pos, nodo in enumerate(ruta):
            if isinstance(nodo, int):
                posicion_map[nodo] = (r_id, pos)

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["ruta_id", "posicion", "nodo", "etapa"])
        for r_id, ruta in enumerate(res.rutas, start=1):
            for pos, nodo in enumerate(ruta):
                if isinstance(nodo, int):
                    etapa = res.etapa_por_viaje.get(nodo, "")
                else:
                    etapa = ""
                writer.writerow([r_id, pos, nodo, etapa])

    lineas = [
        "# Resultado modelo_v4",
        "",
        f"- Estado: {res.status_str}",
        f"- Objetivo: {res.obj_value}",
        f"- Cota: {res.obj_bound}",
        f"- Gap: {res.gap}",
        f"- Tiempo (s): {res.tiempo_cpu:.2f}",
        f"- Viajes sin cubrir: {len(res.viajes_sin_cubrir)}",
        f"- Vehiculos totales: {sum(res.n_vehiculos.values())}",
        "",
        "## Rutas",
    ]
    if not res.rutas:
        lineas.append("- Sin rutas activas")
    else:
        for idx, ruta in enumerate(res.rutas, start=1):
            lineas.append(f"- Ruta {idx}: {' -> '.join(str(n) for n in ruta)}")

    lineas += ["", "## Viajes cubiertos (etapa, T)"]
    if not res.etapa_por_viaje:
        lineas.append("- Sin viajes cubiertos")
    else:
        for i in sorted(res.etapa_por_viaje):
            lineas.append(f"- Viaje {i}: etapa={res.etapa_por_viaje[i]}, T={res.tiempo_por_viaje[i]:.2f}")

    md_path.write_text("\n".join(lineas) + "\n", encoding="utf-8")

    # --- CSV de variables completas del modelo ---
    vars_path = Path(str(ruta_base) + "_variables.csv")
    eps_cols = [f"eps_w{w}_h{h}" for w in range(9) for h in (1, 2, 3)]
    header = (
        ["viaje_id", "cubierto", "ruta_id", "posicion_en_ruta", "T", "P",
         "y_0", "y_1", "y_2", "y_3", "r"]
        + eps_cols
    )
    cubiertos = set(res.etapa_por_viaje.keys())

    def _fmt(v: float) -> str:
        return f"{v:.6f}"

    with vars_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        for viaje_id in sorted(res.viajes):
            cubierto = 1 if viaje_id in cubiertos else 0
            ruta_id_v, pos_v = posicion_map.get(viaje_id, ("", ""))
            T_v = _fmt(res.tiempo_por_viaje[viaje_id]) if viaje_id in cubiertos else ""
            P_v = res.etapa_por_viaje.get(viaje_id, "")
            y_vals = [_fmt(v) for v in res.y_por_viaje.get(viaje_id, [0.0] * 4)]
            r_v = _fmt(res.r_por_viaje[viaje_id]) if viaje_id in res.r_por_viaje else ""
            eps_vals = [_fmt(v) for v in res.eps_por_viaje.get(viaje_id, [0.0] * 27)]
            writer.writerow(
                [viaje_id, cubierto, ruta_id_v, pos_v, T_v, P_v]
                + y_vals
                + [r_v]
                + eps_vals
            )

    return csv_path, md_path, vars_path


def _extraer_rutas(K: list[int], arcos_activos: set[tuple]) -> list[list]:
    rutas = []
    for k in K:
        sk = nodo_fuente(k)
        tk = nodo_sumidero(k)

        sucesores = {}
        for u, v, ak, _l in arcos_activos:
            if ak == k:
                sucesores[u] = v

        inicios = [arc[1] for arc in arcos_activos if arc[0] == sk and arc[2] == k]
        for inicio in inicios:
            ruta = [sk, inicio]
            nodo = inicio
            visitados = {inicio}
            while True:
                prox = sucesores.get(nodo)
                if prox is None:
                    ruta.append(tk)
                    break
                if prox == tk:
                    ruta.append(tk)
                    break
                if prox in visitados:
                    ruta.append(prox)
                    break
                ruta.append(prox)
                visitados.add(prox)
                nodo = prox
            rutas.append(ruta)
    return rutas


if __name__ == "__main__":
    ruta_default = Path(__file__).parent.parent / "Instancias" / "instance_C6.txt"
    ruta = Path(sys.argv[1]) if len(sys.argv) > 1 else ruta_default

    print(f"\nLeyendo instancia: {ruta}")
    inst = leer_instancia(ruta)
    print(inst.resumen())

    params_solver = ParametrosSolver(
        alpha=1000.0,
        beta_h1=(10.0, 10.0, 10.0, 10.0, 10.0, 10.0, 10.0, 10.0, 10.0),
        beta_h2=(20.0, 20.0, 20.0, 20.0, 20.0, 20.0, 20.0, 20.0, 20.0),
        beta_h3=(40.0, 40.0, 40.0, 40.0, 40.0, 40.0, 40.0, 40.0, 40.0),
        m_h1=(15.0, 15.0, 15.0, 15.0, 15.0, 15.0, 15.0, 15.0, 15.0),
        m_h2=(20.0, 20.0, 20.0, 20.0, 20.0, 20.0, 20.0, 20.0, 20.0),
        f_k=100.0,
        Delta_2=200.0,
        Delta_3=60.0,
        P1a=15.0,
        P1b=15.0,
        P2=30.0,
        P3a=10.0,
        P3b=15.0,
        D1j=-1.0,
        D2j=-1.0,
        max_jornadas_cortas=2,
        time_limit=300.0,
        mip_focus=1,
        heuristics=0.2,
        verbose=True,
        log_level="debug",
    )

    print("\nResolviendo modelo v4...\n")
    res = resolver(inst, params_solver=params_solver)
    print()
    print(res.resumen())

    salida_base = Path(__file__).parent.parent / "Modelo" / f"resultado_v4_{ruta.stem}"
    csv_path, md_path = exportar_solucion(res, salida_base)
    print(f"\nArchivos exportados:\n- {csv_path}\n- {md_path}")
