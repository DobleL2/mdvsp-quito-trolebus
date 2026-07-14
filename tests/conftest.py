"""Fixtures compartidas para la suite de tests del pipeline MD-VSP."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pandas as pd
import pytest


# ---------------------------------------------------------------------------
# Fixture: instancia .txt
# ---------------------------------------------------------------------------

INSTANCIA_CONTENIDO = textwrap.dedent("""\
    # Instancia demo — 5 viajes, 2 depósitos
    2 5 1

    # Depositos
    0 Recreo 3
    1 Labrador 2

    # Viajes
    0 05:00 05:45 0 1
    1 05:30 06:15 1 0
    2 06:00 06:30 0 1
    3 08:00 08:45 1 0
    4 10:00 10:20 0 1
""")


@pytest.fixture
def instancia_txt(tmp_path: Path) -> Path:
    """Archivo .txt de instancia mínima con 5 viajes válidos."""
    p = tmp_path / "instance_demo.txt"
    p.write_text(INSTANCIA_CONTENIDO, encoding="utf-8")
    return p


@pytest.fixture
def instancia_txt_con_ruido(tmp_path: Path) -> Path:
    """Instancia con comentarios, líneas vacías y líneas malformadas intercaladas."""
    contenido = textwrap.dedent("""\
        # Comentario al inicio

        # Otro comentario
        sin formato correcto esto
        0 05:00 05:45 0 1
        MALO
        1 06:00 06:30 1 0

    """)
    p = tmp_path / "instance_ruido.txt"
    p.write_text(contenido, encoding="utf-8")
    return p


@pytest.fixture
def instancia_txt_vacia(tmp_path: Path) -> Path:
    """Archivo sin ningún viaje (solo comentarios)."""
    p = tmp_path / "instance_vacia.txt"
    p.write_text("# Solo comentarios\n\n", encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
# Fixture: run_dir con CSV de rutas
# ---------------------------------------------------------------------------

RUTAS_CSV = textwrap.dedent("""\
    ruta_id,posicion,nodo,etapa
    1,0,s_0,
    1,1,10,0
    1,2,15,1
    1,3,t_0,
    2,0,s_1,
    2,1,20,0
    2,2,25,2
    2,3,t_1,
""")


@pytest.fixture
def run_dir_con_rutas(tmp_path: Path) -> Path:
    """Directorio de run con soluciones/run_0001_test.csv — incluye s_* y t_*."""
    sol = tmp_path / "soluciones"
    sol.mkdir()
    (sol / "run_0001_test.csv").write_text(RUTAS_CSV, encoding="utf-8")
    return tmp_path


# ---------------------------------------------------------------------------
# Fixture: run_dir con CSV de variables
# ---------------------------------------------------------------------------

def _fila_vars(viaje_id: int, cubierto: int, ruta_id="", pos="", T="", P="",
               y0="", y1="", y2="", y3="", r="", eps_val="0.0") -> str:
    eps = ",".join([eps_val] * 27)
    return f"{viaje_id},{cubierto},{ruta_id},{pos},{T},{P},{y0},{y1},{y2},{y3},{r},{eps}"


_EPS_HEADER = ",".join(f"eps_w{w}_h{h}" for w in range(9) for h in range(1, 4))
VARIABLES_HEADER = f"viaje_id,cubierto,ruta_id,posicion_en_ruta,T,P,y_0,y_1,y_2,y_3,r,{_EPS_HEADER}"
VARIABLES_CSV = "\n".join([
    VARIABLES_HEADER,
    _fila_vars(10, 1, "1.0", "1.0", "123.0", "0.0", "1.0", "0.0", "0.0", "0.0", "0.0"),
    _fila_vars(15, 1, "1.0", "2.0", "280.0", "1.0", "0.0", "1.0", "0.0", "0.0", "0.0"),
    _fila_vars(20, 0),
    _fila_vars(25, 1, "2.0", "2.0", "350.0", "2.0", "0.0", "0.0", "1.0", "0.0", "0.0"),
    "",
])


@pytest.fixture
def run_dir_con_variables(tmp_path: Path) -> Path:
    """Directorio de run con soluciones/run_0001_test_variables.csv."""
    sol = tmp_path / "soluciones"
    sol.mkdir()
    (sol / "run_0001_test_variables.csv").write_text(VARIABLES_CSV, encoding="utf-8")
    return tmp_path


# ---------------------------------------------------------------------------
# Fixture: DataFrames en memoria (sin disco)
# ---------------------------------------------------------------------------

@pytest.fixture
def vars_df_mixto() -> pd.DataFrame:
    """DataFrame de variables con mezcla de cubierto=0 y cubierto=1."""
    eps_cols = {f"eps_w{w}_h{h}": 0.0 for w in range(9) for h in range(1, 4)}
    rows = [
        {"viaje_id": 0, "cubierto": 1, "ruta_id": 1.0, "posicion_en_ruta": 1.0,
         "T": 100.0, "P": 0.0, "y_0": 1.0, "y_1": 0.0, "y_2": 0.0, "y_3": 0.0, "r": 0.0,
         **eps_cols},
        {"viaje_id": 1, "cubierto": 0, "ruta_id": None, "posicion_en_ruta": None,
         "T": None, "P": None, "y_0": None, "y_1": None, "y_2": None, "y_3": None, "r": None,
         **{k: None for k in eps_cols}},
        {"viaje_id": 2, "cubierto": 1, "ruta_id": 1.0, "posicion_en_ruta": 2.0,
         "T": 300.0, "P": 1.0, "y_0": 0.0, "y_1": 1.0, "y_2": 0.0, "y_3": 0.0, "r": 0.0,
         **eps_cols},
        {"viaje_id": 3, "cubierto": 0, "ruta_id": None, "posicion_en_ruta": None,
         "T": None, "P": None, "y_0": None, "y_1": None, "y_2": None, "y_3": None, "r": None,
         **{k: None for k in eps_cols}},
    ]
    return pd.DataFrame(rows)
