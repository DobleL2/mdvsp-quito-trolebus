"""Paquete núcleo del pipeline MD-VSP con pausas laborales."""

from mdvsp.instancia import (
    Deposito,
    EstructuraRuta,
    Instancia,
    Viaje,
    leer_instancia,
)
from mdvsp.grafo import (
    ParametrosGrafo,
    construir_grafo,
    nodo_fuente,
    nodo_sumidero,
)
from mdvsp.modelo import (
    ParametrosSolver,
    Resultado,
    exportar_solucion,
    resolver,
)
from mdvsp.warm_start import (
    WarmStartStats,
    cargar_warm_start,
    inyectar_warm_start,
    resolver_rutas_warm_start,
)
from mdvsp.constantes import STATUS_CON_SOLUCION

__all__ = [
    "Deposito", "EstructuraRuta", "Instancia", "Viaje", "leer_instancia",
    "ParametrosGrafo", "construir_grafo", "nodo_fuente", "nodo_sumidero",
    "ParametrosSolver", "Resultado", "exportar_solucion", "resolver",
    "WarmStartStats", "cargar_warm_start", "inyectar_warm_start", "resolver_rutas_warm_start",
    "STATUS_CON_SOLUCION",
]
