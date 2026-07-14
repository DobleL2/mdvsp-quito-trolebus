"""Tests de leer_instancia_v2 — Tier 3: parseo de instancias sin dependencias externas."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from mdvsp.instancia import (
    Viaje,
    _detectar_seccion,
    _hhmm_a_min,
    _min_a_hhmm,
    leer_instancia,
)


# ===========================================================================
# _hhmm_a_min
# ===========================================================================

class TestHhmmAMin:
    def test_ham_medianoche(self):
        assert _hhmm_a_min("00:00") == 0

    def test_ham_hora_exacta(self):
        assert _hhmm_a_min("05:00") == 300

    def test_ham_con_minutos(self):
        assert _hhmm_a_min("05:30") == 330

    def test_ham_tarde(self):
        assert _hhmm_a_min("22:46") == 1366

    def test_ham_formato_invalido_raises(self):
        with pytest.raises(ValueError):
            _hhmm_a_min("5:00:00")


# ===========================================================================
# _min_a_hhmm
# ===========================================================================

class TestMinAHhmm:
    def test_mah_medianoche(self):
        assert _min_a_hhmm(0) == "00:00"

    def test_mah_hora_exacta(self):
        assert _min_a_hhmm(300) == "05:00"

    def test_mah_con_minutos(self):
        assert _min_a_hhmm(330) == "05:30"

    def test_mah_relleno_cero(self):
        assert _min_a_hhmm(61) == "01:01"

    @pytest.mark.parametrize("hhmm", ["05:00", "22:46", "00:01", "12:30"])
    def test_mah_roundtrip(self, hhmm):
        assert _min_a_hhmm(_hhmm_a_min(hhmm)) == hhmm


# ===========================================================================
# Viaje
# ===========================================================================

class TestViaje:
    def _make(self, a_min: int, b_min: int) -> Viaje:
        return Viaje(id=0, a=a_min, b=b_min, deposito_origen=0, deposito_destino=0)

    def test_vj_duracion(self):
        assert self._make(300, 345).d == 45

    def test_vj_tau_positivo(self):
        vi = self._make(300, 345)
        vj = self._make(360, 390)
        assert vi.tau(vj) == 15  # 360 − 345

    def test_vj_tau_negativo(self):
        vi = self._make(360, 390)
        vj = self._make(300, 345)
        assert vi.tau(vj) < 0

    def test_vj_tau_cero(self):
        vi = self._make(300, 345)
        vj = self._make(345, 390)
        assert vi.tau(vj) == 0


# ===========================================================================
# _detectar_seccion
# ===========================================================================

class TestDetectarSeccion:
    def test_ds_instancia(self):
        assert _detectar_seccion("instancia") == "instancia"

    def test_ds_depositos(self):
        assert _detectar_seccion("depositos") == "depositos"

    def test_ds_viajes(self):
        assert _detectar_seccion("viajes") == "viajes"

    def test_ds_estructura_ruta(self):
        assert _detectar_seccion("estructura de ruta") == "estructura_ruta"

    def test_ds_desconocido_retorna_none(self):
        assert _detectar_seccion("comentario random") is None


# ===========================================================================
# leer_instancia
# ===========================================================================

class TestLeerInstancia:
    def test_li_n_depositos(self, instancia_txt):
        assert leer_instancia(instancia_txt).n_depositos == 2

    def test_li_n_viajes(self, instancia_txt):
        assert leer_instancia(instancia_txt).n_viajes == 5

    def test_li_deposito_0_nombre(self, instancia_txt):
        assert leer_instancia(instancia_txt).depositos[0].nombre == "Recreo"

    def test_li_deposito_1_nombre(self, instancia_txt):
        assert leer_instancia(instancia_txt).depositos[1].nombre == "Labrador"

    def test_li_deposito_0_capacidad(self, instancia_txt):
        assert leer_instancia(instancia_txt).depositos[0].capacidad == 3

    def test_li_deposito_1_capacidad(self, instancia_txt):
        assert leer_instancia(instancia_txt).depositos[1].capacidad == 2

    def test_li_viaje_0_a(self, instancia_txt):
        assert leer_instancia(instancia_txt).viajes[0].a == 300  # 05:00

    def test_li_viaje_0_b(self, instancia_txt):
        assert leer_instancia(instancia_txt).viajes[0].b == 345  # 05:45

    def test_li_viaje_0_d(self, instancia_txt):
        assert leer_instancia(instancia_txt).viajes[0].d == 45

    def test_li_archivo_no_existe_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            leer_instancia(tmp_path / "no_existe.txt")

    def test_li_sin_viajes_raises(self, instancia_txt_vacia):
        with pytest.raises(ValueError):
            leer_instancia(instancia_txt_vacia)

    def test_li_estructura_ruta_none(self, instancia_txt):
        assert leer_instancia(instancia_txt).estructura_ruta is None
