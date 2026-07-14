"""Constantes compartidas entre módulos del pipeline MD-VSP."""

# Strings de status del solver (deben coincidir con status_map en resolver_modelo_v4.py)
STATUS_OPTIMO    = "OPTIMO"
STATUS_SUBOPTIMO = "SUBOPTIMO"
STATUS_LIMITE    = "LIMITE DE TIEMPO"
STATUS_INTERRUMPIDO = "INTERRUMPIDO"
STATUS_INFACTIBLE   = "INFACTIBLE"

STATUS_CON_SOLUCION = {STATUS_OPTIMO, STATUS_SUBOPTIMO, STATUS_LIMITE, STATUS_INTERRUMPIDO}
