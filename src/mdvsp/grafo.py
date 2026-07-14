"""
construir_grafo_v4.py
---------------------
Construcción del dígrafo de compatibilidad temporal para el MD-VSP
con pausas laborales.

Implementa la Sección 3 del modelo (modelo_v4.tex):

  Nodos : N ∪ {s_k, t_k : k ∈ K}
  Arcos : A = A_0 ∪ A_1 ∪ A_2 ∪ A_3 ∪ A_4

    A_0  arcos de inicio de jornada (s_k → j)              l = 0
    A_1  conexión directa entre viajes   ν_1 ≤ τ_{ij} ≤ ℓ_1   l = 1
    A_2  break largo                     ν_2 ≤ τ_{ij} ≤ ℓ_2   l = 2
    A_3  pausa de relevo                 ν_3 ≤ τ_{ij} ≤ ℓ_3   l = 3
    A_4  arcos de fin de jornada (i → t_k)                 l = 4

Compatibilidad temporal v4
--------------------------
  - A_0 contiene solo arcos de salida del depósito (s_k → j).
  - A_4 contiene arcos de retorno al depósito (i → t_k), l = 4.
  - El arco vacío s_k → t_k (vehículo sin viajes) no se considera.
  - costo_arco:
      * l = 1: penViajes(tau)
      * l = 2: penDescanso(tau)
      * l = 3: pausa de relevo
      * l = 4: costo 0

Cada arco se representa como una arista en un nx.MultiDiGraph con atributos:
  k      depósito asociado
  l      tipo de arco  {0, 1, 2, 3, 4}
  tau    τ_{ij} = a_j − b_i  [min]  (None para arcos de A_0 y A_4)
  costo  c_{ijl}  según función de costo del modelo
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import networkx as nx
import pandas as pd


from mdvsp.instancia import Instancia, leer_instancia


# ---------------------------------------------------------------------------
# Parámetros del grafo
# ---------------------------------------------------------------------------

@dataclass
class ParametrosGrafo:
    """
    Cotas de tiempo muerto τ_{ij} que determinan el tipo de arco.

    Valores por defecto de compatibilidad temporal de v4.

      A_1  [  0, 60]  conexión directa
      A_2  [  0, 60]  break largo
      A_3  [  0, 60]  pausa de relevo

    Los rangos pueden solaparse completamente; el optimizador decide
    el tipo de arco mediante los costos y restricciones del MILP.
    """
    nu_1: int = 0    # τ mínimo para A_1
    l_1:  int = 60   # τ máximo para A_1
    nu_2: int = 0    # τ mínimo para A_2  (break largo)
    l_2:  int = 60   # τ máximo para A_2
    nu_3: int = 0    # τ mínimo para A_3  (pausa de relevo)
    l_3:  int = 60   # τ máximo para A_3

    @property
    def tau_max(self) -> int:
        """Máximo τ admisible para crear un arco (más allá, no hay conexión directa)."""
        return max(self.l_1, self.l_2, self.l_3)

    def tipos_para_tau(self, tau: int) -> list[int]:
        """Devuelve los tipos de arco l ∈ {1,2,3} válidos para un τ dado."""
        tipos = []
        if self.nu_1 <= tau <= self.l_1:
            tipos.append(1)
        if self.nu_3 <= tau <= self.l_3:
            tipos.append(3)
        if self.nu_2 <= tau <= self.l_2:
            tipos.append(2)
        return tipos


# ---------------------------------------------------------------------------
# Nomenclatura de nodos
# ---------------------------------------------------------------------------

def nodo_fuente(k: int) -> str:
    """Identificador del nodo fuente del depósito k: s_k."""
    return f"s_{k}"


def nodo_sumidero(k: int) -> str:
    """Identificador del nodo sumidero del depósito k: t_k."""
    return f"t_{k}"


# ---------------------------------------------------------------------------
# Función de costo
# ---------------------------------------------------------------------------

def costo_arco(tau: int, l: int) -> int:
    """
    Calcula c_{ijl} según la función de costo del modelo (§4).

    Parámetros
    ----------
    tau : τ_{ij} = a_j − b_i  [min]
    l   : tipo de arco {0, 1, 2, 3, 4}

    Devuelve
    --------
    Costo entero del arco.
    """
    if l == 0:
        return 0
    if l == 4:
        return 0
    if l == 1:
        # penViajes(tau)
        if 0 <= tau < 2:
            return int(45 - 15 * tau)
        if 2 <= tau < 5:
            return int(5 * (5 - tau))
        if 5 <= tau <= 10:
            return 0
        if 10 < tau <= 13:
            return int(5 * (tau - 10))
        return int(15 * tau - 180)
    if l == 2:
        # penDescanso(tau)
        if tau <= 30:
            return int(((30 - tau) ** 2) / 4)
        return int(tau - 30)
    if l == 3:
        # igual que v2
        if 15 <= tau <= 25:
            return 0
        return (15 - tau) if tau < 15 else (tau - 25)
    raise ValueError(f"Tipo de arco no reconocido: l={l}")


# ---------------------------------------------------------------------------
# Constructor del dígrafo
# ---------------------------------------------------------------------------

def construir_grafo(
    instancia: Instancia,
    params: ParametrosGrafo | None = None,
) -> nx.MultiDiGraph:
    """
    Construye el dígrafo de compatibilidad temporal del MD-VSP (v4).

    Parámetros
    ----------
    instancia : Instancia parseada con leer_instancia().
    params    : ParametrosGrafo con las cotas τ por tipo de arco.
                Si es None, se usan los valores por defecto del modelo.

    Devuelve
    --------
    nx.MultiDiGraph
        Grafo dirigido con múltiples arcos entre el mismo par de nodos.
        Cada arco tiene atributos: k, l, tau, costo.
    """
    if params is None:
        params = ParametrosGrafo()

    G = nx.MultiDiGraph(
        n_viajes=instancia.n_viajes,
        n_depositos=instancia.n_depositos,
    )

    # ------------------------------------------------------------------
    # Nodos
    # ------------------------------------------------------------------
    for v in instancia.viajes:
        G.add_node(v.id, tipo="viaje", a=v.a, b=v.b, d=v.d)

    for dep in instancia.depositos:
        k = dep.id
        G.add_node(nodo_fuente(k),   tipo="fuente",   deposito=k, nombre=dep.nombre)
        G.add_node(nodo_sumidero(k), tipo="sumidero",  deposito=k, nombre=dep.nombre)

    # ------------------------------------------------------------------
    # A_0: arcos de inicio de jornada  s_k → j  (l = 0)
    # ------------------------------------------------------------------
    for dep in instancia.depositos:
        k  = dep.id
        sk = nodo_fuente(k)

        for v in instancia.viajes:
            G.add_edge(sk, v.id, key=(k, 0), k=k, l=0, tau=None, costo=0)

    # ------------------------------------------------------------------
    # A_4: arcos de retorno al depósito  i → t_k  (l = 4)
    # ------------------------------------------------------------------
    for dep in instancia.depositos:
        k  = dep.id
        tk = nodo_sumidero(k)

        for v in instancia.viajes:
            G.add_edge(v.id, tk, key=(k, 4), k=k, l=4, tau=None, costo=0)

    # ------------------------------------------------------------------
    # A_1, A_2, A_3: arcos de compatibilidad entre viajes
    #
    # Para cada par (i, j) con τ_{ij} ∈ [0, τ_max] se determinan los
    # tipos admisibles y se crea un arco por depósito k.
    # ------------------------------------------------------------------
    viajes = instancia.viajes
    depositos = instancia.depositos
    tau_max = params.tau_max

    for vi in viajes:
        for vj in viajes:
            if vi.id == vj.id:
                continue
            tau = vi.tau(vj)
            if tau < 0 or tau > tau_max:
                continue

            tipos = params.tipos_para_tau(tau)
            if not tipos:
                continue

            for l in tipos:
                c = costo_arco(tau, l)
                for dep in depositos:
                    G.add_edge(
                        vi.id, vj.id,
                        key=(dep.id, l),
                        k=dep.id, l=l, tau=tau, costo=c,
                    )

    return G


# ---------------------------------------------------------------------------
# Consultas y resumen
# ---------------------------------------------------------------------------

def arcos_df(G: nx.MultiDiGraph) -> pd.DataFrame:
    """Devuelve todos los arcos del grafo como DataFrame."""
    filas = [
        {"i": u, "j": v, "k": d["k"], "l": d["l"], "tau": d["tau"], "costo": d["costo"]}
        for u, v, d in G.edges(data=True)
    ]
    return pd.DataFrame(filas)


def arcos_por_tipo(G: nx.MultiDiGraph) -> dict[int, int]:
    """Cuenta arcos por tipo l ∈ {0, 1, 2, 3, 4}."""
    conteo = {0: 0, 1: 0, 2: 0, 3: 0, 4: 0}
    for _, _, d in G.edges(data=True):
        conteo[d["l"]] += 1
    return conteo


def pares_compatibles_por_tipo(
    G: nx.MultiDiGraph,
    k_ref: int = 0,
) -> dict[int, int]:
    """
    Cuenta pares (i, j) únicos con arco de tipo l, fijando un depósito
    de referencia k_ref (evita contar el mismo par n_depositos veces).
    """
    pares: dict[int, set] = {1: set(), 2: set(), 3: set()}
    for u, v, d in G.edges(data=True):
        if d["k"] == k_ref and d["l"] in pares:
            pares[d["l"]].add((u, v))
    return {l: len(s) for l, s in pares.items()}


def resumen_grafo(G: nx.MultiDiGraph, instancia: Instancia) -> str:
    """Genera un resumen estadístico del dígrafo."""
    n  = instancia.n_viajes
    nk = instancia.n_depositos
    tipo = arcos_por_tipo(G)
    pares = pares_compatibles_por_tipo(G)
    max_pares = n * (n - 1)

    lineas = [
        "=" * 57,
        "  DÍGRAFO DE COMPATIBILIDAD TEMPORAL  (v2)",
        "=" * 57,
        f"  Nodos                  : {G.number_of_nodes()}",
        f"    Viajes  |N|          : {n}",
        f"    Fuentes  {{s_k}}      : {nk}",
        f"    Sumideros {{t_k}}     : {nk}",
        "-" * 57,
        f"  Arcos totales          : {G.number_of_edges()}",
        f"    A_0  (inicio)        : {tipo[0]}",
        f"    A_1  (directo)       : {tipo[1]}",
        f"    A_2  (break largo)   : {tipo[2]}",
        f"    A_3  (relevo)        : {tipo[3]}",
        f"    A_4  (retorno)       : {tipo[4]}",
        "-" * 57,
        f"  Pares compatibles (k=0 como referencia):",
        f"    A_1  directo         : {pares[1]:6d}  "
        f"({100 * pares[1] / max_pares:.2f}% de {max_pares} pares)",
        f"    A_2  break largo     : {pares[2]:6d}  "
        f"({100 * pares[2] / max_pares:.2f}%)",
        f"    A_3  relevo          : {pares[3]:6d}  "
        f"({100 * pares[3] / max_pares:.2f}%)",
        "-" * 57,
        "  Arcos de operación por depósito (A_1+A_2+A_3):",
    ]
    for dep in instancia.depositos:
        cnt = sum(
            1 for _, _, d in G.edges(data=True)
            if d["k"] == dep.id and d["l"] in (1, 2, 3)
        )
        lineas.append(f"    [{dep.id}] {dep.nombre:<18} : {cnt}")
    lineas.append("=" * 57)
    return "\n".join(lineas)


# ---------------------------------------------------------------------------
# Punto de entrada
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    ruta_default = (
        Path(__file__).parent.parent / "Instancias" / "instance_C1_C2.txt"
    )
    ruta = Path(sys.argv[1]) if len(sys.argv) > 1 else ruta_default

    print(f"\nLeyendo instancia: {ruta}")
    inst = leer_instancia(ruta)

    print("Construyendo grafo...", end=" ", flush=True)
    G = construir_grafo(inst)
    print("listo.\n")

    print(resumen_grafo(G, inst))
