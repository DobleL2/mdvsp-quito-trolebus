"""
warm_start_v4.py
----------------
Carga, validación e inyección de warm starts para el modelo MD-VSP v4.

Un warm start es la solución completa de un experimento previo: se leen
los dos CSVs que genera exportar_solucion() y se inyectan los valores
como puntos de inicio en las variables Gurobi del nuevo modelo.

Flujo típico
------------
1. Experimento E_prev genera:
       soluciones/run_0001_instance_X.csv          (rutas)
       soluciones/run_0001_instance_X_variables.csv (variables)

2. El siguiente experimento referencia uno de esos archivos en su YAML:
       warm_start:
         from_run: Modelo/experimentos/E_prev/run_YYYYMMDD_HHMMSS

3. ejecutar_experimentos_v4.py resuelve las rutas, las pasa al solver
   como warm_start_rutas_csv / warm_start_variables_csv en ParametrosSolver.

4. resolver() llama a cargar_warm_start() e inyectar_warm_start() antes
   de m.optimize().

Restricciones de validez
------------------------
* La instancia debe ser la misma (mismo conjunto de trip IDs).
* Cada arco activo en el warm start debe existir en el grafo del nuevo
  modelo; los que no existan se descartan con una advertencia.
* Si ningún arco es válido, el warm start se omite completamente.

Reconstrucción del tipo de arco
--------------------------------
El CSV de rutas solo registra (nodo, etapa). El tipo de arco (l) entre
dos viajes consecutivos i→j se deduce unívocamente de sus etapas:

  etapa_j == etapa_i           →  l = 1  (A1, misma etapa)
  etapa_j == etapa_i + 1:
    etapa_i == 1               →  l = 3  (A3, relevo 1→2)
    etapa_i in {0, 2}          →  l = 2  (A2, break largo 0→1 ó 2→3)

Esto es consecuencia directa de las restricciones compat3/compat2 del MILP.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import gurobipy as gp

from mdvsp.grafo import nodo_fuente, nodo_sumidero
from mdvsp.instancia import Instancia


# ---------------------------------------------------------------------------
# Estadísticas de validación
# ---------------------------------------------------------------------------

@dataclass
class WarmStartStats:
    n_viajes_instancia: int
    n_viajes_warmstart: int
    n_viajes_coincidentes: int
    n_arcos_warmstart: int
    n_arcos_validos: int
    n_arcos_invalidos: int
    n_trips_cubiertos: int
    obj_valor_original: Optional[float]
    advertencias: list[str] = field(default_factory=list)

    @property
    def es_inyectable(self) -> bool:
        """True si tiene al menos un arco válido y los viajes coinciden."""
        return (
            self.n_viajes_coincidentes == self.n_viajes_instancia
            and self.n_arcos_validos > 0
        )

    def resumen(self) -> str:
        lineas = [
            "  Warm start — validación:",
            f"    Viajes instancia / warmstart / coincidentes : "
            f"{self.n_viajes_instancia} / {self.n_viajes_warmstart} / {self.n_viajes_coincidentes}",
            f"    Arcos en warm start                        : {self.n_arcos_warmstart}",
            f"    Arcos válidos (existen en nuevo grafo)     : {self.n_arcos_validos}",
            f"    Arcos inválidos (descartados)              : {self.n_arcos_invalidos}",
            f"    Viajes cubiertos en warm start             : {self.n_trips_cubiertos}",
            f"    Objetivo original                          : {self.obj_valor_original}",
            f"    Inyectable                                 : {self.es_inyectable}",
        ]
        for w in self.advertencias:
            lineas.append(f"    AVISO: {w}")
        return "\n".join(lineas)


# ---------------------------------------------------------------------------
# Resolución de rutas desde config
# ---------------------------------------------------------------------------

def resolver_rutas_warm_start(
    ws_cfg: dict,
    base_dir: Path,
) -> tuple[Path, Path]:
    """
    Resuelve las rutas a los dos CSVs del warm start desde el bloque YAML.

    Formatos soportados:
      # Auto-descubrimiento desde directorio de corrida
      warm_start:
        from_run: Modelo/experimentos/exp_X/run_YYYYMMDD_HHMMSS
        instancia: instance_C1_C2   # opcional, filtra si hay varias instancias

      # Rutas explícitas
      warm_start:
        rutas_csv: path/to/run_0001_instance_X.csv
        variables_csv: path/to/run_0001_instance_X_variables.csv

    Devuelve (rutas_csv_path, variables_csv_path).
    """
    def _resolve(p: str) -> Path:
        rp = Path(p)
        return rp if rp.is_absolute() else (base_dir / rp).resolve()

    if "from_run" in ws_cfg:
        run_dir = _resolve(ws_cfg["from_run"])
        sol_dir = run_dir / "soluciones"
        if not sol_dir.exists():
            raise FileNotFoundError(
                f"warm_start.from_run apunta a '{run_dir}' pero no tiene carpeta 'soluciones/'"
            )

        filtro = ws_cfg.get("instancia", "")

        # Archivos de rutas: run_*_instance_*.csv  (sin sufijo _variables)
        candidatos_rutas = sorted(
            f for f in sol_dir.glob("run_*.csv")
            if not f.stem.endswith("_variables") and (filtro in f.stem if filtro else True)
        )
        candidatos_vars = sorted(
            f for f in sol_dir.glob("run_*_variables.csv")
            if (filtro in f.stem if filtro else True)
        )

        if not candidatos_rutas or not candidatos_vars:
            raise FileNotFoundError(
                f"No se encontraron archivos de solución en '{sol_dir}'"
                + (f" (filtro instancia='{filtro}')" if filtro else "")
            )
        if len(candidatos_rutas) > 1 or len(candidatos_vars) > 1:
            raise ValueError(
                f"Ambigüedad en warm_start.from_run: {len(candidatos_rutas)} CSVs de rutas, "
                f"{len(candidatos_vars)} de variables. "
                "Agregue 'instancia: <nombre>' para filtrar o use 'rutas_csv'/'variables_csv' explícitos."
            )

        return candidatos_rutas[0], candidatos_vars[0]

    if "rutas_csv" in ws_cfg and "variables_csv" in ws_cfg:
        return _resolve(ws_cfg["rutas_csv"]), _resolve(ws_cfg["variables_csv"])

    raise ValueError(
        "warm_start debe contener 'from_run' o el par 'rutas_csv'+'variables_csv'"
    )


# ---------------------------------------------------------------------------
# Reconstrucción del tipo de arco
# ---------------------------------------------------------------------------

def _tipo_arco_entre_viajes(etapa_i: int, etapa_j: int) -> int:
    """
    Determina l ∈ {1, 2, 3} a partir de las etapas de dos viajes
    consecutivos en una ruta.  Lanza ValueError si la transición es inválida.
    """
    if etapa_j == etapa_i:
        return 1
    if etapa_j == etapa_i + 1:
        if etapa_i == 1:
            return 3  # A3: relevo  (etapa 1 → 2)
        if etapa_i in (0, 2):
            return 2  # A2: break largo (0→1 ó 2→3)
    raise ValueError(
        f"Transición de etapa inválida: {etapa_i} → {etapa_j}. "
        "Solo se admiten: misma etapa (A1) o +1 (A2/A3)."
    )


# ---------------------------------------------------------------------------
# Subfunciones privadas de carga
# ---------------------------------------------------------------------------

def _leer_variables_csv(
    variables_csv: Path,
) -> tuple[dict, dict, dict, dict, dict, dict, int, int, set]:
    """Lee el CSV de variables y construye los 6 dicts de valores de inicio."""
    z_start: dict[int, float] = {}
    T_start: dict[int, float] = {}
    P_start: dict[int, int] = {}
    y_start: dict[tuple, float] = {}
    eps_start: dict[tuple, float] = {}
    r_start: dict[int, float] = {}
    n_cubiertos = 0
    n_ws_viajes = 0

    with variables_csv.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            vid = int(row["viaje_id"])
            n_ws_viajes += 1
            cubierto = int(row["cubierto"])
            z_start[vid] = float(1 - cubierto)
            if cubierto:
                n_cubiertos += 1
                if row.get("T", ""):
                    T_start[vid] = float(row["T"])
                if row.get("P", "") != "":
                    P_start[vid] = int(float(row["P"]))
            for q in range(4):
                y_start[(vid, q)] = float(row.get(f"y_{q}", 0.0))
            for w in range(9):
                for h in (1, 2, 3):
                    key = f"eps_w{w}_h{h}"
                    eps_start[(vid, w, h)] = float(row.get(key, 0.0))
            r_val = row.get("r", "")
            if r_val != "":
                r_start[vid] = float(r_val)

    N_ws = set(z_start.keys())
    return z_start, T_start, P_start, y_start, eps_start, r_start, n_cubiertos, n_ws_viajes, N_ws


def _leer_rutas_raw(rutas_csv: Path) -> dict[str, list[tuple[str, str]]]:
    """Parsea el CSV de rutas devolviendo ruta_id → [(nodo, etapa), ...]."""
    rutas_raw: dict[str, list[tuple[str, str]]] = {}
    with rutas_csv.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rid = row["ruta_id"]
            if rid not in rutas_raw:
                rutas_raw[rid] = []
            rutas_raw[rid].append((row["nodo"], row.get("etapa", "")))
    return rutas_raw


def _procesar_rutas_a_arcos(
    rutas_raw: dict[str, list[tuple[str, str]]],
    arcos_existentes: set[tuple],
) -> tuple[dict, int, int, int, list[str]]:
    """Convierte rutas_raw a arcos x_start, filtrando los que no existen en el grafo."""
    x_start: dict[tuple, float] = {arc: 0.0 for arc in arcos_existentes}
    n_arcos_ws = 0
    n_arcos_validos = 0
    n_arcos_invalidos = 0
    advertencias: list[str] = []

    for rid, nodos in rutas_raw.items():
        if not nodos:
            continue

        primer_nodo = nodos[0][0]
        if not primer_nodo.startswith("s_"):
            advertencias.append(
                f"Ruta {rid}: primer nodo '{primer_nodo}' no es un nodo fuente (s_k). Se omite."
            )
            continue
        k = int(primer_nodo[2:])

        secuencia: list[tuple[int, int]] = []
        for nodo_str, etapa_str in nodos:
            if nodo_str.startswith("s_") or nodo_str.startswith("t_"):
                continue
            if etapa_str == "":
                continue
            try:
                secuencia.append((int(nodo_str), int(etapa_str)))
            except ValueError:
                advertencias.append(
                    f"Ruta {rid}: nodo '{nodo_str}' con etapa '{etapa_str}' no parseable. Se omite."
                )

        if not secuencia:
            continue

        # A0: s_k → primer viaje
        arc_a0 = (nodo_fuente(k), secuencia[0][0], k, 0)
        n_arcos_ws += 1
        if arc_a0 in arcos_existentes:
            x_start[arc_a0] = 1.0
            n_arcos_validos += 1
        else:
            n_arcos_invalidos += 1

        # A1 / A2 / A3: entre viajes consecutivos
        for idx in range(len(secuencia) - 1):
            i_id, etapa_i = secuencia[idx]
            j_id, etapa_j = secuencia[idx + 1]
            n_arcos_ws += 1
            try:
                l = _tipo_arco_entre_viajes(etapa_i, etapa_j)
            except ValueError as exc:
                advertencias.append(f"Ruta {rid}, par ({i_id}→{j_id}): {exc}. Se omite arco.")
                n_arcos_invalidos += 1
                continue
            arc = (i_id, j_id, k, l)
            if arc in arcos_existentes:
                x_start[arc] = 1.0
                n_arcos_validos += 1
            else:
                n_arcos_invalidos += 1

        # A4: último viaje → t_k
        arc_a4 = (secuencia[-1][0], nodo_sumidero(k), k, 4)
        n_arcos_ws += 1
        if arc_a4 in arcos_existentes:
            x_start[arc_a4] = 1.0
            n_arcos_validos += 1
        else:
            n_arcos_invalidos += 1

    return x_start, n_arcos_ws, n_arcos_validos, n_arcos_invalidos, advertencias


# ---------------------------------------------------------------------------
# Carga y validación
# ---------------------------------------------------------------------------

def cargar_warm_start(
    rutas_csv: Path,
    variables_csv: Path,
    instancia: Instancia,
    arcos_existentes: set[tuple],
    obj_original: Optional[float] = None,
) -> tuple[dict, dict, dict, dict, dict, dict, dict, WarmStartStats]:
    """
    Lee los dos CSVs de una solución previa y devuelve los valores
    iniciales para todas las variables del modelo, junto con estadísticas
    de validación.

    Parámetros
    ----------
    rutas_csv        : CSV de rutas generado por exportar_solucion()
    variables_csv    : CSV de variables generado por exportar_solucion()
    instancia        : Instancia actual (para verificar coincidencia de viajes)
    arcos_existentes : set de tuplas (u, v, k, l) del grafo del nuevo modelo
    obj_original     : valor objetivo del experimento fuente (solo informativo)

    Devuelve
    --------
    x_start, z_start, T_start, P_start, y_start, eps_start, r_start, stats
    """
    N_inst = {v.id for v in instancia.viajes}
    advertencias: list[str] = []

    z_s, T_s, P_s, y_s, eps_s, r_s, n_cub, n_ws_viajes, N_ws = _leer_variables_csv(variables_csv)

    coincidentes = N_inst & N_ws
    faltantes = N_inst - N_ws
    extras = N_ws - N_inst
    if faltantes:
        advertencias.append(
            f"{len(faltantes)} viajes de la instancia no están en el warm start "
            f"(IDs: {sorted(faltantes)[:10]}{'...' if len(faltantes) > 10 else ''})"
        )
    if extras:
        advertencias.append(
            f"El warm start contiene {len(extras)} viajes que no están en la instancia y se ignorarán"
        )

    rutas_raw = _leer_rutas_raw(rutas_csv)
    x_s, n_arcos_ws, n_arcos_val, n_arcos_inv, adv = _procesar_rutas_a_arcos(rutas_raw, arcos_existentes)
    advertencias.extend(adv)

    stats = WarmStartStats(
        n_viajes_instancia=len(N_inst),
        n_viajes_warmstart=n_ws_viajes,
        n_viajes_coincidentes=len(coincidentes),
        n_arcos_warmstart=n_arcos_ws,
        n_arcos_validos=n_arcos_val,
        n_arcos_invalidos=n_arcos_inv,
        n_trips_cubiertos=n_cub,
        obj_valor_original=obj_original,
        advertencias=advertencias,
    )
    return x_s, z_s, T_s, P_s, y_s, eps_s, r_s, stats


# ---------------------------------------------------------------------------
# Inyección en el modelo Gurobi
# ---------------------------------------------------------------------------

def inyectar_warm_start(
    x: gp.tupledict,
    z: gp.tupledict,
    T: gp.tupledict,
    P: gp.tupledict,
    y: gp.tupledict,
    eps: gp.tupledict,
    r: gp.tupledict,
    x_start: dict,
    z_start: dict,
    T_start: dict,
    P_start: dict,
    y_start: dict,
    eps_start: dict,
    r_start: dict,
) -> None:
    """
    Inyecta los valores de inicio en las variables Gurobi mediante .Start.

    Solo se asigna .Start a variables cuya clave existe en el modelo actual.
    Las variables no mencionadas conservan Start = GRB.UNDEFINED y Gurobi
    intentará completarlas automáticamente.
    """
    for arc, val in x_start.items():
        try:
            x[arc].Start = val
        except (KeyError, gp.GurobiError):
            pass

    for i, val in z_start.items():
        try:
            z[i].Start = val
        except (KeyError, gp.GurobiError):
            pass

    for i, val in T_start.items():
        try:
            T[i].Start = val
        except (KeyError, gp.GurobiError):
            pass

    for i, val in P_start.items():
        try:
            P[i].Start = val
        except (KeyError, gp.GurobiError):
            pass

    for key, val in y_start.items():
        try:
            y[key].Start = val
        except (KeyError, gp.GurobiError):
            pass

    for key, val in eps_start.items():
        try:
            eps[key].Start = val
        except (KeyError, gp.GurobiError):
            pass

    for i, val in r_start.items():
        try:
            r[i].Start = val
        except (KeyError, gp.GurobiError):
            pass
