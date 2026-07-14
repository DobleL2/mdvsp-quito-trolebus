"""
leer_instancia_v2.py
--------------------
Lectura y estructuración de instancias del Problema de Asignación de Flota
Multi-Depósito (MD-VSP) con pausas laborales.

Implementa la lectura de datos para modelo_v2.tex.

Cambios respecto a v1
----------------------
  - EstructuraRuta.dur3 ahora representa P̂_1 (tiempo preoperacional),
    no la duración de la tercera pausa.

Formato del archivo de instancia
----------------------------------
# Instancia
<n_depositos>  <n_viajes>  <flag>

# Depósitos
<id>  <nombre>  <capacidad>
...

# Viajes
<id>  <HH:MM>  <HH:MM>  <deposito_origen>  <deposito_destino>
...

# Estructura de ruta                          ← sección opcional
<id>  <D4:HH:MM>  <n_pausas>  <D1:HH:MM>  <dur1:HH:MM>  <D2:HH:MM>  <dur2:HH:MM>  <D3:HH:MM>  <dur3:HH:MM>

Convención de tiempo
---------------------
Todos los tiempos se convierten a minutos enteros desde la medianoche
(00:00 = 0, 05:00 = 300, 22:46 = 1366).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import pandas as pd


# ---------------------------------------------------------------------------
# Estructuras de datos
# ---------------------------------------------------------------------------

@dataclass
class Deposito:
    """Representa un depósito (base operativa)."""
    id: int
    nombre: str
    capacidad: int          # C_k : número máximo de vehículos disponibles


@dataclass
class Viaje:
    """Representa un viaje (tarea de transporte)."""
    id: int
    a: int                  # a_i : tiempo de inicio  [min desde medianoche]
    b: int                  # b_i : tiempo de fin     [min desde medianoche]
    deposito_origen: int    # depósito desde donde parte el servicio
    deposito_destino: int   # depósito al que llega el servicio

    @property
    def d(self) -> int:
        """d_i = b_i - a_i : duración del viaje en minutos."""
        return self.b - self.a

    def tau(self, otro: "Viaje") -> int:
        """τ_{ij} = a_j - b_i : tiempo muerto hasta el inicio del viaje otro."""
        return otro.a - self.b


@dataclass
class EstructuraRuta:
    """
    Parámetros de jornada incluidos en la instancia (modelo_v2.tex §2).

    Mapeo de campos al modelo:
      D_1, D_2, D_3  : centros temporales de las pausas [min]
      D_4            : horizonte máximo de operación    [min]
      dur1 → P̂_2    : duración objetivo del break largo          [min]
      dur2 → P̂_3    : duración objetivo del tiempo posoperacional [min]
      dur3 → P̂_1    : duración objetivo del tiempo preoperacional [min]
    """
    id: int
    D4: int                     # horizonte de operación      [min]
    n_pausas: int               # número de pausas (esperado: 3)
    D1: int                     # centro break largo 1        [min]
    dur1: int                   # P̂_2: duración objetivo del break largo      [min]
    D2: int                     # centro relevo               [min]
    dur2: int                   # P̂_3: duración objetivo del tiempo posoperacional [min]
    D3: int                     # centro break largo 2        [min]
    dur3: int                   # P̂_1: duración objetivo del tiempo preoperacional [min]

    def resumen(self) -> str:
        lineas = [
            "  Estructura de ruta (modelo_v2):",
            f"    D_4  (horizonte)      : {_min_a_hhmm(self.D4)}  ({self.D4} min)",
            f"    Pausas               : {self.n_pausas}",
            f"    D_1  (break largo 1) : {_min_a_hhmm(self.D1)}  ({self.D1} min)"
            f"  P̂_2 = {self.dur1} min",
            f"    D_2  (relevo)        : {_min_a_hhmm(self.D2)}  ({self.D2} min)"
            f"  P̂_3 = {self.dur2} min",
            f"    D_3  (break largo 2) : {_min_a_hhmm(self.D3)}  ({self.D3} min)",
            f"    P̂_1  (preoperacional): {self.dur3} min",
        ]
        return "\n".join(lineas)


@dataclass
class Instancia:
    """
    Contiene todos los datos de una instancia MD-VSP.

    Atributos
    ---------
    depositos       : lista de depósitos indexados por id.
    viajes          : lista de viajes indexados por id.
    estructura_ruta : parámetros de jornada (opcional; presente en circuitos cerrados).
    """
    depositos:       list[Deposito]            = field(default_factory=list)
    viajes:          list[Viaje]               = field(default_factory=list)
    estructura_ruta: Optional[EstructuraRuta]  = field(default=None)

    @property
    def n_depositos(self) -> int:
        return len(self.depositos)

    @property
    def n_viajes(self) -> int:
        return len(self.viajes)

    def deposito(self, k: int) -> Deposito:
        """Acceso directo a un depósito por su id."""
        return self.depositos[k]

    def viaje(self, i: int) -> Viaje:
        """Acceso directo a un viaje por su id."""
        return self.viajes[i]

    def viajes_df(self) -> pd.DataFrame:
        """Devuelve los viajes como DataFrame de pandas."""
        return pd.DataFrame([
            {
                "id":               v.id,
                "a":                v.a,
                "b":                v.b,
                "d":                v.d,
                "a_hhmm":           _min_a_hhmm(v.a),
                "b_hhmm":           _min_a_hhmm(v.b),
                "deposito_origen":  v.deposito_origen,
                "deposito_destino": v.deposito_destino,
            }
            for v in self.viajes
        ]).set_index("id")

    def depositos_df(self) -> pd.DataFrame:
        """Devuelve los depósitos como DataFrame de pandas."""
        return pd.DataFrame([
            {
                "id":        d.id,
                "nombre":    d.nombre,
                "capacidad": d.capacidad,
            }
            for d in self.depositos
        ]).set_index("id")

    def resumen(self) -> str:
        """Resumen estadístico de la instancia."""
        df = self.viajes_df()
        lineas = [
            "=" * 55,
            "  RESUMEN DE INSTANCIA",
            "=" * 55,
            f"  Depósitos       : {self.n_depositos}",
            f"  Viajes          : {self.n_viajes}",
            f"  Capacidad total : {sum(d.capacidad for d in self.depositos)} vehículos",
            "-" * 55,
            "  Depósitos:",
        ]
        for dep in self.depositos:
            lineas.append(f"    [{dep.id}] {dep.nombre:<20}  C_k = {dep.capacidad}")
        lineas += [
            "-" * 55,
            "  Viajes (estadísticas):",
            f"    Inicio más temprano : {_min_a_hhmm(df['a'].min())}  ({df['a'].min()} min)",
            f"    Fin más tardío      : {_min_a_hhmm(df['b'].max())}  ({df['b'].max()} min)",
            f"    Duración mínima     : {df['d'].min()} min",
            f"    Duración máxima     : {df['d'].max()} min",
            f"    Duración promedio   : {df['d'].mean():.1f} min",
        ]
        lineas += [
            "-" * 55,
            "  Viajes por depósito origen:",
        ]
        for k, cnt in df["deposito_origen"].value_counts().sort_index().items():
            nombre = self.deposito(k).nombre
            lineas.append(f"    Depósito {k} ({nombre:<16}) : {cnt} viajes")
        if self.estructura_ruta is not None:
            lineas += ["-" * 55, self.estructura_ruta.resumen()]
        else:
            lineas += ["-" * 55, "  Estructura de ruta : no especificada en la instancia"]
        lineas.append("=" * 55)
        return "\n".join(lineas)


# ---------------------------------------------------------------------------
# Funciones auxiliares
# ---------------------------------------------------------------------------

def _hhmm_a_min(hhmm: str) -> int:
    """Convierte 'HH:MM' a minutos enteros desde medianoche."""
    partes = hhmm.split(":")
    if len(partes) != 2:
        raise ValueError(f"Formato de tiempo inválido: '{hhmm}' (se esperaba HH:MM)")
    return int(partes[0]) * 60 + int(partes[1])


def _min_a_hhmm(minutos: int) -> str:
    """Convierte minutos enteros desde medianoche a 'HH:MM'."""
    return f"{minutos // 60:02d}:{minutos % 60:02d}"


# ---------------------------------------------------------------------------
# Parser principal
# ---------------------------------------------------------------------------

_SECCIONES = {
    "instancia":  "instancia",
    "dep":        "depositos",
    "viaj":       "viajes",
    "estructura": "estructura_ruta",
}

def _detectar_seccion(token: str) -> Optional[str]:
    """Retorna la clave de sección si el token la identifica, o None."""
    for clave, nombre in _SECCIONES.items():
        if clave in token:
            return nombre
    return None


def leer_instancia(ruta: str | Path) -> Instancia:
    """
    Lee un archivo de instancia MD-VSP y devuelve una :class:`Instancia`.

    Parámetros
    ----------
    ruta : str o Path
        Ruta al archivo .txt de la instancia.

    Devuelve
    --------
    Instancia
        Objeto con todos los depósitos, viajes y (si está presente)
        la estructura de ruta parseados.

    Lanza
    -----
    FileNotFoundError
        Si el archivo no existe.
    ValueError
        Si el formato del archivo es incorrecto.
    """
    ruta = Path(ruta)
    if not ruta.exists():
        raise FileNotFoundError(f"No se encontró el archivo: {ruta}")

    instancia = Instancia()
    seccion: Optional[str] = None

    with ruta.open(encoding="utf-8") as f:
        for num_linea, linea in enumerate(f, start=1):
            linea = linea.strip()

            # Ignorar líneas vacías
            if not linea:
                continue

            # Detectar encabezado de sección
            if linea.startswith("#"):
                token = linea.lstrip("#").strip().lower()
                nueva = _detectar_seccion(token)
                if nueva is not None:
                    seccion = nueva
                # Siempre saltar la línea de encabezado
                continue

            tokens = linea.split()

            # ---- Cabecera de instancia ----
            if seccion == "instancia":
                # <n_depositos> <n_viajes> <flag>  → solo se registra
                continue

            # ---- Depósitos ----
            elif seccion == "depositos":
                # <id> <nombre> <capacidad>
                if len(tokens) < 3:
                    raise ValueError(
                        f"Línea {num_linea}: depósito malformado → '{linea}'"
                    )
                instancia.depositos.append(Deposito(
                    id=int(tokens[0]),
                    nombre=tokens[1],
                    capacidad=int(tokens[2]),
                ))

            # ---- Viajes ----
            elif seccion == "viajes":
                # <id> <HH:MM> <HH:MM> <dep_origen> <dep_destino>
                if len(tokens) < 5:
                    raise ValueError(
                        f"Línea {num_linea}: viaje malformado → '{linea}'"
                    )
                a = _hhmm_a_min(tokens[1])
                b = _hhmm_a_min(tokens[2])
                if b <= a:
                    raise ValueError(
                        f"Línea {num_linea}: viaje {tokens[0]} tiene b_i <= a_i "
                        f"({tokens[2]} <= {tokens[1]})."
                    )
                instancia.viajes.append(Viaje(
                    id=int(tokens[0]),
                    a=a,
                    b=b,
                    deposito_origen=int(tokens[3]),
                    deposito_destino=int(tokens[4]),
                ))

            # ---- Estructura de ruta (sección opcional) ----
            elif seccion == "estructura_ruta":
                # <id> <D4:HH:MM> <n_pausas> <D1> <dur1> <D2> <dur2> <D3> <dur3>
                if len(tokens) < 9:
                    raise ValueError(
                        f"Línea {num_linea}: estructura de ruta malformada → '{linea}'"
                    )
                instancia.estructura_ruta = EstructuraRuta(
                    id=int(tokens[0]),
                    D4=_hhmm_a_min(tokens[1]),
                    n_pausas=int(tokens[2]),
                    D1=_hhmm_a_min(tokens[3]),
                    dur1=_hhmm_a_min(tokens[4]),
                    D2=_hhmm_a_min(tokens[5]),
                    dur2=_hhmm_a_min(tokens[6]),
                    D3=_hhmm_a_min(tokens[7]),
                    dur3=_hhmm_a_min(tokens[8]),
                )

    if not instancia.depositos:
        raise ValueError("No se encontraron depósitos en el archivo.")
    if not instancia.viajes:
        raise ValueError("No se encontraron viajes en el archivo.")

    return instancia


# ---------------------------------------------------------------------------
# Punto de entrada
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    ruta_default = (
        Path(__file__).parent.parent / "Instancias" / "instance_C1_C2.txt"
    )
    ruta = Path(sys.argv[1]) if len(sys.argv) > 1 else ruta_default

    print(f"\nLeyendo instancia: {ruta}\n")
    inst = leer_instancia(ruta)
    print(inst.resumen())

    print("\nPrimeros 10 viajes:")
    print(inst.viajes_df().head(10).to_string())

    print("\nDepósitos:")
    print(inst.depositos_df().to_string())
