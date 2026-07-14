"""Tests de utils_visualizacion.py — módulo centralizado Tier 1."""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # backend sin ventana para CI/headless

import matplotlib.pyplot as plt
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from viz.utils import (
    ETAPA_COLOR,
    TIPO_COLOR,
    TIPO_LABEL,
    DEP_COLOR,
    cargar_rutas,
    cargar_variables,
    guardar,
    parsear_instancia,
    uncovered_set,
)


# ===========================================================================
# parsear_instancia
# ===========================================================================

class TestParsearInstancia:
    def test_pi_devuelve_5_columnas(self, instancia_txt):
        df = parsear_instancia(instancia_txt)
        assert list(df.columns) == ["viaje_id", "a_min", "b_min", "depot", "linea"]

    def test_pi_cantidad_viajes(self, instancia_txt):
        df = parsear_instancia(instancia_txt)
        assert len(df) == 5

    def test_pi_convierte_hhmm_a_minutos(self, instancia_txt):
        df = parsear_instancia(instancia_txt)
        assert df.loc[df["viaje_id"] == 0, "a_min"].iloc[0] == 300   # 05:00
        assert df.loc[df["viaje_id"] == 1, "a_min"].iloc[0] == 330   # 05:30
        assert df.loc[df["viaje_id"] == 0, "b_min"].iloc[0] == 345   # 05:45

    def test_pi_ignora_comentarios(self, instancia_txt_con_ruido):
        df = parsear_instancia(instancia_txt_con_ruido)
        assert len(df) == 2

    def test_pi_ignora_lineas_vacias(self, instancia_txt_con_ruido):
        df = parsear_instancia(instancia_txt_con_ruido)
        assert all(pd.notna(df["viaje_id"]))

    def test_pi_ignora_formato_invalido(self, instancia_txt_con_ruido):
        df = parsear_instancia(instancia_txt_con_ruido)
        assert len(df) == 2  # "MALO" y "sin formato correcto esto" ignoradas

    def test_pi_archivo_no_existe(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            parsear_instancia(tmp_path / "no_existe.txt")

    def test_pi_archivo_vacio(self, instancia_txt_vacia):
        df = parsear_instancia(instancia_txt_vacia)
        assert len(df) == 0
        assert list(df.columns) == ["viaje_id", "a_min", "b_min", "depot", "linea"]

    def test_pi_tipos_son_int64(self, instancia_txt):
        df = parsear_instancia(instancia_txt)
        for col in ["viaje_id", "a_min", "b_min", "depot", "linea"]:
            assert df[col].dtype == "int64", f"Columna '{col}' debería ser int64"


# ===========================================================================
# uncovered_set
# ===========================================================================

class TestUncoveredSet:
    def test_us_basico(self):
        df = pd.DataFrame({"viaje_id": [0, 1, 2, 3], "cubierto": [1, 0, 1, 0]})
        assert uncovered_set(df) == {1, 3}

    def test_us_todos_cubiertos(self):
        df = pd.DataFrame({"viaje_id": [0, 1, 2], "cubierto": [1, 1, 1]})
        assert uncovered_set(df) == set()

    def test_us_ninguno_cubierto(self):
        df = pd.DataFrame({"viaje_id": [10, 20, 30], "cubierto": [0, 0, 0]})
        assert uncovered_set(df) == {10, 20, 30}

    def test_us_dataframe_vacio(self):
        df = pd.DataFrame({"viaje_id": [], "cubierto": []})
        assert uncovered_set(df) == set()

    def test_us_retorna_set_de_int(self):
        df = pd.DataFrame({"viaje_id": [5, 7], "cubierto": [0, 0]})
        result = uncovered_set(df)
        assert isinstance(result, set)
        assert all(isinstance(v, int) for v in result)

    def test_us_columna_cubierto_faltante(self):
        df = pd.DataFrame({"viaje_id": [0, 1]})
        with pytest.raises(KeyError):
            uncovered_set(df)


# ===========================================================================
# cargar_rutas
# ===========================================================================

class TestCargarRutas:
    def test_cr_columnas_esperadas(self, run_dir_con_rutas):
        df = cargar_rutas(run_dir_con_rutas)
        for col in ["ruta_id", "posicion", "nodo", "etapa", "deposito", "viaje_id"]:
            assert col in df.columns, f"Columna '{col}' ausente"

    def test_cr_filtra_nodos_s(self, run_dir_con_rutas):
        df = cargar_rutas(run_dir_con_rutas)
        assert not df["nodo"].astype(str).str.startswith("s_").any()

    def test_cr_filtra_nodos_t(self, run_dir_con_rutas):
        df = cargar_rutas(run_dir_con_rutas)
        assert not df["nodo"].astype(str).str.startswith("t_").any()

    def test_cr_agrega_deposito_correcto(self, run_dir_con_rutas):
        df = cargar_rutas(run_dir_con_rutas)
        ruta1 = df[df["ruta_id"] == 1]
        assert (ruta1["deposito"] == "s_0").all()
        ruta2 = df[df["ruta_id"] == 2]
        assert (ruta2["deposito"] == "s_1").all()

    def test_cr_viaje_id_es_int(self, run_dir_con_rutas):
        df = cargar_rutas(run_dir_con_rutas)
        assert pd.api.types.is_integer_dtype(df["viaje_id"])

    def test_cr_no_existe_csv(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            cargar_rutas(tmp_path)  # no hay subcarpeta soluciones/


# ===========================================================================
# cargar_variables
# ===========================================================================

class TestCargarVariables:
    def test_cv_carga_sin_error(self, run_dir_con_variables):
        df = cargar_variables(run_dir_con_variables)
        assert len(df) > 0

    def test_cv_columna_cubierto_presente(self, run_dir_con_variables):
        df = cargar_variables(run_dir_con_variables)
        assert "cubierto" in df.columns

    def test_cv_columna_viaje_id_presente(self, run_dir_con_variables):
        df = cargar_variables(run_dir_con_variables)
        assert "viaje_id" in df.columns

    def test_cv_no_existe_csv(self, tmp_path):
        (tmp_path / "soluciones").mkdir()
        with pytest.raises(FileNotFoundError):
            cargar_variables(tmp_path)


# ===========================================================================
# guardar
# ===========================================================================

class TestGuardar:
    def _make_fig(self):
        fig, _ = plt.subplots()
        return fig

    def test_g_crea_archivo(self, tmp_path):
        fig = self._make_fig()
        guardar(fig, tmp_path, "test.png")
        assert (tmp_path / "test.png").exists()

    def test_g_crea_directorio_inexistente(self, tmp_path):
        fig = self._make_fig()
        nuevo = tmp_path / "subdir" / "anidado"
        guardar(fig, nuevo, "fig.png")
        assert nuevo.exists()
        assert (nuevo / "fig.png").exists()

    def test_g_cierra_figura(self, tmp_path):
        fig = self._make_fig()
        fig_num = fig.number
        guardar(fig, tmp_path, "cerrar.png")
        assert not plt.fignum_exists(fig_num)

    def test_g_imprime_nombre(self, tmp_path, capsys):
        fig = self._make_fig()
        guardar(fig, tmp_path, "mi_figura.png")
        captured = capsys.readouterr()
        assert "mi_figura.png" in captured.out


# ===========================================================================
# Constantes de paleta
# ===========================================================================

class TestConstantesPaleta:
    def test_etapa_color_keys(self):
        assert set(ETAPA_COLOR.keys()) == {0, 1, 2, 3}

    def test_tipo_color_keys(self):
        assert {0, 1, 2, 3, 4}.issubset(set(TIPO_COLOR.keys()))

    def test_tipo_label_keys(self):
        assert set(TIPO_LABEL.keys()) == {1, 2, 3}

    def test_dep_color_keys(self):
        assert set(DEP_COLOR.keys()) == {"s_0", "s_1", "s_2"}

    def test_colores_son_hex_validos(self):
        import re
        hex_re = re.compile(r"^#[0-9A-Fa-f]{6}$")
        todos = list(ETAPA_COLOR.values()) + list(TIPO_COLOR.values()) + list(DEP_COLOR.values())
        for c in todos:
            assert hex_re.match(c), f"Color inválido: {c}"
