"""Tests de funciones lógicas extraídas de los visualizadores."""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from viz.variables import (
    _calcular_eps_totales,
    _cdf_cobertura,
    _get_transiciones,
)
from viz.asignacion import _enriquecer, _ordenar_rutas


# ===========================================================================
# _get_transiciones
# ===========================================================================

class TestGetTransiciones:
    def _df(self, ruta_id, posiciones, P_vals, T_vals):
        return pd.DataFrame({
            "ruta_id":         [ruta_id] * len(posiciones),
            "posicion_en_ruta": posiciones,
            "P":               P_vals,
            "T":               T_vals,
            "cubierto":        [1] * len(posiciones),
        })

    def test_gt_detecta_cambio_etapa(self):
        df = self._df(1, [1, 2, 3, 4, 5], [0, 0, 1, 1, 2], [100, 200, 300, 400, 500])
        result = _get_transiciones(df)
        assert len(result) == 2
        assert set(result["from_stage"]) == {0, 1}
        assert set(result["to_stage"])   == {1, 2}

    def test_gt_sin_transiciones(self):
        df = self._df(1, [1, 2, 3], [0, 0, 0], [100, 200, 300])
        result = _get_transiciones(df)
        assert len(result) == 0

    def test_gt_columnas_esperadas(self):
        df = self._df(1, [1, 2], [0, 1], [100, 200])
        result = _get_transiciones(df)
        assert list(result.columns) == ["ruta_id", "from_stage", "to_stage", "T_trans"]

    def test_gt_t_trans_es_promedio(self):
        df = self._df(1, [1, 2], [0, 1], [100.0, 200.0])
        result = _get_transiciones(df)
        assert result["T_trans"].iloc[0] == pytest.approx(150.0)

    def test_gt_ignora_no_cubiertos(self):
        df = pd.DataFrame({
            "ruta_id": [1, 1],
            "posicion_en_ruta": [1, 2],
            "P": [0, 1],
            "T": [100, 200],
            "cubierto": [0, 0],
        })
        result = _get_transiciones(df)
        assert len(result) == 0


# ===========================================================================
# _calcular_eps_totales
# ===========================================================================

class TestCalcularEpsTotales:
    def _df_vars(self, n_cubiertos=2, eps_val=0.0, neg_eps=False):
        eps_cols = {f"eps_w{w}_h{h}": ((-1 if neg_eps else 1) * eps_val)
                    for w in range(9) for h in range(1, 4)}
        rows = []
        for i in range(n_cubiertos):
            rows.append({"viaje_id": i, "cubierto": 1, **eps_cols})
        rows.append({"viaje_id": 99, "cubierto": 0, **{k: 5.0 for k in eps_cols}})
        return pd.DataFrame(rows)

    def test_cet_9_columnas_resultado(self):
        df = self._df_vars()
        result = _calcular_eps_totales(df)
        assert list(result.columns) == [f"w{w}" for w in range(9)]

    def test_cet_usa_valor_absoluto(self):
        df = self._df_vars(n_cubiertos=1, eps_val=5.0, neg_eps=True)
        result = _calcular_eps_totales(df)
        assert (result >= 0).all().all()

    def test_cet_solo_cubiertos(self):
        df = self._df_vars(n_cubiertos=2)
        result = _calcular_eps_totales(df)
        assert len(result) == 2

    def test_cet_eps_cero(self):
        df = self._df_vars(n_cubiertos=3, eps_val=0.0)
        result = _calcular_eps_totales(df)
        assert (result == 0).all().all()


# ===========================================================================
# _cdf_cobertura
# ===========================================================================

