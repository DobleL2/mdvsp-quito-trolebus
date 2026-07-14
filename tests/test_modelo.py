"""Tests de _extraer_rutas — única subfunción de resolver_modelo_v4 testeable sin Gurobi."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from mdvsp.modelo import _extraer_rutas


# Nodos de depósito según construir_grafo_v4.nodo_fuente/nodo_sumidero
S0, T0 = "s_0", "t_0"
S1, T1 = "s_1", "t_1"


class TestExtraerRutas:
    def test_er_sin_arcos_retorna_lista_vacia(self):
        assert _extraer_rutas([0], set()) == []

    def test_er_retorna_lista(self):
        arcos = {(S0, 5, 0, 0), (5, T0, 0, 4)}
        assert isinstance(_extraer_rutas([0], arcos), list)

    def test_er_un_viaje(self):
        arcos = {(S0, 5, 0, 0), (5, T0, 0, 4)}
        rutas = _extraer_rutas([0], arcos)
        assert rutas == [[S0, 5, T0]]

    def test_er_dos_viajes_consecutivos(self):
        arcos = {(S0, 5, 0, 0), (5, 10, 0, 1), (10, T0, 0, 4)}
        rutas = _extraer_rutas([0], arcos)
        assert rutas == [[S0, 5, 10, T0]]

    def test_er_dos_depositos(self):
        arcos = {
            (S0, 5, 0, 0), (5, T0, 0, 4),
            (S1, 10, 1, 0), (10, T1, 1, 4),
        }
        rutas = _extraer_rutas([0, 1], arcos)
        assert len(rutas) == 2

    def test_er_dos_rutas_mismo_deposito(self):
        arcos = {
            (S0, 5, 0, 0), (5, T0, 0, 4),
            (S0, 10, 0, 0), (10, T0, 0, 4),
        }
        rutas = _extraer_rutas([0], arcos)
        assert len(rutas) == 2

    def test_er_nodo_inicio_es_fuente(self):
        arcos = {(S0, 5, 0, 0), (5, T0, 0, 4)}
        rutas = _extraer_rutas([0], arcos)
        assert rutas[0][0] == S0

    def test_er_nodo_fin_es_sumidero(self):
        arcos = {(S0, 5, 0, 0), (5, T0, 0, 4)}
        rutas = _extraer_rutas([0], arcos)
        assert rutas[0][-1] == T0
