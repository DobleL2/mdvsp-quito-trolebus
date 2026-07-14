# Instancias del problema MD-VSP

## Instancias activas

### instance_C4.txt
- **Descripción**: Instancia pequeña, 1 depósito (C4), viajes de prueba
- **Tamaño**: pequeño
- **Resultado conocido**: ÓPTIMO = 7294 (E017, l1=90, l2=30, 422s)
- **Experimentos**: E016, E017, E019, E020

### instance_C6.txt
- **Descripción**: Instancia pequeña de referencia (benchmark), 1 depósito (C6)
- **Tamaño**: pequeño
- **Gap conocido**: ~41-55% en 600s (E018)
- **Experimentos**: E001–E003, E006, E014, E018, E019

### instance_C4_C6.txt
- **Descripción**: Instancia combinada C4+C6, 2 depósitos, 15 vehículos
- **Tamaño**: mediano
- **Gap conocido**: ~72% en 1800s (E019)
- **Experimentos**: E015, E019

### instance_C1_C2.txt
- **Descripción**: Instancia grande, 2 depósitos (C1 y C2), ~848 viajes, horario completo
- **Tamaño**: grande
- **Experimentos**: usada por la mayoría de los 57 experimentos del repo (ver `README.md`, Sección 10)

---

## Referencias (warm starts)

### referencias/C1C2_norel27000/
Solución de referencia obtenida del experimento E010 (norel_27000s sobre C1C2).

- `rutas.csv` — rutas asignadas por vehículo
- `variables.csv` — valores de variables de la solución
- `warm_start_legacy.csv` — formato legacy para compatibilidad

**Uso**: Inicialización del solver en E011 y E012. Proporciona un incumbente de partida para acelerar B&B.