class TestCdfCobertura:
    def _trips(self, a_mins):
        return pd.DataFrame({
            "viaje_id": list(range(len(a_mins))),
            "a_min":    a_mins,
        }).sort_values("a_min").reset_index(drop=True)

    def test_cc_cobertura_completa(self):
        trips = self._trips([300, 330, 360])
        xs, ys = _cdf_cobertura(set(), trips, len(trips))
        assert ys[-1] == pytest.approx(100.0)

    def test_cc_sin_viajes_cubiertos(self):
        trips = self._trips([300, 330, 360])
        xs, ys = _cdf_cobertura({0, 1, 2}, trips, len(trips))
        assert ys[-1] == pytest.approx(0.0)

    def test_cc_monotona_creciente(self):
        trips = self._trips([300, 330, 360, 400, 450])
        xs, ys = _cdf_cobertura({2}, trips, len(trips))
        assert all(ys[i] <= ys[i + 1] for i in range(len(ys) - 1))

    def test_cc_longitud_igual_a_viajes(self):
        trips = self._trips([300, 360, 420])
        xs, ys = _cdf_cobertura(set(), trips, len(trips))
        assert len(xs) == len(trips)
        assert len(ys) == len(trips)

    def test_cc_xs_son_a_min(self):
        trips = self._trips([300, 330, 360])
        xs, _ = _cdf_cobertura(set(), trips, len(trips))
        assert xs == [300, 330, 360]


# ===========================================================================
# _enriquecer (visualizar_asignacion_c)
# ===========================================================================

class TestEnriquecer:
    def _trips(self):
        return pd.DataFrame({
            "viaje_id": [10, 15, 20],
            "a_min":    [300, 360, 480],
            "b_min":    [345, 390, 510],
            "depot":    [0, 1, 0],
            "linea":    [1, 0, 1],
        })

    def _rutas(self):
        return pd.DataFrame({
            "ruta_id":  [1, 1, 2],
            "posicion": [1, 2, 1],
            "nodo":     [10, 15, 20],
            "etapa":    [0, 1, 0],
            "deposito": ["s_0", "s_0", "s_1"],
            "viaje_id": [10, 15, 20],
        })

    def test_enr_agrega_dur(self):
        df = _enriquecer(self._rutas(), self._trips())
        assert "dur" in df.columns
        fila = df[df["viaje_id"] == 10].iloc[0]
        assert fila["dur"] == 45  # 345 - 300

    def test_enr_agrega_a_min(self):
        df = _enriquecer(self._rutas(), self._trips())
        assert "a_min" in df.columns

    def test_enr_viaje_sin_match(self):
        rutas = self._rutas().copy()
        rutas.loc[0, "viaje_id"] = 999  # no existe en trips
        df = _enriquecer(rutas, self._trips())
        fila = df[df["viaje_id"] == 999]
        assert pd.isna(fila["dur"].iloc[0])


# ===========================================================================
# _ordenar_rutas (visualizar_asignacion_c)
# ===========================================================================

class TestOrdenarRutas:
    def _df(self):
        return pd.DataFrame({
            "ruta_id":  [1, 1, 2, 2, 3, 3],
            "deposito": ["s_0", "s_0", "s_1", "s_1", "s_0", "s_0"],
            "a_min":    [360,   400,   300,   320,   300,   340],
        })

    def test_or_agrupa_por_deposito(self):
        df = self._df()
        orden = _ordenar_rutas(df)
        # Las rutas 1 y 3 (s_0) deben aparecer antes que la ruta 2 (s_1)
        idx_s1 = orden.index(2)  # ruta 2 es s_1
        for r in [1, 3]:
            assert orden.index(r) < idx_s1

    def test_or_ordena_por_hora_dentro_deposito(self):
        df = self._df()
        orden = _ordenar_rutas(df)
        # Dentro de s_0: ruta 3 empieza a 300, ruta 1 empieza a 360
        s0_rutas = [r for r in orden if r in [1, 3]]
        assert s0_rutas == [3, 1]

    def test_or_retorna_lista(self):
        df = self._df()
        assert isinstance(_ordenar_rutas(df), list)

    def test_or_incluye_todas_las_rutas(self):
        df = self._df()
        assert set(_ordenar_rutas(df)) == {1, 2, 3}
