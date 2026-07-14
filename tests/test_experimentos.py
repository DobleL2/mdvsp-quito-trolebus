"""Tests de _preparar_experimento — única subfunción de ejecutar_experimentos_v4 testeable sin Gurobi."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from experimentos import _preparar_experimento


# ---------------------------------------------------------------------------
# Fixture local
# ---------------------------------------------------------------------------

@pytest.fixture
def args_pe(tmp_path: Path) -> dict:
    """Argumentos mínimos para _preparar_experimento."""
    return dict(
        output_dir=tmp_path / "output",
        experiment_name="exp_test",
        cfg={"repeticiones": 1, "save_routes": False},
        instancias=["inst_A.txt"],
        combinaciones=[{"alpha": 1000}],
        grafo_combinaciones=[{}],
        plan=[("inst_A.txt", 1, 1, {"alpha": 1000}, 1, {})],
        ws_rutas_csv="",
        ws_variables_csv="",
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestPrepararExperimento:
    def _llamar(self, args_pe):
        exp_dir, log, csv_path = _preparar_experimento(**args_pe)
        return exp_dir, log, csv_path

    def test_pe_crea_exp_dir(self, args_pe):
        exp_dir, _, _ = self._llamar(args_pe)
        assert exp_dir.exists()

    def test_pe_nombre_timestamp(self, args_pe):
        exp_dir, _, _ = self._llamar(args_pe)
        assert re.match(r"run_\d{8}_\d{6}", exp_dir.name)

    def test_pe_crea_config_json(self, args_pe):
        exp_dir, _, _ = self._llamar(args_pe)
        assert (exp_dir / "config_resuelta.json").exists()

    def test_pe_config_tiene_campos(self, args_pe):
        exp_dir, _, _ = self._llamar(args_pe)
        data = json.loads((exp_dir / "config_resuelta.json").read_text(encoding="utf-8"))
        for campo in ("nombre_experimento", "instancias", "corridas_planificadas"):
            assert campo in data

    def test_pe_csv_path_nombre(self, args_pe):
        _, _, csv_path = self._llamar(args_pe)
        assert csv_path.name == "resultados.csv"

    def test_pe_log_escribe_run_log(self, args_pe):
        exp_dir, log, _ = self._llamar(args_pe)
        log("mensaje_unico_test_xyz")
        contenido = (exp_dir / "run.log").read_text(encoding="utf-8")
        assert "mensaje_unico_test_xyz" in contenido

    def test_pe_sin_ws_log_dice_ninguno(self, args_pe):
        exp_dir, _, _ = self._llamar(args_pe)
        contenido = (exp_dir / "run.log").read_text(encoding="utf-8")
        assert "ninguno" in contenido
