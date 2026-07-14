"""Tests de construir_grafo_v4 — Tier 3: grafo y funciones de costo sin Gurobi."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from mdvsp.grafo import (
    ParametrosGrafo,
    arcos_por_tipo,
    construir_grafo,
    costo_arco,
    nodo_fuente,
    nodo_sumidero,
)
from mdvsp.instancia import leer_instancia


# ===========================================================================
# nodo_fuente / nodo_sumidero
# ===========================================================================

class TestNodosDeposito:
    def test_nf_k0(self):
        assert nodo_fuente(0) == "s_0"

    def test_nf_k1(self):
        assert nodo_fuente(1) == "s_1"

    def test_ns_k0(self):
        assert nodo_sumidero(0) == "t_0"

    def test_ns_k1(self):
        assert nodo_sumidero(1) == "t_1"


# ===========================================================================
# costo_arco
# ===========================================================================

class TestCostoArco:
    def test_ca_l0_cero(self):
        assert costo_arco(10, 0) == 0

    def test_ca_l4_cero(self):
        assert costo_arco(10, 4) == 0

    def test_ca_l1_tau0(self):
        # penViajes(0): 0 < 2 → 45 − 15*0 = 45
        assert costo_arco(0, 1) == 45

    def test_ca_l1_zona_plana(self):
        # 5 ≤ tau ≤ 10 → costo 0
        assert costo_arco(7, 1) == 0

    def test_ca_l2_tau30(self):
        # penDescanso(30): (30−30)²/4 = 0
        assert costo_arco(30, 2) == 0

    def test_ca_l2_tau0(self):
        # penDescanso(0): (30−0)²/4 = 225
        assert costo_arco(0, 2) == 225

    def test_ca_l3_tau_optimo(self):
        # 15 ≤ tau ≤ 25 → 0
        assert costo_arco(20, 3) == 0

    def test_ca_l3_tau_corto(self):
        # tau < 15 → 15 − tau
        assert costo_arco(10, 3) == 5

    def test_ca_tipo_invalido_raises(self):
        with pytest.raises(ValueError):
            costo_arco(10, 5)


# ===========================================================================
# ParametrosGrafo
# ===========================================================================

class TestParametrosGrafo:
    def test_pg_tau_max_default(self):
        assert ParametrosGrafo().tau_max == 60

    def test_pg_tau_max_custom(self):
        pg = ParametrosGrafo(l_1=30, l_2=90, l_3=45)
        assert pg.tau_max == 90

    def test_pg_tipos_tau0_todos(self):
        # Con defaults [0,60] todos los tipos son válidos para tau=0
        tipos = ParametrosGrafo().tipos_para_tau(0)
        assert 1 in tipos and 2 in tipos and 3 in tipos

    def test_pg_tipos_tau_fuera_de_rango(self):
        assert ParametrosGrafo().tipos_para_tau(61) == []

    def test_pg_tipos_solo_A1(self):
        # l_2=l_3=30 → para tau=50 solo A1 es válido
        pg = ParametrosGrafo(l_1=60, l_2=30, l_3=30)
        tipos = pg.tipos_para_tau(50)
        assert tipos == [1]


# ===========================================================================
# construir_grafo + arcos_por_tipo
# ===========================================================================

class TestConstruirGrafo:
    @pytest.fixture(autouse=True)
    def _setup(self, instancia_txt):
        self.inst = leer_instancia(instancia_txt)
        self.G = construir_grafo(self.inst)
        self.tipo = arcos_por_tipo(self.G)

    def test_cg_nodos_viajes_presentes(self):
        for v in self.inst.viajes:
            assert v.id in self.G.nodes

    def test_cg_nodos_fuente_presentes(self):
        for dep in self.inst.depositos:
            assert nodo_fuente(dep.id) in self.G.nodes

    def test_cg_nodos_sumidero_presentes(self):
        for dep in self.inst.depositos:
            assert nodo_sumidero(dep.id) in self.G.nodes

    def test_cg_arcos_A0(self):
        # A_0: s_k → j para cada depósito k y cada viaje j
        esperado = self.inst.n_viajes * self.inst.n_depositos  # 5*2=10
        assert self.tipo[0] == esperado

    def test_cg_arcos_A4(self):
        # A_4: i → t_k para cada viaje i y cada depósito k
        esperado = self.inst.n_viajes * self.inst.n_depositos  # 5*2=10
        assert self.tipo[4] == esperado

    def test_cg_arcos_por_tipo_claves_completas(self):
        assert set(self.tipo.keys()) == {0, 1, 2, 3, 4}

    def test_cg_params_none_usa_defaults(self):
        G2 = construir_grafo(self.inst, params=None)
        assert G2.number_of_nodes() == self.G.number_of_nodes()
        assert G2.number_of_edges() == self.G.number_of_edges()
