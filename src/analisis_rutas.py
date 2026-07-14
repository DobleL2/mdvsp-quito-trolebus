"""
analisis_rutas.py
------------------
Calcula métricas de análisis de rutas reales a partir de las soluciones
exportadas por `ejecutar_experimentos.py` (con `save_routes: true`), para la
Sección "Análisis de resultados" de la tesis: espera en conexión directa (A1),
pausas (break largo A2 / relevo A3), longitud de jornada (corta/larga) y
cobertura de viajes.

No importa `mdvsp.modelo` (evita la dependencia dura de `gurobipy`, no
necesaria para post-procesar soluciones ya resueltas); replica localmente
solo las fórmulas de D1j/D2j, documentadas con su fuente de sincronización.

Entrada esperada por experimento (generada por save_routes=true):
  - Instancia .txt (para a_i, b_i y estructura de ruta)
  - `soluciones/run_0001_instance_<INST>.csv`            (rutas)
  - `soluciones/run_0001_instance_<INST>_variables.csv`  (variables, opcional)
  - `soluciones/run_0001_instance_<INST>.md`             (resumen, opcional)
  - `config_resuelta.json`                               (overrides, opcional)

Uso:
    python src/analisis_rutas.py
    python src/analisis_rutas.py --outdir analisis/rutas --solo E150 E151
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))

from mdvsp.instancia import Instancia, Viaje, leer_instancia  # noqa: E402
from mdvsp.grafo import costo_arco  # noqa: E402
from viz.rutas import _parse_trip_nodes, _tipo_arco_por_fases  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
EXPERIMENTOS_DIR = REPO_ROOT / "resultados"
INSTANCIAS_DIR = REPO_ROOT / "instancias"

_TIPO_A_L = {"A1": 1, "A2": 2, "A3": 3}


# ---------------------------------------------------------------------------
# Parámetros de jornada (sincronizados con mdvsp.modelo.ParametrosSolver)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ParametrosJornada:
    """Defaults de mdvsp.modelo.ParametrosSolver relevantes para D1j/D2j.

    Mantener sincronizado a mano con src/mdvsp/modelo.py
    (clase ParametrosSolver y la función _preparar_datos, líneas ~262-291):
    D1j = D2 - P3a si no se fija explícitamente; D2j = D4 - P3b ídem.
    D1..D4 vienen de instancia.estructura_ruta si existe, o de estos defaults.
    """

    P3a: float = 10.0
    P3b: float = 15.0
    D1_default: int = 240
    D2_default: int = 480
    D3_default: int = 720
    D4_default: int = 960


def calcular_D1j_D2j(
    instancia: Instancia,
    overrides: dict | None = None,
    params: ParametrosJornada = ParametrosJornada(),
) -> tuple[float, float]:
    """Replica _preparar_datos de mdvsp/modelo.py: D1j=D2-P3a, D2j=D4-P3b."""
    overrides = overrides or {}
    er = instancia.estructura_ruta
    if er is not None:
        D2, D4 = er.D2, er.D4
    else:
        D2, D4 = params.D2_default, params.D4_default

    P3a = overrides.get("P3a", params.P3a)
    P3b = overrides.get("P3b", params.P3b)
    D1j_fijo = overrides.get("D1j", -1.0)
    D2j_fijo = overrides.get("D2j", -1.0)

    D1j = D1j_fijo if D1j_fijo >= 0 else (D2 - P3a)
    D2j = D2j_fijo if D2j_fijo >= 0 else (D4 - P3b)
    return D1j, D2j


# ---------------------------------------------------------------------------
# Entrada / carga de datos por experimento
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ExperimentoInput:
    exp_id: str
    label_instancia: str
    instancia_path: Path
    rutas_csv: Path
    variables_csv: Path | None = None
    md_path: Path | None = None
    config_json: Path | None = None


@dataclass
class ExperimentoData:
    cfg: ExperimentoInput
    instancia: Instancia
    df_rutas: pd.DataFrame
    df_vars: pd.DataFrame | None
    resultado_md: dict
    D1j: float
    D2j: float
    preop: int


def _parsear_md(md_path: Path | None) -> dict:
    """Extrae Estado/Objetivo/Cota/Gap/Tiempo/sin cubrir/vehículos del .md."""
    resultado: dict = {
        "estado": None, "objetivo": None, "cota": None, "gap": None,
        "tiempo_s": None, "n_sin_cubrir": None, "n_vehiculos": None,
    }
    if md_path is None or not md_path.exists():
        return resultado

    texto = md_path.read_text(encoding="utf-8")
    patrones = {
        "estado": r"Estado:\s*(.+)",
        "objetivo": r"Objetivo:\s*([\-0-9.eE]+)",
        "cota": r"Cota:\s*([\-0-9.eE]+)",
        "gap": r"Gap:\s*([\-0-9.eE]+)",
        "tiempo_s": r"Tiempo \(s\):\s*([\-0-9.eE]+)",
        "n_sin_cubrir": r"Viajes sin cubrir:\s*(\d+)",
        "n_vehiculos": r"Vehiculos totales:\s*(\d+)",
    }
    for campo, patron in patrones.items():
        m = re.search(patron, texto)
        if not m:
            continue
        valor = m.group(1).strip()
        resultado[campo] = valor if campo == "estado" else float(valor)
    for campo in ("n_sin_cubrir", "n_vehiculos"):
        if resultado[campo] is not None:
            resultado[campo] = int(resultado[campo])
    return resultado


def cargar_experimento(cfg: ExperimentoInput) -> ExperimentoData:
    instancia = leer_instancia(cfg.instancia_path)

    df_rutas = pd.read_csv(cfg.rutas_csv)
    if not {"ruta_id", "posicion", "nodo"}.issubset(df_rutas.columns):
        raise ValueError(f"{cfg.rutas_csv}: faltan columnas requeridas")
    df_rutas = df_rutas.sort_values(["ruta_id", "posicion"]).reset_index(drop=True)

    df_vars = None
    if cfg.variables_csv is not None and cfg.variables_csv.exists():
        df_vars = pd.read_csv(cfg.variables_csv).set_index("viaje_id")

    overrides: dict = {}
    if cfg.config_json is not None and cfg.config_json.exists():
        with open(cfg.config_json, encoding="utf-8") as fh:
            solver_base = json.load(fh).get("solver_base", {})
        for k in ("P3a", "P3b", "D1j", "D2j"):
            if k in solver_base:
                overrides[k] = solver_base[k]

    D1j, D2j = calcular_D1j_D2j(instancia, overrides)
    preop = instancia.estructura_ruta.dur3 if instancia.estructura_ruta is not None else 0
    resultado_md = _parsear_md(cfg.md_path)

    return ExperimentoData(
        cfg=cfg, instancia=instancia, df_rutas=df_rutas, df_vars=df_vars,
        resultado_md=resultado_md, D1j=D1j, D2j=D2j, preop=preop,
    )


def _iter_rutas(exp_data: ExperimentoData):
    """Itera (ruta_id, trips, etapas, viajes_by_id) por cada ruta del CSV."""
    viajes_by_id = {v.id: v for v in exp_data.instancia.viajes}
    for ruta_id, grupo in exp_data.df_rutas.groupby("ruta_id", sort=True):
        trips = _parse_trip_nodes(grupo["nodo"].astype(str).tolist())
        etapas: dict[int, int] = {}
        for nodo, etapa in zip(grupo["nodo"], grupo["etapa"]):
            nodo_s = str(nodo)
            if nodo_s.startswith(("s_", "t_")):
                continue
            try:
                etapas[int(nodo_s)] = int(etapa)
            except (ValueError, TypeError):
                pass
        yield int(ruta_id), trips, etapas, viajes_by_id


# ---------------------------------------------------------------------------
# Segmentos de arco (espera A1 / pausas A2-A3)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SegmentoArco:
    exp_id: str
    instancia: str
    ruta_id: int
    posicion: int
    viaje_i: int
    viaje_j: int
    etapa_i: int
    etapa_j: int
    tipo: str
    subtipo: str | None
    tau: int
    costo: float
    dentro_zona_ideal: bool


def _subtipo_a2(etapa_i: int, etapa_j: int) -> str | None:
    if etapa_i == 0 and etapa_j == 1:
        return "A2_pre"
    if etapa_i == 2 and etapa_j == 3:
        return "A2_post"
    return None


def _dentro_zona_ideal(tipo: str, tau: int) -> bool:
    if tipo == "A1":
        return 5 <= tau <= 10
    if tipo == "A2":
        return tau == 30
    if tipo == "A3":
        return 15 <= tau <= 25
    return False


def construir_segmentos(
    exp_id: str,
    instancia_label: str,
    ruta_id: int,
    trips: list[int],
    etapas: dict[int, int],
    viajes_by_id: dict[int, Viaje],
) -> list[SegmentoArco]:
    """Segmentos de espera (A1/A2/A3) entre viajes consecutivos de una ruta.

    Descarta pares con tau<=0 (imposible bajo integralidad temporal) y los
    clasificados como "WAIT" por _tipo_arco_por_fases (fuera de ventana:
    no corresponden a ningún arco A1/A2/A3 real del modelo).
    """
    segmentos: list[SegmentoArco] = []
    for pos, (id_i, id_j) in enumerate(zip(trips[:-1], trips[1:])):
        vi = viajes_by_id[id_i]
        vj = viajes_by_id[id_j]
        tau = vj.a - vi.b
        if tau <= 0:
            continue
        f_i = etapas.get(id_i, 0)
        f_j = etapas.get(id_j, 0)
        tipo = _tipo_arco_por_fases(f_i, f_j)
        if tipo not in _TIPO_A_L:
            continue
        costo = costo_arco(tau, _TIPO_A_L[tipo])
        segmentos.append(SegmentoArco(
            exp_id=exp_id, instancia=instancia_label, ruta_id=ruta_id,
            posicion=pos, viaje_i=id_i, viaje_j=id_j, etapa_i=f_i, etapa_j=f_j,
            tipo=tipo, subtipo=_subtipo_a2(f_i, f_j) if tipo == "A2" else None,
            tau=tau, costo=float(costo),
            dentro_zona_ideal=_dentro_zona_ideal(tipo, tau),
        ))
    return segmentos


# ---------------------------------------------------------------------------
# Resumen por ruta (longitud de jornada corta/larga)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RutaResumen:
    exp_id: str
    instancia: str
    ruta_id: int
    n_viajes: int
    primer_viaje: int
    ultimo_viaje: int
    etapa_final: int
    clasificacion: str
    a_inicio_reloj: int
    b_fin_reloj: int
    dur_reloj_min: int
    T_final: float | None
    objetivo_D: float
    margen_D_min: float | None
    eps_w7_sum: float
    eps_w8_sum: float
    eps_w6_sum: float
    penalizacion_activa: bool
    r_ultimo_viaje: float | None
    n_A1: int
    n_A2: int
    n_A3: int
    tau_A1_prom: float | None
    tau_A2_prom: float | None
    tau_A3_prom: float | None


def clasificar_ruta(
    exp_id: str,
    instancia_label: str,
    ruta_id: int,
    trips: list[int],
    etapas: dict[int, int],
    viajes_by_id: dict[int, Viaje],
    preop: int,
    segmentos: list[SegmentoArco],
    df_vars: pd.DataFrame | None,
    D1j: float,
    D2j: float,
) -> RutaResumen:
    primero = viajes_by_id[trips[0]]
    ultimo = viajes_by_id[trips[-1]]
    etapa_final = etapas.get(trips[-1], 0)
    if etapa_final == 1:
        clasificacion = "corta"
        objetivo_D = D1j
    elif etapa_final == 3:
        clasificacion = "larga"
        objetivo_D = D2j
    else:
        clasificacion = "indeterminada"
        objetivo_D = float("nan")

    a_inicio_reloj = primero.a - preop
    b_fin_reloj = ultimo.b
    dur_reloj_min = b_fin_reloj - a_inicio_reloj

    T_final = None
    eps_w7_sum = 0.0
    eps_w8_sum = 0.0
    eps_w6_sum = 0.0
    r_ultimo = None
    if df_vars is not None and trips[-1] in df_vars.index:
        fila = df_vars.loc[trips[-1]]
        T_final = float(fila["T"])
        eps_w7_sum = float(fila[["eps_w7_h1", "eps_w7_h2", "eps_w7_h3"]].sum())
        eps_w8_sum = float(fila[["eps_w8_h1", "eps_w8_h2", "eps_w8_h3"]].sum())
        # eps_w6: penalización de la ventana suave de la etapa 3 (última línea
        # de \eqref{eq:ventanas} en cap-modelo.tex: T_i <= D4 - P3b + eps_i6),
        # distinta de la penalización por término anticipado (eps_w7/eps_w8).
        # Se dispara cuando una ruta larga excede D_2jor = D4 - P3b.
        eps_w6_sum = float(fila[["eps_w6_h1", "eps_w6_h2", "eps_w6_h3"]].sum())
        r_ultimo = float(fila["r"])

    margen_D_min = (objetivo_D - T_final) if T_final is not None else None
    eps_relevante = eps_w7_sum if clasificacion == "corta" else eps_w8_sum
    penalizacion_activa = eps_relevante > 1e-6

    por_tipo: dict[str, list[int]] = {"A1": [], "A2": [], "A3": []}
    for s in segmentos:
        if s.tipo in por_tipo:
            por_tipo[s.tipo].append(s.tau)

    def _prom(lst: list[int]) -> float | None:
        return (sum(lst) / len(lst)) if lst else None

    return RutaResumen(
        exp_id=exp_id, instancia=instancia_label, ruta_id=ruta_id,
        n_viajes=len(trips), primer_viaje=trips[0], ultimo_viaje=trips[-1],
        etapa_final=etapa_final, clasificacion=clasificacion,
        a_inicio_reloj=a_inicio_reloj, b_fin_reloj=b_fin_reloj,
        dur_reloj_min=dur_reloj_min, T_final=T_final, objetivo_D=objetivo_D,
        margen_D_min=margen_D_min, eps_w7_sum=eps_w7_sum, eps_w8_sum=eps_w8_sum,
        eps_w6_sum=eps_w6_sum,
        penalizacion_activa=penalizacion_activa, r_ultimo_viaje=r_ultimo,
        n_A1=len(por_tipo["A1"]), n_A2=len(por_tipo["A2"]), n_A3=len(por_tipo["A3"]),
        tau_A1_prom=_prom(por_tipo["A1"]), tau_A2_prom=_prom(por_tipo["A2"]),
        tau_A3_prom=_prom(por_tipo["A3"]),
    )


# ---------------------------------------------------------------------------
# Construcción de tablas por experimento
# ---------------------------------------------------------------------------

def construir_tabla_arcos(exp_data: ExperimentoData) -> pd.DataFrame:
    filas: list[SegmentoArco] = []
    for ruta_id, trips, etapas, viajes_by_id in _iter_rutas(exp_data):
        if len(trips) < 2:
            continue
        filas.extend(construir_segmentos(
            exp_data.cfg.exp_id, exp_data.cfg.label_instancia, ruta_id,
            trips, etapas, viajes_by_id,
        ))
    columnas = [f.name for f in fields(SegmentoArco)]
    if not filas:
        return pd.DataFrame(columns=columnas)
    return pd.DataFrame([asdict(s) for s in filas])[columnas]


def construir_tabla_rutas(exp_data: ExperimentoData) -> pd.DataFrame:
    filas: list[RutaResumen] = []
    for ruta_id, trips, etapas, viajes_by_id in _iter_rutas(exp_data):
        if not trips:
            continue
        segmentos = construir_segmentos(
            exp_data.cfg.exp_id, exp_data.cfg.label_instancia, ruta_id,
            trips, etapas, viajes_by_id,
        )
        filas.append(clasificar_ruta(
            exp_data.cfg.exp_id, exp_data.cfg.label_instancia, ruta_id,
            trips, etapas, viajes_by_id, exp_data.preop, segmentos,
            exp_data.df_vars, exp_data.D1j, exp_data.D2j,
        ))
    columnas = [f.name for f in fields(RutaResumen)]
    if not filas:
        return pd.DataFrame(columns=columnas)
    return pd.DataFrame([asdict(r) for r in filas])[columnas]


def estadisticos_tau(tabla_arcos: pd.DataFrame, tipo: str) -> dict:
    """min/max/media/mediana/% en zona ideal (o % tau==30 si A2) de un tipo."""
    sub = tabla_arcos[tabla_arcos["tipo"] == tipo]
    n = len(sub)
    if n == 0:
        return {"n": 0, "min": None, "max": None, "media": None,
                "mediana": None, "pct_ideal": None}
    return {
        "n": n,
        "min": float(sub["tau"].min()),
        "max": float(sub["tau"].max()),
        "media": float(sub["tau"].mean()),
        "mediana": float(sub["tau"].median()),
        "pct_ideal": float(100.0 * sub["dentro_zona_ideal"].mean()),
    }


def construir_resumen_cobertura(exp_data: ExperimentoData) -> dict:
    md = exp_data.resultado_md
    if exp_data.df_vars is not None:
        n_totales = len(exp_data.df_vars)
        n_cubiertos = int(exp_data.df_vars["cubierto"].sum())
    else:
        n_totales = exp_data.instancia.n_viajes
        n_cubiertos = n_totales - (md.get("n_sin_cubrir") or 0)

    n_sin_cubrir = md.get("n_sin_cubrir")
    if n_sin_cubrir is None:
        n_sin_cubrir = n_totales - n_cubiertos

    return {
        "n_viajes_totales": n_totales,
        "n_cubiertos": n_cubiertos,
        "n_sin_cubrir": n_sin_cubrir,
        "pct_cobertura": (100.0 * n_cubiertos / n_totales) if n_totales else float("nan"),
        "n_rutas": int(exp_data.df_rutas["ruta_id"].nunique()),
        "n_vehiculos": md.get("n_vehiculos"),
        "objetivo": md.get("objetivo"),
        "cota": md.get("cota"),
        "gap": md.get("gap"),
        "estado": md.get("estado"),
        "tiempo_s": md.get("tiempo_s"),
    }


@dataclass(frozen=True)
class ResumenExperimento:
    exp_id: str
    instancia: str
    n_viajes_totales: int
    n_cubiertos: int
    n_sin_cubrir: int
    pct_cobertura: float
    n_rutas: int
    n_vehiculos: int | None
    objetivo: float | None
    cota: float | None
    gap: float | None
    estado: str | None
    tiempo_s: float | None
    D1j: float
    D2j: float
    n_A1: int
    tau_A1_min: float | None
    tau_A1_max: float | None
    tau_A1_media: float | None
    tau_A1_mediana: float | None
    tau_A1_pct_ideal: float | None
    n_A2: int
    tau_A2_min: float | None
    tau_A2_max: float | None
    tau_A2_media: float | None
    tau_A2_mediana: float | None
    tau_A2_pct_exacto30: float | None
    n_A3: int
    tau_A3_min: float | None
    tau_A3_max: float | None
    tau_A3_media: float | None
    tau_A3_mediana: float | None
    tau_A3_pct_ideal: float | None
    n_rutas_cortas: int
    n_rutas_largas: int
    dur_media_cortas_min: float | None
    dur_media_largas_min: float | None
    n_rutas_penalizacion_w7: int
    n_rutas_penalizacion_w8: int


def construir_resumen_experimento(
    exp_data: ExperimentoData,
    tabla_arcos: pd.DataFrame,
    tabla_rutas: pd.DataFrame,
) -> ResumenExperimento:
    cobertura = construir_resumen_cobertura(exp_data)
    st_a1 = estadisticos_tau(tabla_arcos, "A1")
    st_a2 = estadisticos_tau(tabla_arcos, "A2")
    st_a3 = estadisticos_tau(tabla_arcos, "A3")

    mask_corta = tabla_rutas["clasificacion"] == "corta"
    mask_larga = tabla_rutas["clasificacion"] == "larga"
    dur_cortas = tabla_rutas.loc[mask_corta, "dur_reloj_min"]
    dur_largas = tabla_rutas.loc[mask_larga, "dur_reloj_min"]
    n_pen_w7 = int((mask_corta & tabla_rutas["penalizacion_activa"]).sum())
    n_pen_w8 = int((mask_larga & tabla_rutas["penalizacion_activa"]).sum())

    return ResumenExperimento(
        exp_id=exp_data.cfg.exp_id,
        instancia=exp_data.cfg.label_instancia,
        n_viajes_totales=cobertura["n_viajes_totales"],
        n_cubiertos=cobertura["n_cubiertos"],
        n_sin_cubrir=cobertura["n_sin_cubrir"],
        pct_cobertura=cobertura["pct_cobertura"],
        n_rutas=cobertura["n_rutas"],
        n_vehiculos=cobertura["n_vehiculos"],
        objetivo=cobertura["objetivo"],
        cota=cobertura["cota"],
        gap=cobertura["gap"],
        estado=cobertura["estado"],
        tiempo_s=cobertura["tiempo_s"],
        D1j=exp_data.D1j,
        D2j=exp_data.D2j,
        n_A1=st_a1["n"], tau_A1_min=st_a1["min"], tau_A1_max=st_a1["max"],
        tau_A1_media=st_a1["media"], tau_A1_mediana=st_a1["mediana"],
        tau_A1_pct_ideal=st_a1["pct_ideal"],
        n_A2=st_a2["n"], tau_A2_min=st_a2["min"], tau_A2_max=st_a2["max"],
        tau_A2_media=st_a2["media"], tau_A2_mediana=st_a2["mediana"],
        tau_A2_pct_exacto30=st_a2["pct_ideal"],
        n_A3=st_a3["n"], tau_A3_min=st_a3["min"], tau_A3_max=st_a3["max"],
        tau_A3_media=st_a3["media"], tau_A3_mediana=st_a3["mediana"],
        tau_A3_pct_ideal=st_a3["pct_ideal"],
        n_rutas_cortas=int(mask_corta.sum()),
        n_rutas_largas=int(mask_larga.sum()),
        dur_media_cortas_min=float(dur_cortas.mean()) if len(dur_cortas) else None,
        dur_media_largas_min=float(dur_largas.mean()) if len(dur_largas) else None,
        n_rutas_penalizacion_w7=n_pen_w7,
        n_rutas_penalizacion_w8=n_pen_w8,
    )


def procesar_experimento(
    cfg: ExperimentoInput,
) -> tuple[pd.DataFrame, pd.DataFrame, ResumenExperimento]:
    exp_data = cargar_experimento(cfg)
    tabla_arcos = construir_tabla_arcos(exp_data)
    tabla_rutas = construir_tabla_rutas(exp_data)
    resumen = construir_resumen_experimento(exp_data, tabla_arcos, tabla_rutas)
    return tabla_arcos, tabla_rutas, resumen


def exportar_resultados(
    resumenes: list[ResumenExperimento],
    tablas_arcos: list[pd.DataFrame],
    tablas_rutas: list[pd.DataFrame],
    outdir: Path,
) -> None:
    outdir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([asdict(r) for r in resumenes]).to_csv(
        outdir / "resumen_experimentos.csv", index=False)
    pd.concat(tablas_arcos, ignore_index=True).to_csv(
        outdir / "detalle_arcos.csv", index=False)
    pd.concat(tablas_rutas, ignore_index=True).to_csv(
        outdir / "detalle_rutas.csv", index=False)
    print(f"Resultados exportados en: {outdir}")


# ---------------------------------------------------------------------------
# Registro de experimentos de la tesis (E150-E154, batch B011)
# ---------------------------------------------------------------------------

def _sol(exp_dir: str, run_dir: str, inst_file: str) -> tuple[Path, Path, Path, Path]:
    base = EXPERIMENTOS_DIR / exp_dir / run_dir
    soluciones = base / "soluciones"
    return (
        soluciones / f"run_0001_instance_{inst_file}.csv",
        soluciones / f"run_0001_instance_{inst_file}_variables.csv",
        soluciones / f"run_0001_instance_{inst_file}.md",
        base / "config_resuelta.json",
    )


# Nota: el primer argumento de _sol() es el nombre real de la carpeta en
# resultados/ (ya renombrada a la numeración nueva del repo, E54/E55/E56/E57/E01).
# La etiqueta que usa ExperimentoInput (exp_id) se mantiene en la numeración
# VIEJA (E150-E154) a propósito: es la que ya está grabada como dato en
# analisis/rutas/*.csv (generados en una corrida previa) y la que consume
# src/graficos_analisis_tikz.py — cambiarla aquí sin regenerar esos CSV y ese
# script dejaría todo desincronizado. Correspondencia: E150→E54, E151→E55,
# E152→E56, E153→E57, E154→E01.
_E150 = _sol("E54_c4_mf3_norel90_bc30_savesol", "run_20260701_133418", "C4")
_E151 = _sol("E55_c6_mf3_norel90_bc30_savesol", "run_20260701_153420", "C6")
_E152 = _sol("E56_c4c6_mf3_norel90_bc30_savesol", "run_20260701_173422", "C4_C6")
_E153 = _sol("E57_c1c2_mf3_norel90_bc30_savesol", "run_20260701_193424", "C1_C2")
_E154 = _sol("E01_c1c2_mf3_norel240_bc60_savesol", "run_20260701_213521", "C1_C2")

EXPERIMENTOS_TESIS: list[ExperimentoInput] = [
    ExperimentoInput("E150", "C4", INSTANCIAS_DIR / "instance_C4.txt", *_E150),
    ExperimentoInput("E151", "C6", INSTANCIAS_DIR / "instance_C6.txt", *_E151),
    ExperimentoInput("E152", "C4_C6", INSTANCIAS_DIR / "instance_C4_C6.txt", *_E152),
    ExperimentoInput("E153", "C1_C2", INSTANCIAS_DIR / "instance_C1_C2.txt", *_E153),
    ExperimentoInput("E154", "C1_C2", INSTANCIAS_DIR / "instance_C1_C2.txt", *_E154),
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--outdir", type=Path, default=REPO_ROOT / "analisis" / "rutas",
        help="Directorio de salida para los CSV de métricas.")
    parser.add_argument(
        "--solo", nargs="*", default=None,
        help="Filtrar por exp_id (ej. --solo E150 E151). Por defecto corre todos.")
    args = parser.parse_args()

    experimentos = EXPERIMENTOS_TESIS
    if args.solo:
        ids = set(args.solo)
        experimentos = [e for e in experimentos if e.exp_id in ids]

    resumenes: list[ResumenExperimento] = []
    tablas_arcos: list[pd.DataFrame] = []
    tablas_rutas: list[pd.DataFrame] = []
    for cfg in experimentos:
        print(f"Procesando {cfg.exp_id} ({cfg.label_instancia})...")
        tabla_arcos, tabla_rutas, resumen = procesar_experimento(cfg)
        tablas_arcos.append(tabla_arcos)
        tablas_rutas.append(tabla_rutas)
        resumenes.append(resumen)

    exportar_resultados(resumenes, tablas_arcos, tablas_rutas, args.outdir)


if __name__ == "__main__":
    main()
