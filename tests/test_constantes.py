"""Tests de constantes.py — regresión de naming de status del solver."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from mdvsp.constantes import (
    STATUS_CON_SOLUCION,
    STATUS_INFACTIBLE,
    STATUS_INTERRUMPIDO,
    STATUS_LIMITE,
    STATUS_OPTIMO,
    STATUS_SUBOPTIMO,
)


class TestConstantesStatus:
    def test_status_strings_no_vacios(self):
        for nombre, val in [
            ("STATUS_OPTIMO", STATUS_OPTIMO),
            ("STATUS_SUBOPTIMO", STATUS_SUBOPTIMO),
            ("STATUS_LIMITE", STATUS_LIMITE),
            ("STATUS_INTERRUMPIDO", STATUS_INTERRUMPIDO),
            ("STATUS_INFACTIBLE", STATUS_INFACTIBLE),
        ]:
            assert isinstance(val, str) and val, f"{nombre} debe ser str no vacío"

    def test_status_con_solucion_es_set(self):
        assert isinstance(STATUS_CON_SOLUCION, set)

    def test_status_con_solucion_contiene_todos_los_estados_validos(self):
        assert STATUS_OPTIMO      in STATUS_CON_SOLUCION
        assert STATUS_SUBOPTIMO   in STATUS_CON_SOLUCION
        assert STATUS_LIMITE      in STATUS_CON_SOLUCION
        assert STATUS_INTERRUMPIDO in STATUS_CON_SOLUCION

    def test_status_infactible_no_en_con_solucion(self):
        assert STATUS_INFACTIBLE not in STATUS_CON_SOLUCION

    def test_status_con_solucion_tiene_4_elementos(self):
        assert len(STATUS_CON_SOLUCION) == 4
