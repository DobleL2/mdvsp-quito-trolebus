"""Tests de las subfunciones privadas extraídas de warm_start_v4 (Tier 2)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from mdvsp.warm_start import (
    _leer_rutas_raw,
    _leer_variables_csv,
    _procesar_rutas_a_arcos,
    _tipo_arco_entre_viajes,
)


# ---------------------------------------------------------------------------
# Fixture local — CSV de variables con y/r siempre numéricos (realista)
# ---------------------------------------------------------------------------

@pytest.fixture
def variables_csv_path(tmp_path: Path) -> Path:
    """
    CSV que replica la salida real de exportar_solucion(): y y r siempre
    tienen valores numéricos, incluso para viajes no cubiertos.
    """
    eps_header = ",".join(f"eps_w{w}_h{h}" for w in range(9) for h in (1, 2, 3))
    eps_zeros  = ",".join(["0.0"] * 27)
    header = f"viaje_id,cubierto,ruta_id,posicion_en_ruta,T,P,y_0,y_1,y_2,y_3,r,{eps_header}"
    rows = [
        f"10,1,1.0,1.0,123.0,0,1.0,0.0,0.0,0.0,0.0,{eps_zeros}",
        f"15,1,1.0,2.0,280.0,1,0.0,1.0,0.0,0.0,0.0,{eps_zeros}",
        # viaje 20 no cubierto: T/P vacíos, y/r con cero numérico
        f"20,0,,,,,0.0,0.0,0.0,0.0,0.0,{eps_zeros}",
        f"25,1,2.0,2.0,350.0,2,0.0,0.0,1.0,0.0,0.0,{eps_zeros}",
    ]
    path = tmp_path / "variables_test.csv"
    path.write_text("\n".join([header] + rows), encoding="utf-8")
    return path


# ===========================================================================
# _tipo_arco_entre_viajes
# ===========================================================================

class TestTipoArcoEntreViajes:
    def test_tae_misma_etapa_0(self):
        assert _tipo_arco_entre_viajes(0, 0) == 1

    def test_tae_misma_etapa_1(self):
        assert _tipo_arco_entre_viajes(1, 1) == 1

    def test_tae_misma_etapa_2(self):
        assert _tipo_arco_entre_viajes(2, 2) == 1

    def test_tae_break_largo_0_a_1(self):
        assert _tipo_arco_entre_viajes(0, 1) == 2

    def test_tae_break_largo_2_a_3(self):
        assert _tipo_arco_entre_viajes(2, 3) == 2

    def test_tae_relevo_1_a_2(self):
        assert _tipo_arco_entre_viajes(1, 2) == 3

    @pytest.mark.parametrize("ei,ej", [(0, 2), (1, 0), (3, 4)])
    def test_tae_invalido_raises(self, ei, ej):
        with pytest.raises(ValueError):
            _tipo_arco_entre_viajes(ei, ej)


# ===========================================================================
# _leer_variables_csv
# ===========================================================================

class TestLeerVariablesCsv:
    def _cargar(self, variables_csv_path):
        return _leer_variables_csv(variables_csv_path)

    def test_lvc_n_ws_viajes(self, variables_csv_path):
        *_, n_cub, n_ws, N_ws = self._cargar(variables_csv_path)
        assert n_ws == 4

    def test_lvc_n_cubiertos(self, variables_csv_path):
        *_, n_cub, n_ws, N_ws = self._cargar(variables_csv_path)
        assert n_cub == 3  # viajes 10, 15, 25

    def test_lvc_N_ws(self, variables_csv_path):
        *_, n_cub, n_ws, N_ws = self._cargar(variables_csv_path)
        assert N_ws == {10, 15, 20, 25}

    def test_lvc_z_cubierto_es_cero(self, variables_csv_path):
        z_start, *_ = self._cargar(variables_csv_path)
        assert z_start[10] == 0.0

    def test_lvc_z_no_cubierto_es_uno(self, variables_csv_path):
        z_start, *_ = self._cargar(variables_csv_path)
        assert z_start[20] == 1.0

    def test_lvc_T_solo_cubiertos(self, variables_csv_path):
        _, T_start, *_ = self._cargar(variables_csv_path)
        assert 10 in T_start
        assert 20 not in T_start

    def test_lvc_T_valor(self, variables_csv_path):
        _, T_start, *_ = self._cargar(variables_csv_path)
        assert T_start[10] == pytest.approx(123.0)

    def test_lvc_y_start_largo(self, variables_csv_path):
        z_s, T_s, P_s, y_start, *_ = self._cargar(variables_csv_path)
        assert len(y_start) == 4 * 4  # 4 viajes × 4 etapas q∈{0,1,2,3}


# ===========================================================================
# _leer_rutas_raw
# ===========================================================================

class TestLeerRutasRaw:
    def _cargar(self, run_dir_con_rutas):
        path = run_dir_con_rutas / "soluciones" / "run_0001_test.csv"
        return _leer_rutas_raw(path)

    def test_lrr_retorna_dict(self, run_dir_con_rutas):
        result = self._cargar(run_dir_con_rutas)
        assert isinstance(result, dict)

    def test_lrr_dos_rutas(self, run_dir_con_rutas):
        result = self._cargar(run_dir_con_rutas)
        assert len(result) == 2

    def test_lrr_claves_son_str(self, run_dir_con_rutas):
        result = self._cargar(run_dir_con_rutas)
        assert all(isinstance(k, str) for k in result)

    def test_lrr_primer_viaje_ruta1(self, run_dir_con_rutas):
        result = self._cargar(run_dir_con_rutas)
        # índice 0 = s_0 (sin etapa), índice 1 = primer viaje real
        assert result["1"][1] == ("10", "0")

    def test_lrr_largo_ruta1(self, run_dir_con_rutas):
        result = self._cargar(run_dir_con_rutas)
        # s_0, trip10, trip15, t_0
        assert len(result["1"]) == 4


# ===========================================================================
# _procesar_rutas_a_arcos
# ===========================================================================

class TestProcesarRutasAArcos:
    """
    Rutas del fixture RUTAS_CSV:
      Ruta "1": s_0 → trip10(etapa0) → trip15(etapa1) → t_0
        A0=(s_0,10,0,0), etapa 0→1 → l=2 → A2=(10,15,0,2), A4=(15,t_0,0,4)
      Ruta "2": s_1 → trip20(etapa0) → trip25(etapa2) → t_1
        A0=(s_1,20,1,0), etapa 0→2 → INVÁLIDA (ValueError), A4=(25,t_1,1,4)
    Total: 6 intentos de arco, 5 válidos, 1 inválido (transición 0→2).
    """

    RUTAS_RAW = {
        "1": [("s_0", ""), ("10", "0"), ("15", "1"), ("t_0", "")],
        "2": [("s_1", ""), ("20", "0"), ("25", "2"), ("t_1", "")],
    }
    ARCOS_EXISTENTES = {
        ("s_0", 10, 0, 0),
        (10, 15, 0, 2),
        (15, "t_0", 0, 4),
        ("s_1", 20, 1, 0),
        (25, "t_1", 1, 4),
    }

    def _procesar(self, rutas_raw=None, arcos_existentes=None):
        rr = rutas_raw if rutas_raw is not None else self.RUTAS_RAW
        ae = arcos_existentes if arcos_existentes is not None else self.ARCOS_EXISTENTES
        return _procesar_rutas_a_arcos(rr, ae)

    def test_pra_n_arcos_ws(self):
        _, n_ws, n_val, n_inv, adv = self._procesar()
        assert n_ws == 6

    def test_pra_n_arcos_validos(self):
        _, n_ws, n_val, n_inv, adv = self._procesar()
        assert n_val == 5

    def test_pra_n_arcos_invalidos(self):
        _, n_ws, n_val, n_inv, adv = self._procesar()
        assert n_inv == 1

    def test_pra_advertencia_transicion(self):
        _, n_ws, n_val, n_inv, adv = self._procesar()
        assert len(adv) == 1

    def test_pra_x_start_arco_valido(self):
        x_start, *_ = self._procesar()
        assert x_start[("s_0", 10, 0, 0)] == 1.0

    def test_pra_x_start_arco_ausente_del_grafo(self):
        # A4 de ruta1 fuera de arcos_existentes → ese arco se cuenta como inválido
        ae_incompleto = {
            ("s_0", 10, 0, 0),
            (10, 15, 0, 2),
            # (15, "t_0", 0, 4) ausente
        }
        rutas_una = {"1": [("s_0", ""), ("10", "0"), ("15", "1"), ("t_0", "")]}
        _, n_ws, n_val, n_inv, _ = _procesar_rutas_a_arcos(rutas_una, ae_incompleto)
        assert n_inv == 1
        assert n_val == 2

    def test_pra_nodo_fuente_invalido(self):
        # Primer nodo sin prefijo s_ → ruta omitida, advertencia generada
        rutas_malo = {"3": [("NODO_MALO", ""), ("10", "0"), ("t_0", "")]}
        _, n_ws, n_val, n_inv, adv = _procesar_rutas_a_arcos(rutas_malo, set())
        assert len(adv) == 1
        assert n_ws == 0
