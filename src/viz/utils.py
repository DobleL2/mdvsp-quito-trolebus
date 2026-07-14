"""Utilidades compartidas entre los scripts de visualización MD-VSP."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

# ---------------------------------------------------------------------------
# Paletas de color centralizadas
# ---------------------------------------------------------------------------
ETAPA_COLOR: dict[int, str] = {0: "#4C72B0", 1: "#DD8452", 2: "#55A868", 3: "#C44E52"}
TIPO_COLOR: dict[int, str]  = {0: "#777777", 1: "#4C72B0", 2: "#DD8452", 3: "#55A868", 4: "#8172B2"}
TIPO_LABEL: dict[int, str]  = {1: "A₁ (directa)", 2: "A₂ (descanso)", 3: "A₃ (relevo)"}
DEP_COLOR: dict[str, str]   = {"s_0": "#2166AC", "s_1": "#4DAC26", "s_2": "#D6604D"}

# ---------------------------------------------------------------------------
# Carga de instancia
# ---------------------------------------------------------------------------

def parsear_instancia(path: Path) -> pd.DataFrame:
    """Parsea archivo de instancia .txt y devuelve DataFrame de viajes.

    Columnas: viaje_id, a_min, b_min, depot, linea
    """
    viajes = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            parts = line.split()
            if len(parts) == 5 and parts[1].count(':') == 1:
                try:
                    vid   = int(parts[0])
                    hm_a  = parts[1].split(':')
                    hm_b  = parts[2].split(':')
                    a_min = int(hm_a[0]) * 60 + int(hm_a[1])
                    b_min = int(hm_b[0]) * 60 + int(hm_b[1])
                    depot = int(parts[3])
                    linea = int(parts[4])
                    viajes.append((vid, a_min, b_min, depot, linea))
                except ValueError:
                    pass
    return pd.DataFrame(viajes, columns=["viaje_id", "a_min", "b_min", "depot", "linea"])


# ---------------------------------------------------------------------------
# Carga de resultados de un run
# ---------------------------------------------------------------------------

def _nombre_instancia(run_dir: Path) -> str:
    """Infiere el nombre base de la instancia a partir de los archivos en soluciones/."""
    sol_dir = run_dir / "soluciones"
    csvs = [f for f in sol_dir.glob("run_*_variables.csv")]
    if not csvs:
        raise FileNotFoundError(f"No se encontró ningún CSV de variables en {sol_dir}")
    # Tomar el primero disponible (normalmente run_0001_<instancia>_variables.csv)
    return csvs[0].name.replace("_variables.csv", "").split("_", 1)[1]  # quita "run_XXXX_"


def cargar_rutas(run_dir: Path) -> pd.DataFrame:
    """Carga CSV de rutas del run, agrega columna 'deposito' y filtra nodos reales.

    Columnas: ruta_id, posicion, nodo, etapa, deposito, viaje_id
    """
    sol_dir = run_dir / "soluciones"
    csvs = [f for f in sol_dir.glob("run_*.csv") if "_variables" not in f.name]
    if not csvs:
        raise FileNotFoundError(f"No se encontró CSV de rutas en {sol_dir}")
    df = pd.read_csv(csvs[0])
    dep_map = df[df["posicion"] == 0].set_index("ruta_id")["nodo"].rename("deposito")
    df = df.merge(dep_map, on="ruta_id")
    mask = ~df["nodo"].astype(str).str.startswith(("s_", "t_"))
    df_trips = df[mask].copy()
    df_trips["viaje_id"] = df_trips["nodo"].astype(int)
    df_trips["etapa"] = df_trips["etapa"].astype("Int64")
    return df_trips


def cargar_variables(run_dir: Path) -> pd.DataFrame:
    """Carga CSV de variables de decisión del run."""
    sol_dir = run_dir / "soluciones"
    csvs = list(sol_dir.glob("run_*_variables.csv"))
    if not csvs:
        raise FileNotFoundError(f"No se encontró CSV de variables en {sol_dir}")
    return pd.read_csv(csvs[0])


def uncovered_set(vars_df: pd.DataFrame) -> set[int]:
    """Devuelve el conjunto de viaje_id no cubiertos."""
    return set(vars_df[vars_df["cubierto"] == 0]["viaje_id"].astype(int))


# ---------------------------------------------------------------------------
# Guardado de figuras
# ---------------------------------------------------------------------------

def guardar(fig: plt.Figure, out_dir: Path, nombre: str, dpi: int = 150) -> None:
    """Guarda la figura y cierra el objeto matplotlib."""
    out_dir.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_dir / nombre, dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    print(f"  Guardado: {nombre}")
