# MD-VSP con Pausas Laborales — Repositorio curado de experimentos (tesis)

Implementación de un **Programa Lineal Entero Mixto (MILP)** para el Problema de
Programación de Vehículos Multi-Depósito con Pausas Laborales (Multi-Depot Vehicle
Scheduling Problem, MD-VSP), resuelto con **Gurobi 11/13**.

Este repositorio contiene únicamente el código y los **57
experimentos citados en el Capítulo 4** de la tesis. Los experimentos se nombraron con un ID
secuencial.

---

## Tabla de Contenidos

1. [Descripción del Problema](#1-descripción-del-problema)
2. [Estructura del Repositorio](#2-estructura-del-repositorio)
3. [Instalación y Requisitos](#3-instalación-y-requisitos)
4. [Pipeline de Ejecución](#4-pipeline-de-ejecución)
5. [Formato de Instancias](#5-formato-de-instancias)
6. [Modelo Matemático](#6-modelo-matemático)
7. [Configuración de Experimentos (YAML)](#7-configuración-de-experimentos-yaml)
8. [Warm Start](#8-warm-start)
9. [Visualizaciones](#9-visualizaciones)
10. [Experimentos Incluidos](#10-experimentos-incluidos)
11. [Documento de la Tesis (LaTeX)](#11-documento-de-la-tesis-latex)

---

## 1. Descripción del Problema

### 1.1 MD-VSP clásico

El **Vehicle Scheduling Problem (VSP)** asigna vehículos a un conjunto de viajes fijos (trayectos con hora de inicio y fin predeterminados) minimizando el costo de operación de la flota. En la variante **Multi-Depósito (MD-VSP)**, los vehículos pueden salir y retornar a distintos depósitos, cada uno con capacidad limitada.

La extensión implementada en esta tesis incorpora **restricciones de jornada laboral** con pausas obligatorias: cada conductor debe completar un **break largo**, una **pausa de relevo** y un **tiempo preoperacional** dentro de ventanas temporales definidas.

### 1.2 Variables de decisión del MILP

| Variable | Tipo | Descripción |
|----------|------|-------------|
| `x[i,j,k,l]` | Binaria | 1 si el arco (i→j) del depósito k tipo l está activo |
| `z[i]` | Binaria | 1 si el viaje i queda sin cubrir (penalizado) |
| `T[i]` | Continua ∈ [0, D₄] | Tiempo de inicio del break en viaje i |
| `P[i]` | Entera ∈ {0,1,2,3} | Etapa de la jornada en viaje i |
| `y[i,q]` | Binaria | 1 si el viaje i está en etapa q |
| `eps[i,w,h]` | Continua ≥ 0 | Violación de la ventana de break w, tramo h |
| `r[i]` | Binaria | 1 si el viaje i es fin de jornada corta |

### 1.3 Función objetivo

```
min  f_k · Σ x[A₀]                     (costo fijo por vehículo activo)
   + Σ c_arc · x[arc]                   (costo operacional por arco)
   + α · Σ z[i]                         (penalización por viaje no cubierto)
   + Σ_{i,w,h} β_h[w] · eps[i,w,h]     (penalización por violación de ventana de break)
```

---

## 2. Estructura del Repositorio

```
tesis-md-vsp-clean/
│
├── src/                            # Código fuente
│   ├── mdvsp/                      # Paquete núcleo — pipeline MILP
│   │   ├── instancia.py            # Parser de archivos de instancia y dataclasses
│   │   ├── grafo.py                # Construcción del dígrafo de compatibilidad temporal
│   │   ├── modelo.py               # Formulación MILP + solver Gurobi
│   │   ├── warm_start.py           # Carga e inyección de soluciones previas
│   │   └── constantes.py           # Constantes de status del solver
│   ├── viz/                        # Paquete de visualización
│   │   ├── utils.py                # Paletas, carga de CSVs, guardado de figuras
│   │   ├── rutas.py                # Gantt horizontal de rutas por vehículo
│   │   ├── grafo.py                # Dígrafo de compatibilidad temporal
│   │   ├── asignacion.py           # Resultados de asignación (cobertura, heatmaps)
│   │   ├── variables.py            # Variables del modelo (T, P, y, r, ε)
│   │   └── logs.py                 # Análisis del log de Gurobi
│   ├── ejecutar_experimentos.py    # CLI runner de experimentos vía YAML
│   ├── analisis_rutas.py           # Métricas de rutas (espera A1/pausas A2-A3/jornadas/cobertura)
│   ├── graficos_analisis_tikz.py   # Genera TikZ puro para figuras del capítulo de Resultados
│   └── graficos_capitulo4_tikz.py  # Genera TikZ puro para figuras ilustrativas adicionales
│
├── instancias/                     # Datos de entrada
│   ├── README.md                   # Descripción y hash de cada instancia
│   ├── instance_*.txt              # 6 instancias, todas usadas por los 57 experimentos
│   └── referencias/                # Soluciones de referencia usadas como warm start
│                                    # (solo las 5 carpetas usadas por los experimentos incluidos)
│
├── experimentos/                   # Configuraciones YAML — 57 experimentos citados en la tesis
│   ├── plantillas/base.yaml        # Template para nuevos experimentos
│   ├── E01_c1c2_mf3_norel240_bc60_savesol.yaml
│   ├── ...
│   └── E57_c1c2_mf3_norel90_bc30_savesol.yaml
│
├── resultados/                     # Outputs crudos de cada experimento incluido
│   └── E{NN}_{nombre}/
│       └── run_YYYYMMDD_HHMMSS/
│           ├── run.log
│           ├── config_resuelta.json   # Incluye git_commit del run original
│           ├── resultados.csv
│           ├── gurobi_run_*.log
│           ├── grafo_run_*_arcos.csv / _resumen.txt
│           └── soluciones/            # Si el experimento exportó rutas
│
├── analisis/rutas/                 # CSVs + figuras TikZ derivadas de E54–E57 (config. ganadora)
│                                    # — también consumidas por formato-tic/ vía \input relativo
├── tests/                          # Suite de tests (no depende de licencia Gurobi)
├── formato-tic/                    # Documento LaTeX final de la tesis (compilable de forma
│   ├── documento_tic.tex           # independiente — ver Sección 11)
│   ├── TIC_FC_EPN.cls
│   ├── referencias-tic.bib
│   ├── Imagenes/                   # Logos EPN/Ciencias (portada)
│   ├── Capitulos-Anexos/           # cap-introduccion/marco-teorico/modelo/resultados/conclusiones.tex
│   └── documento_tic.pdf           # PDF compilado (95 págs.)
└── requirements.txt
```

---

## 3. Instalación y Requisitos

### 3.1 Dependencias

```
pandas>=2.1
numpy>=1.26
networkx>=3.2
matplotlib>=3.8
gurobipy>=11.0
jupyter>=1.0
ipykernel>=6.0
PyYAML>=6.0
```

**Requisito adicional**: licencia académica de [Gurobi Optimizer](https://www.gurobi.com/academia/academic-program-and-licenses/). Sin licencia activa `gurobipy` opera en modo limitado (instancias pequeñas únicamente).

### 3.2 Instalación del entorno

```bash
python -m venv .venv
source .venv/bin/activate          # macOS / Linux
.venv\Scripts\activate             # Windows

pip install -r requirements.txt

# Verificar Gurobi
python -c "import gurobipy as gp; gp.Model(); print('Gurobi OK')"
```

### 3.3 Verificar el paquete principal

Todos los comandos se ejecutan desde la **raíz del proyecto**. `pytest` necesita `src/`
en el `PYTHONPATH` (no hay `pyproject.toml`/`conftest.py` a nivel raíz que lo agregue
automáticamente):

```bash
python -c "import sys; sys.path.insert(0,'src'); from mdvsp.instancia import leer_instancia; print('OK')"
PYTHONPATH=src pytest tests/ -q
```

---

## 4. Pipeline de Ejecución

El flujo completo se compone de cuatro módulos encadenados dentro del paquete `mdvsp`:

```
mdvsp.instancia  →  mdvsp.grafo  →  mdvsp.modelo
                                          ↑
                                   mdvsp.warm_start (opcional)
                                          ↑
                         src/ejecutar_experimentos.py  ←── experimentos/E{NN}_*.yaml
```

### 4.1 Ejecutar un experimento (forma recomendada)

```bash
# 1. Commitear el código antes de correr (regla R1 del runner original)
git add src/ && git commit -m "feat: descripcion del cambio"

# 2. Verificar la configuración sin ejecutar
python src/ejecutar_experimentos.py --config experimentos/E02_c4_focus.yaml --dry-run

# 3. Ejecutar
python src/ejecutar_experimentos.py --config experimentos/E02_c4_focus.yaml
```

Los resultados se guardan en `resultados/E{NN}_{nombre}/run_YYYYMMDD_HHMMSS/`:
- `resultados.csv` — fila por corrida con status, objetivo, gap, rutas y tiempos
- `config_resuelta.json` — parámetros completos + `git_commit` del código usado
- `run.log` — log con timestamps de cada paso
- `soluciones/` — CSV de rutas y CSV de variables (si `save_routes: true`)

### 4.2 Trazabilidad automática

El runner captura automáticamente el commit hash al inicio de cada run en
`config_resuelta.json` (`git_commit`, `git_dirty`). Si hay cambios sin commitear, el
runner bloquea la ejecución salvo que se use `--allow-dirty`.

### 4.3 Módulos del paquete como scripts independientes

```bash
python -c "import sys; sys.path.insert(0,'src'); from mdvsp.instancia import leer_instancia; print(leer_instancia('instancias/instance_C4.txt'))"
```

### 4.4 Experimento con warm start

Ver [Sección 8](#8-warm-start).

---

## 5. Formato de Instancias

Los archivos `.txt` en `instancias/` siguen el formato:

```
# Instancia
<n_depositos>  <n_viajes>  <flag>

# Depositos
<id>  <nombre>  <capacidad>
...

# Viajes
<id>  <HH:MM>  <HH:MM>  <deposito_origen>  <deposito_destino>
...

# Estructura de ruta                   (sección opcional)
<id>  <D4:HH:MM>  <n_pausas>  <D1:HH:MM>  <dur1:HH:MM>  <D2:HH:MM>  <dur2:HH:MM>  <D3:HH:MM>  <dur3:HH:MM>
```

**Convención de tiempo**: todos los tiempos se almacenan en minutos enteros desde medianoche (`00:00 = 0`, `05:00 = 300`, `22:46 = 1366`).

### 5.1 Parámetros de la sección `Estructura de ruta`

| Campo | Símbolo | Descripción |
|-------|---------|-------------|
| `D4` | D₄ | Horizonte máximo de operación |
| `D1` | D₁ | Centro temporal del break largo 1 |
| `dur1` | P̂₂ | Duración objetivo del break largo |
| `D2` | D₂ | Centro temporal del relevo de conductor |
| `dur2` | P̂₃ | Duración objetivo del tiempo posoperacional |
| `D3` | D₃ | Centro temporal del break largo 2 |
| `dur3` | P̂₁ | Duración objetivo del tiempo preoperacional |

### 5.2 Instancias incluidas

| Archivo | Depósitos | Viajes | Uso |
|---------|-----------|--------|-----|
| `instance_C4.txt` | 1 | 50 | Instancia pequeña — mayoría de experimentos de calibración |
| `instance_C6.txt` | 1 | 60 | Benchmark medio |
| `instance_C4_C6.txt` | 1 | 110 | Instancia mediana combinada |
| `instance_C1_C2.txt` | 3 | 848 | Instancia grande (caso de estudio principal) |
| `instance_C4_mini.txt`, `instance_C4_mini_mini.txt` | 1 | 20 / 12 | Instancias reducidas para calibración estructural (grupo E21–E32) |

---

## 6. Modelo Matemático

### 6.1 Grafo de compatibilidad temporal

El MILP se formula sobre un **dígrafo de compatibilidad** `G = (N ∪ {s_k, t_k}, A)` donde:

- **Nodos**: `N` (viajes) + `s_k` (fuente del depósito k) + `t_k` (sumidero del depósito k)
- **Arcos** `A = A₀ ∪ A₁ ∪ A₂ ∪ A₃ ∪ A₄`:

| Tipo | Descripción | τ_{ij} admisible | Cambio de etapa |
|------|-------------|-----------------|-----------------|
| A₀ | Salida de depósito `s_k → j` | — | 0 |
| A₁ | Conexión directa entre viajes | [ν₁, ℓ₁] | 0 (misma etapa) |
| A₂ | Break largo `i → j` | [ν₂, ℓ₂] | +1 (etapa 0→1 ó 2→3) |
| A₃ | Relevo de conductor `i → j` | [ν₃, ℓ₃] | +1 (etapa 1→2) |
| A₄ | Retorno al depósito `i → t_k` | — | — |

donde `τ_{ij} = a_j − b_i` es el tiempo muerto entre el fin del viaje i y el inicio del viaje j.

### 6.2 Parámetros del grafo (`ParametrosGrafo`)

```python
from mdvsp.grafo import ParametrosGrafo

params = ParametrosGrafo(
    nu_1=0,   l_1=90,   # ventana τ para A₁
    nu_2=0,   l_2=30,   # ventana τ para A₂
    nu_3=0,   l_3=30,   # ventana τ para A₃
)
```

### 6.3 Restricciones principales

**Cobertura**: cada viaje debe ser cubierto exactamente una vez o penalizado:
```
Σ_{arcos salientes de i} x[arc] + z[i] = 1    ∀ i ∈ N
```

**Flujo en depósito**: conservación de flujo en cada nodo viaje:
```
Σ_{entrantes a i de k} x[arc] = Σ_{salientes de i a k} x[arc]    ∀ i, k
```

**Capacidad de depósito**:
```
Σ_{arcos A₀ del depósito k} x[arc] ≤ C_k    ∀ k
```

**Propagación temporal (Big-M global, `Π_T := 2·D₄`)**:
```
T[j] ≥ T[i] + b_{ij} − Π_T · (1 − x[arc])
T[j] ≤ T[i] + b_{ij} + Π_T · (1 − x[arc])
```
`Π_T` también es la cota superior del dominio de la variable `T[i]` (`T[i] ∈ [0, Π_T]`).

**One-hot de etapa**:
```
Σ_q y[i,q] = 1 − z[i]    ∀ i
```

---

## 7. Configuración de Experimentos (YAML)

Cada experimento tiene un ID único secuencial `E{NN}` (en este repo, `E01`–`E57`). El YAML vive en `experimentos/E{NN}_{instancia}_{descripcion}.yaml`. Las rutas son **relativas al directorio del YAML**.

```yaml
exp_id: E01
script_version: modelo-v4
nombre_experimento: c1c2_mf3_norel240_bc60_savesol

instancias:
  - ../instancias/instance_C1_C2.txt

output_dir: ../resultados/E01_c1c2_mf3_norel240_bc60_savesol
save_routes: true
repeticiones: 1

grafo:
  nu_1: 0
  l_1: 90
  nu_2: 0
  l_2: 30
  nu_3: 0
  l_3: 30

solver:
  alpha: 50000.0
  f_k: 100.0
  mip_focus: 3
  norel_heur_time: 14400.0
  time_limit: 18000.0
  ...

# Warm start (opcional — ver ej. experimentos/E46_c4_ws_excel_real_norel90_bc30_oficial.yaml)
warm_start:
  rutas_csv: ../instancias/referencias/C4_excel_etiquetado_v2_mf3cov/rutas.csv
  variables_csv: ../instancias/referencias/C4_excel_etiquetado_v2_mf3cov/variables.csv
```

Usar `experimentos/plantillas/base.yaml` como punto de partida.

### 7.1 Opciones del CLI

```bash
python src/ejecutar_experimentos.py --config experimentos/E02_c4_focus.yaml --dry-run
python src/ejecutar_experimentos.py --config experimentos/E02_c4_focus.yaml --max-runs 3
python src/ejecutar_experimentos.py --config experimentos/E02_c4_focus.yaml --only-instance instance_C4.txt
python src/ejecutar_experimentos.py --config experimentos/E02_c4_focus.yaml --allow-dirty
```

### 7.2 Parámetros clave

| Parámetro | Descripción | Valores típicos |
|-----------|-------------|-----------------|
| `alpha` | Penalización por viaje sin cubrir | 1 000 – 50 000 |
| `norel_heur_time` | Segundos de NoRel antes de B&B | 0 – 27 000 |
| `mip_focus` | Estrategia Gurobi | 0–3 (3 = fortalecer cota, adoptado como estándar) |
| `l_1 / l_2 / l_3` | Ventana τ máximo por tipo de arco | 30, 60, 90, 120, 150 |
| `time_limit` | Tiempo máximo de resolución (s) | 900 – 29 700 |
| `max_jornadas_cortas` | Límite de rutas de jornada corta (8h) | 2 – 10 |
| `threads` | Núcleos de CPU para Gurobi | 10 en todos los experimentos de este repo |

---

## 8. Warm Start

El módulo `mdvsp.warm_start` permite inyectar una solución previa (de un run anterior o
construida externamente) como punto de partida del MILP.

### 8.1 Flujo

1. Un experimento con `save_routes: true` genera en `soluciones/`:
   - `run_NNNN_<instancia>.csv` — rutas activas
   - `run_NNNN_<instancia>_variables.csv` — todas las variables del modelo
2. El siguiente experimento referencia esas rutas en su YAML — ya sea desde un run
   propio o desde `instancias/referencias/<carpeta>/` (soluciones de referencia
   pre-calculadas, incluidas en este repo solo para las 5 carpetas usadas por los
   experimentos E46–E49 y E53):
   ```yaml
   warm_start:
     rutas_csv: ../instancias/referencias/C1_C2_excel_v1/rutas.csv
     variables_csv: ../instancias/referencias/C1_C2_excel_v1/variables.csv
   ```
3. `ejecutar_experimentos.py` reconstruye los arcos del grafo a partir de las rutas y los inyecta en Gurobi como MIP start.

### 8.2 Reconstrucción del tipo de arco

El CSV de rutas solo almacena `(nodo, etapa)`. El tipo de arco se deduce unívocamente de las etapas de viajes consecutivos:

| Etapa origen → Etapa destino | Tipo de arco |
|------------------------------|--------------|
| q → q (misma etapa) | A₁ (l=1) |
| 1 → 2 | A₃ — relevo (l=3) |
| 0 → 1 ó 2 → 3 | A₂ — break largo (l=2) |
---

## 9. Visualizaciones

Los módulos del paquete `viz` leen los CSVs de resultados y generan figuras exploratorias en `figuras/` (no incluida en este repo — regenerable):

| Módulo | Genera |
|--------|--------|
| `viz.rutas` | Gantt de rutas: cronograma de viajes por vehículo y depósito |
| `viz.grafo` | Dígrafo de compatibilidad, nodos y arcos coloreados por tipo |
| `viz.asignacion` | Resultados de asignación: cobertura, comparación norel vs warm start |
| `viz.variables` | Variables del modelo: `T[i]`, `P[i]`, `y[i,q]`, `eps[i,w,h]` |
| `viz.logs` | Convergencia B&B: evolución de incumbente y bound |

```bash
python src/viz/rutas.py \
    --instancia instancias/instance_C4.txt \
    --rutas-csv resultados/E02_c4_focus/run_20260517_114528/soluciones/run_0001_instance_C4.csv \
    --salida figuras/gantt/E02_c4_run0001_gantt.png
```

### 9.1 Figuras del capítulo de tesis (distinto de `viz/`)

Las figuras que van dentro del documento de tesis se generan como **TikZ puro** (sin
matplotlib/pgfplots), a partir de las rutas exportadas por **E54–E57** (`E150–E153` en
la tesis):

```bash
python src/analisis_rutas.py              # exporta a analisis/rutas/*.csv
python src/graficos_analisis_tikz.py      # figuras de "Análisis de resultados"
python src/graficos_capitulo4_tikz.py     # resto de figuras ilustrativas
```

---

## 10. Experimentos Incluidos

Los 57 experimentos de este repositorio, agrupados por propósito:

| Grupo | IDs repo | Propósito |
|---|---|---|
| Referencia histórica | E02| Primer óptimo probado (C4), modelo pre-`early_short`/`early_long` |
| Calibración α | E03–E05 | Barrido de penalización por viaje no cubierto (C4) |
| Calibración MIPFocus | E07–E17 | Barrido `mip_focus∈{0,1,2,3}` en las 4 instancias base — mf3 adoptado como estándar |
| B&C 2h (baseline mf3) | E06, E18–E20| Branch & Cut puro, 2h, `mf3`, en las 4 instancias base |
| B&C 5h (extensión) | E33–E36| Extensión a 5h de la config. baseline |
| Instancias reducidas | E21–E32 | `C4_mini`/`C4_mini_mini`: calibración de `mip_focus` y `cuts` en instancias resueltas a optimalidad |
| NoRel | E37–E45 | Heurística NoRel, configuraciones C (90+30min) y D (240+60min), + extendido único (450+45) |
| Warm start real (oficial) | E46–E49, E53 | Warm start desde operación real (Excel EPMTPQ), familia oficial NoRel90+B&C30 |
| Warm start real — control | E50–E52 | Mismos parámetros que E46–E49 pero sin warm start, para aislar su efecto |
| Config. ganadora re-ejecutada | E01, E54–E57 | Re-ejecución determinista de la config. ganadora **con** exportación de rutas — base del análisis de rutas del Capítulo 4 |


---

## 11. Documento de la Tesis (LaTeX)

`formato-tic/` contiene el documento final de la tesis, **compilable de forma
independiente** dentro de este repositorio (no depende de nada fuera de
`tesis-md-vsp-clean/`):

```
formato-tic/
├── documento_tic.tex        # Documento principal — 5 capítulos vía \include
├── TIC_FC_EPN.cls           # Clase oficial EPN (portada, certificaciones, resumen/abstract)
├── referencias-tic.bib      # Bibliografía
├── Imagenes/                # Logos EPN / Facultad de Ciencias (portada)
├── Capitulos-Anexos/
│   ├── cap-introduccion.tex
│   ├── cap-marco-teorico.tex
│   ├── cap-modelo.tex       # Capítulo 3 — formulación MILP completa
│   ├── cap-resultados.tex   # Capítulo 4 — usa \input{../analisis/rutas/tikz/*.tex}
│   └── cap-conclusiones.tex
└── documento_tic.pdf        # PDF compilado (95 págs.)
```

**Dependencia importante:** `cap-resultados.tex` inserta 10 figuras TikZ vía
`\input{../analisis/rutas/tikz/<archivo>.tex}` — rutas relativas que apuntan a
`analisis/rutas/tikz/` (Sección 9.1), un directorio **hermano** de
`formato-tic/` en este mismo repositorio. Por eso `formato-tic/` debe
compilarse siempre desde dentro de `tesis-md-vsp-clean/` (no copiarlo aislado
a otra ubicación sin también `analisis/rutas/tikz/`).

### 11.1 Compilar

```bash
cd formato-tic
pdflatex -interaction=nonstopmode documento_tic.tex
bibtex documento_tic
pdflatex -interaction=nonstopmode documento_tic.tex
pdflatex -interaction=nonstopmode documento_tic.tex
```

Requiere una distribución LaTeX completa (TeX Live o similar) con `babel`
(inglés/español), `bookman`, `hyperref`, `tikz` (con las librerías
`arrows.meta, positioning, bending, shapes.geometric, automata, calc, fit,
backgrounds, decorations.pathreplacing, decorations.markings, babel`),
`booktabs`, `float`, `microtype`. Verificado: **95 páginas, 0 warnings, 0
overfull/underfull, 0 referencias indefinidas**, reproduce exactamente el
`documento_tic.pdf` incluido (mismo tamaño de archivo).

Antes de recompilar desde cero, limpiar tanto los auxiliares de
`documento_tic.*` como los de cada capítulo (`Capitulos-Anexos/*.aux`) — si
solo se borran los primeros, el conteo de páginas queda mal sin ningún
warning que lo delate.

---

## Referencia rápida

```bash
# Verificar instalación
python -c "import sys; sys.path.insert(0,'src'); from mdvsp.instancia import leer_instancia; print('OK')"
pytest tests/ -q

# Reproducir un experimento incluido
python src/ejecutar_experimentos.py --config experimentos/E02_c4_focus.yaml --dry-run
python src/ejecutar_experimentos.py --config experimentos/E02_c4_focus.yaml

# Ver qué código generó un resultado incluido
cat resultados/E02_c4_focus/run_*/config_resuelta.json | python -m json.tool | grep git_commit
```

---

*Repositorio — evidencia computacional de la tesis "Modelos para la asignación de
flota y conductores en los corredores BRT en el sistema de transporte público de Quito".
Gurobi 13.0, Python 3.12.*
