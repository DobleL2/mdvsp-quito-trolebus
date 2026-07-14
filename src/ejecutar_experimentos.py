from __future__ import annotations

import argparse
import csv
import itertools
import json
import subprocess
import sys
import traceback
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from mdvsp.instancia import leer_instancia
from mdvsp.grafo import ParametrosGrafo
from mdvsp.modelo import ParametrosSolver, exportar_solucion, resolver
from mdvsp.warm_start import resolver_rutas_warm_start
from mdvsp.constantes import STATUS_CON_SOLUCION

try:
    from viz.rutas import visualizar, visualizar_primer_viaje as _viz_primer_viaje
    _VIZ_DISPONIBLE = True
except ImportError:
    _VIZ_DISPONIBLE = False


def _get_git_info() -> dict[str, str]:
    """Devuelve el commit hash corto actual y si el working tree está sucio."""
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL, text=True,
        ).strip()
        porcelain = subprocess.check_output(
            ["git", "status", "--porcelain"],
            stderr=subprocess.DEVNULL, text=True,
        )
        # Solo contar cambios en archivos rastreados (ignorar líneas ?? = untracked)
        dirty = any(
            not line.startswith("??") for line in porcelain.splitlines() if line
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        commit = "unknown"
        dirty = False
    return {"commit": commit, "dirty": dirty}


def _cargar_config(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    if not isinstance(cfg, dict):
        raise ValueError("El archivo de configuracion debe contener un objeto YAML en raiz")
    return cfg


def _validar_config(cfg: dict[str, Any], base_dir: Path) -> None:
    if "instancias" not in cfg or not isinstance(cfg["instancias"], list) or not cfg["instancias"]:
        raise ValueError("'instancias' debe ser una lista no vacia")

    for p in cfg["instancias"]:
        ip = (base_dir / p).resolve() if not Path(p).is_absolute() else Path(p)
        if not ip.exists():
            raise FileNotFoundError(f"Instancia no encontrada: {p}")

    if "solver" in cfg and not isinstance(cfg["solver"], dict):
        raise ValueError("'solver' debe ser un objeto")

    if "sweep" in cfg and not isinstance(cfg["sweep"], dict):
        raise ValueError("'sweep' debe ser un objeto")

    if "grafo_sweep" in cfg and not isinstance(cfg["grafo_sweep"], dict):
        raise ValueError("'grafo_sweep' debe ser un objeto")

    if "warm_start" in cfg:
        ws = cfg["warm_start"]
        if not isinstance(ws, dict):
            raise ValueError("'warm_start' debe ser un objeto")
        tiene_from_run = "from_run" in ws
        tiene_explicito = "rutas_csv" in ws and "variables_csv" in ws
        if not tiene_from_run and not tiene_explicito:
            raise ValueError(
                "'warm_start' requiere 'from_run' o el par 'rutas_csv'+'variables_csv'"
            )


def _resolver_path(path_str: str, base_dir: Path) -> Path:
    p = Path(path_str)
    return p if p.is_absolute() else (base_dir / p)


def _generar_combinaciones(solver_base: dict[str, Any], sweep: dict[str, list[Any]]) -> list[dict[str, Any]]:
    if not sweep:
        return [dict(solver_base)]

    claves = list(sweep.keys())
    valores = []
    for k in claves:
        v = sweep[k]
        if not isinstance(v, list) or len(v) == 0:
            raise ValueError(f"En sweep, '{k}' debe ser una lista no vacia")
        valores.append(v)

    combos = []
    for prod in itertools.product(*valores):
        conf = dict(solver_base)
        for k, val in zip(claves, prod):
            conf[k] = val
        combos.append(conf)
    return combos


def _build_solver_params(cfg_solver: dict[str, Any]) -> ParametrosSolver:
    campos = {f.name for f in ParametrosSolver.__dataclass_fields__.values()}  # type: ignore[attr-defined]
    extras = [k for k in cfg_solver.keys() if k not in campos]
    if extras:
        raise ValueError(f"Parametros solver no reconocidos: {extras}")
    return ParametrosSolver(**cfg_solver)


def _build_grafo_params(cfg_grafo: dict[str, Any]) -> ParametrosGrafo:
    campos = {f.name for f in ParametrosGrafo.__dataclass_fields__.values()}  # type: ignore[attr-defined]
    extras = [k for k in cfg_grafo.keys() if k not in campos]
    if extras:
        raise ValueError(f"Parametros grafo no reconocidos: {extras}")
    return ParametrosGrafo(**cfg_grafo)


def _status_ok(status_str: str) -> bool:
    return status_str in STATUS_CON_SOLUCION


def _mk_logger(log_path: Path):
    def log(msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}] {msg}"
        print(line)
        with log_path.open("a", encoding="utf-8") as lf:
            lf.write(line + "\n")

    return log


def _preparar_experimento(
    output_dir: Path,
    experiment_name: str,
    cfg: dict,
    instancias: list,
    combinaciones: list,
    grafo_combinaciones: list,
    plan: list,
    ws_rutas_csv: str,
    ws_variables_csv: str,
    git_info: dict,
) -> tuple[Path, Any, Path]:
    """Crea el directorio de corrida, el logger y escribe config_resuelta.json."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    exp_dir = output_dir / f"run_{timestamp}"
    exp_dir.mkdir(parents=True, exist_ok=True)
    log = _mk_logger(exp_dir / "run.log")

    repeticiones = int(cfg.get("repeticiones", 1))
    save_routes = bool(cfg.get("save_routes", False))

    git_label = git_info["commit"] + ("+dirty" if git_info["dirty"] else "")
    log(f"Experimento: {experiment_name}  |  git={git_label}  |  script_version={cfg.get('script_version', 'N/A')}")
    log(
        f"Instancias={len(instancias)} combos_solver={len(combinaciones)} "
        f"combos_grafo={len(grafo_combinaciones)} repeticiones={repeticiones} "
        f"total_corridas={len(plan)}"
    )
    if ws_rutas_csv:
        log(f"Warm start: {ws_rutas_csv}")
    else:
        log("Warm start: ninguno")

    (exp_dir / "config_resuelta.json").write_text(
        json.dumps(
            {
                "nombre_experimento": experiment_name,
                "exp_id": cfg.get("exp_id", ""),
                "script_version": cfg.get("script_version", ""),
                "git_commit": git_info["commit"],
                "git_dirty": git_info["dirty"],
                "instancias": instancias,
                "solver_base": cfg.get("solver", {}),
                "grafo": cfg.get("grafo", {}),
                "sweep": cfg.get("sweep", {}),
                "grafo_sweep": cfg.get("grafo_sweep", {}),
                "repeticiones": repeticiones,
                "save_routes": save_routes,
                "corridas_planificadas": len(plan),
                "warm_start_rutas_csv": ws_rutas_csv,
                "warm_start_variables_csv": ws_variables_csv,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    csv_path = exp_dir / "resultados.csv"
    return exp_dir, log, csv_path


def _ejecutar_corrida(
    idx: int,
    total: int,
    run_tuple: tuple,
    base_dir: Path,
    ws_rutas_csv: str,
    ws_variables_csv: str,
    exp_dir: Path,
    log: Any,
    save_routes: bool,
    gantt_dir: Path | None = None,
) -> tuple[dict, bool]:
    """Ejecuta una corrida individual y devuelve (row_dict, interrupted)."""
    inst_rel, rep, combo_id, solver_cfg, grafo_combo_id, grafo_cfg_run = run_tuple
    run_id = f"run_{idx:04d}"
    inst_path = _resolver_path(inst_rel, base_dir)
    grafo_params = _build_grafo_params(grafo_cfg_run)

    log(
        f"[{idx}/{total}] {run_id} -> {Path(inst_rel).name} "
        f"| combo_solver {combo_id} | combo_grafo {grafo_combo_id} | rep {rep}"
    )
    log(
        "    solver="
        f"alpha={solver_cfg.get('alpha')} f_k={solver_cfg.get('f_k')} Delta_2={solver_cfg.get('Delta_2')} "
        f"P1a={solver_cfg.get('P1a')} P1b={solver_cfg.get('P1b')} P3a={solver_cfg.get('P3a')} P3b={solver_cfg.get('P3b')} "
        f"D1j={solver_cfg.get('D1j')} D2j={solver_cfg.get('D2j')} max_jornadas_cortas={solver_cfg.get('max_jornadas_cortas')} "
        f"tl={solver_cfg.get('time_limit')} norel={solver_cfg.get('norel_heur_time', 0)}"
    )
    log(
        f"    grafo="
        f"nu1={grafo_params.nu_1} l1={grafo_params.l_1} "
        f"nu2={grafo_params.nu_2} l2={grafo_params.l_2} "
        f"nu3={grafo_params.nu_3} l3={grafo_params.l_3} "
        f"tau_max={grafo_params.tau_max}"
    )

    instancia = leer_instancia(inst_path)
    solver_cfg_run = dict(solver_cfg)
    gurobi_log = exp_dir / f"gurobi_{run_id}.log"
    solver_cfg_run["gurobi_log_file"] = str(gurobi_log)
    solver_cfg_run["relax_log_file"] = str(exp_dir / f"relax_{run_id}.log")
    solver_cfg_run["grafo_output_path"] = str(exp_dir / f"grafo_{run_id}")
    solver_cfg_run.setdefault("gurobi_console", True)
    if ws_rutas_csv:
        solver_cfg_run["warm_start_rutas_csv"] = ws_rutas_csv
        solver_cfg_run["warm_start_variables_csv"] = ws_variables_csv
    solver_params = _build_solver_params(solver_cfg_run)

    interrupted = False
    try:
        resultado = resolver(instancia, params_solver=solver_params, params_grafo=grafo_params)
    except KeyboardInterrupt:
        interrupted = True
        log(f"    interrupcion manual recibida en {run_id} — guardando resultado parcial")

    vehiculos = sum(resultado.n_vehiculos.values())
    no_cub = len(resultado.viajes_sin_cubrir)
    rutas_cnt = len(resultado.rutas)
    log(
        "    resultado="
        f"status={resultado.status_str} obj={resultado.obj_value} bound={resultado.obj_bound} gap={resultado.gap} "
        f"cpu={resultado.tiempo_cpu:.2f}s veh={vehiculos} no_cub={no_cub} rutas={rutas_cnt}"
    )
    if rutas_cnt == 0 or vehiculos == 0:
        log("    alerta=solucion sin rutas activas")

    rutas_csv_s = ""
    rutas_md_s = ""
    variables_csv_s = ""
    if save_routes and _status_ok(resultado.status_str):
        base = exp_dir / "soluciones" / f"{run_id}_{inst_path.stem}"
        csv_sol, md_sol, vars_sol = exportar_solucion(resultado, base)
        rutas_csv_s = str(csv_sol.relative_to(exp_dir))
        rutas_md_s = str(md_sol.relative_to(exp_dir))
        variables_csv_s = str(vars_sol.relative_to(exp_dir))

        if _VIZ_DISPONIBLE and gantt_dir is not None:
            inst_stem = inst_path.stem.replace("instance_", "")
            titulo_gantt = (
                f"{gantt_dir.name}  |  {run_id}  |  inst: {inst_stem}\n"
                f"status={resultado.status_str}   obj={resultado.obj_value}   "
                f"gap={resultado.gap:.4f}   cpu={resultado.tiempo_cpu:.0f}s"
            )
            try:
                gantt_path = gantt_dir / f"gantt_{run_id}_{inst_stem}.png"
                visualizar(inst_path, csv_sol, gantt_path,
                           max_rutas=None, titulo=titulo_gantt)
                log(f"    gantt guardado en: {gantt_path.relative_to(exp_dir.parent.parent.parent)}")
            except Exception as e:
                log(f"    alerta=gantt_run no generado: {e}")
            try:
                pv_path = gantt_dir / f"gantt_{run_id}_{inst_stem}_primer_viaje.png"
                _viz_primer_viaje(inst_path, csv_sol, pv_path,
                                  relativo=True, titulo=titulo_gantt)
                log(f"    gantt_primer_viaje guardado en: {pv_path.relative_to(exp_dir.parent.parent.parent)}")
            except Exception as e:
                log(f"    alerta=gantt_primer_viaje no generado: {e}")

    row = {
        "run_id": run_id,
        "instancia": str(inst_path),
        "repeticion": rep,
        "combo_id": combo_id,
        "grafo_combo_id": grafo_combo_id,
        "status": resultado.status_str,
        "obj_value": resultado.obj_value,
        "obj_bound": resultado.obj_bound,
        "gap": resultado.gap,
        "tiempo_cpu": resultado.tiempo_cpu,
        "vehiculos_totales": vehiculos,
        "viajes_sin_cubrir": no_cub,
        "rutas_count": rutas_cnt,
        "num_vars": resultado.num_vars,
        "num_constrs": resultado.num_constrs,
        "num_nodes": resultado.num_nodes,
        "lp_root_bound": resultado.lp_root_bound,
        "rutas_csv": rutas_csv_s,
        "rutas_md": rutas_md_s,
        "variables_csv": variables_csv_s,
        "gurobi_log": str(gurobi_log.relative_to(exp_dir)),
        "grafo_params_json": json.dumps(asdict(grafo_params), ensure_ascii=False),
        "solver_params_json": json.dumps(asdict(solver_params), ensure_ascii=False),
    }
    return row, interrupted


def _run_one(cfg_path: Path, args: argparse.Namespace) -> dict:
    """Ejecuta un experimento individual. Siempre devuelve un dict con status y detalle."""
    try:
        base_dir = cfg_path.parent
        cfg = _cargar_config(cfg_path)
        _validar_config(cfg, base_dir)

        git_info = _get_git_info()
        if git_info["dirty"] and not args.allow_dirty:
            print(
                f"ERROR (R1): hay cambios sin commitear en el repositorio.\n"
                f"Commitea el código antes de correr para garantizar trazabilidad.\n"
                f"Si solo querés probar algo rápido (sin registrar): agrega --allow-dirty"
            )
            return {"exp": cfg_path.name, "status": "ERROR", "detalle": "R1: working tree sucio"}

        experiment_name = cfg.get("nombre_experimento", cfg_path.stem)
        output_dir = _resolver_path(cfg.get("output_dir", f"Modelo/experimentos/{experiment_name}"), base_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        solver_base = cfg.get("solver", {})
        grafo_cfg = cfg.get("grafo", {})
        sweep = cfg.get("sweep", {})
        grafo_sweep = cfg.get("grafo_sweep", {})
        save_routes = bool(cfg.get("save_routes", False))
        repeticiones = max(1, int(cfg.get("repeticiones", 1)))

        ws_rutas_csv: str = ""
        ws_variables_csv: str = ""
        ws_cfg = cfg.get("warm_start", None)
        if ws_cfg:
            try:
                ws_r, ws_v = resolver_rutas_warm_start(ws_cfg, base_dir)
                ws_rutas_csv = str(ws_r)
                ws_variables_csv = str(ws_v)
            except (FileNotFoundError, ValueError) as exc:
                raise ValueError(f"Error al resolver warm_start: {exc}") from exc

        combinaciones = _generar_combinaciones(solver_base, sweep)
        grafo_combinaciones = _generar_combinaciones(grafo_cfg, grafo_sweep)
        instancias = cfg["instancias"]
        if args.only_instance is not None:
            instancias = [p for p in instancias if Path(p).name == args.only_instance]
            if not instancias:
                raise ValueError(f"No se encontro instancia con nombre: {args.only_instance}")

        plan = []
        for inst in instancias:
            for ridx in range(repeticiones):
                for gcidx, gcomb in enumerate(grafo_combinaciones, start=1):
                    for cidx, comb in enumerate(combinaciones, start=1):
                        plan.append((inst, ridx + 1, cidx, comb, gcidx, gcomb))

        if args.max_runs and args.max_runs > 0:
            plan = plan[: args.max_runs]

        if args.dry_run:
            print(f"Experimento: {experiment_name}")
            print(f"Instancias: {len(instancias)}")
            print(f"Combinaciones solver: {len(combinaciones)}")
            print(f"Combinaciones grafo: {len(grafo_combinaciones)}")
            print(f"Repeticiones: {repeticiones}")
            print(f"Corridas planificadas: {len(plan)}")
            if ws_rutas_csv:
                print(f"Warm start: {ws_rutas_csv}")
            else:
                print("Warm start: ninguno")
            if plan:
                print("Ejemplo primera corrida:")
                ex = plan[0]
                print(f"  instancia={ex[0]}, rep={ex[1]}, combo={ex[2]}, params={ex[3]}")
            return {"exp": cfg_path.name, "status": "OK", "detalle": f"dry-run: {len(plan)} corridas"}

        exp_dir, log, csv_path = _preparar_experimento(
            output_dir, experiment_name, cfg,
            instancias, combinaciones, grafo_combinaciones,
            plan, ws_rutas_csv, ws_variables_csv, git_info,
        )

        _ROOT = Path(__file__).parent.parent
        gantt_dir = _ROOT / "figuras" / "gantt" / output_dir.name if save_routes else None

        campos = [
            "run_id", "instancia", "repeticion", "combo_id", "grafo_combo_id",
            "status", "obj_value", "obj_bound", "gap", "tiempo_cpu",
            "vehiculos_totales", "viajes_sin_cubrir", "rutas_count",
            "num_vars", "num_constrs", "num_nodes", "lp_root_bound",
            "rutas_csv", "rutas_md", "variables_csv", "gurobi_log",
            "grafo_params_json", "solver_params_json",
        ]

        interrupted = False
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=campos)
            writer.writeheader()
            ok_with_routes = 0
            best_obj: float | None = None
            best_run = ""

            for idx, run_tuple in enumerate(plan, start=1):
                row, interrupted = _ejecutar_corrida(
                    idx, len(plan), run_tuple, base_dir,
                    ws_rutas_csv, ws_variables_csv, exp_dir, log, save_routes,
                    gantt_dir=gantt_dir,
                )
                writer.writerow(row)
                f.flush()
                if row["obj_value"] is not None and (best_obj is None or row["obj_value"] < best_obj):
                    best_obj = row["obj_value"]
                    best_run = row["run_id"]
                if row.get("rutas_count", 0) > 0:
                    ok_with_routes += 1
                if interrupted:
                    break

        log(f"Resumen final: corridas={len(plan)}, corridas_con_rutas={ok_with_routes}, mejor_obj={best_obj}, mejor_run={best_run}")
        log(f"Resultados guardados en: {csv_path}")

        if interrupted:
            return {"exp": cfg_path.name, "status": "INTERRUPTED", "detalle": f"mejor_obj={best_obj}"}
        return {"exp": cfg_path.name, "status": "OK", "detalle": f"mejor_obj={best_obj}"}

    except KeyboardInterrupt:
        return {"exp": cfg_path.name, "status": "INTERRUPTED", "detalle": "interrupcion manual"}
    except Exception as exc:
        traceback.print_exc()
        return {"exp": cfg_path.name, "status": "ERROR", "detalle": str(exc)}


def _run_batch(batch_path: Path, args: argparse.Namespace) -> None:
    """Lee un YAML batch y ejecuta los experimentos listados secuencialmente."""
    with batch_path.open(encoding="utf-8") as f:
        batch_cfg = yaml.safe_load(f)

    if not isinstance(batch_cfg, dict):
        print("ERROR: el archivo batch debe contener un objeto YAML en raiz")
        sys.exit(1)

    nombre = batch_cfg.get("nombre_batch", batch_path.stem)
    continuar = batch_cfg.get("continuar_en_error", True)
    exp_rels = batch_cfg.get("experimentos", [])

    if not exp_rels:
        print("ERROR: el batch no tiene experimentos listados")
        sys.exit(1)

    exp_paths = [(batch_path.parent / p).resolve() for p in exp_rels]

    print(f"\n{'='*52}")
    print(f"BATCH: {nombre}  ({len(exp_paths)} experimentos)")
    print(f"{'='*52}\n")

    resultados = []
    for i, ep in enumerate(exp_paths, 1):
        print(f"\n--- [{i}/{len(exp_paths)}] {ep.name} ---")
        r = _run_one(ep, args)
        resultados.append(r)
        if r["status"] in ("ERROR", "INTERRUPTED") and not continuar:
            print(f"continuar_en_error=false — deteniendo batch.")
            break

    print(f"\n{'='*52}")
    print(f"RESUMEN BATCH: {nombre}")
    print(f"{'='*52}")
    for r in resultados:
        print(f"  [{r['status']:12s}] {r['exp']}  —  {r['detalle']}")
    n_ok = sum(1 for r in resultados if r["status"] == "OK")
    print(f"\n{n_ok}/{len(resultados)} experimentos completados sin error.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Runner de experimentos para modelo v4")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--config", type=Path, help="YAML de un único experimento")
    group.add_argument("--batch", type=Path, help="YAML batch con lista de experimentos a correr secuencialmente")
    parser.add_argument("--dry-run", action="store_true", help="Solo muestra corridas planificadas")
    parser.add_argument("--max-runs", type=int, default=0, help="Limitar numero total de corridas (0 = sin limite)")
    parser.add_argument("--only-instance", type=str, default=None, help="Ejecutar solo una instancia por nombre de archivo")
    parser.add_argument("--allow-dirty", action="store_true", help="Permite correr con cambios sin commitear (solo para pruebas rapidas, no registrar el resultado)")
    args = parser.parse_args()

    if args.batch:
        _run_batch(args.batch.resolve(), args)
    else:
        result = _run_one(args.config.resolve(), args)
        if result["status"] == "ERROR":
            sys.exit(1)


if __name__ == "__main__":
    main()
