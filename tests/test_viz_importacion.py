"""Tests de importabilidad y CLI de los visualizadores del paquete viz."""

from __future__ import annotations

import importlib
import inspect
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))


# ---------------------------------------------------------------------------
# Importabilidad sin side effects
# ---------------------------------------------------------------------------

class TestImportabilidad:
    """Verifica que importar los módulos no ejecuta código de nivel módulo."""

    def _importar(self, nombre: str):
        if nombre in sys.modules:
            del sys.modules[nombre]
        return importlib.import_module(nombre)

    def test_importar_asignacion(self):
        assert self._importar("viz.asignacion") is not None

    def test_importar_grafo(self):
        assert self._importar("viz.grafo") is not None

    def test_importar_variables(self):
        assert self._importar("viz.variables") is not None

    def test_asignacion_tiene_main(self):
        mod = self._importar("viz.asignacion")
        assert callable(getattr(mod, "main", None))

    def test_grafo_tiene_main(self):
        mod = self._importar("viz.grafo")
        assert callable(getattr(mod, "main", None))

    def test_variables_tiene_main(self):
        mod = self._importar("viz.variables")
        assert callable(getattr(mod, "main", None))


# ---------------------------------------------------------------------------
# Firmas de main()
# ---------------------------------------------------------------------------

class TestFirmasMain:
    """Verifica que main() acepta exactamente (norel_run, ws_run, instancia, out_dir)."""

    PARAMS_ESPERADOS = ["norel_run", "ws_run", "instancia", "out_dir"]

    def _params(self, nombre: str) -> list[str]:
        mod = importlib.import_module(nombre)
        sig = inspect.signature(mod.main)
        return list(sig.parameters.keys())

    def test_firma_asignacion(self):
        assert self._params("viz.asignacion") == self.PARAMS_ESPERADOS

    def test_firma_grafo(self):
        assert self._params("viz.grafo") == self.PARAMS_ESPERADOS

    def test_firma_variables(self):
        assert self._params("viz.variables") == self.PARAMS_ESPERADOS


# ---------------------------------------------------------------------------
# CLI argparse (--help no debe crashear)
# ---------------------------------------------------------------------------

class TestArgparse:
    """Verifica que el bloque argparse de cada módulo funciona con --help."""

    SCRIPTS = Path(__file__).parent.parent / "viz"

    def _help_exit_code(self, script_name: str) -> int:
        import subprocess
        script = self.SCRIPTS / script_name
        result = subprocess.run(
            [sys.executable, str(script), "--help"],
            capture_output=True,
        )
        return result.returncode

    def test_argparse_asignacion(self):
        assert self._help_exit_code("asignacion.py") == 0

    def test_argparse_grafo(self):
        assert self._help_exit_code("grafo.py") == 0

    def test_argparse_variables(self):
        assert self._help_exit_code("variables.py") == 0
