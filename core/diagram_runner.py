"""Safely execute LLM-generated `diagrams` Python code in a subprocess.

The runner writes the script to a temp directory, executes it under a fresh
Python interpreter with a timeout, and returns the path to the rendered PNG.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

DEFAULT_OUTPUT_DIR = Path("output/diagrams")
DEFAULT_TIMEOUT_SECONDS = 60

# Imports the generated script is allowed to use. The check is intentionally
# strict - any import outside this allowlist aborts execution before the
# subprocess starts.
_ALLOWED_IMPORT_PREFIXES = (
    "diagrams",
    "os",
)

_IMPORT_RE = re.compile(r"^\s*(?:from|import)\s+([a-zA-Z0-9_\.]+)", re.MULTILINE)
_FORBIDDEN_PATTERNS = (
    "subprocess",
    "socket",
    "shutil",
    "open(",
    "__import__",
    "eval(",
    "exec(",
    "pty",
    "ctypes",
    "requests",
    "urllib",
    "http.client",
)


class DiagramRunnerError(RuntimeError):
    """Raised when the diagram script cannot be validated or executed."""


@dataclass
class DiagramRunResult:
    image_path: Path
    script_path: Path
    stdout: str
    stderr: str


def render_diagram(
    diagram_code: str,
    output_dir: Path | str = DEFAULT_OUTPUT_DIR,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
) -> DiagramRunResult:
    """Render the architecture diagram defined by `diagram_code`.

    Steps:
      1. Sanity-check the script (allowlist of imports, forbidden patterns).
      2. Verify Graphviz `dot` is on PATH - the `diagrams` library requires it.
      3. Write the script into an isolated temp dir.
      4. Execute it as a subprocess with a wall-clock timeout, exporting
         `DIAGRAM_OUT` so the script writes the PNG to a known path.
      5. Copy the PNG into `output_dir` and return its path.
    """
    if not diagram_code or not diagram_code.strip():
        raise DiagramRunnerError("Refusing to run empty diagram code.")

    _validate_script(diagram_code)
    _ensure_graphviz_available()

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    run_id = uuid.uuid4().hex[:8]
    with tempfile.TemporaryDirectory(prefix=f"autoarch-{run_id}-") as tmp:
        tmp_path = Path(tmp)
        script_path = tmp_path / "diagram_script.py"
        script_path.write_text(diagram_code, encoding="utf-8")

        diagram_basename = f"architecture_{run_id}"
        env = os.environ.copy()
        env["DIAGRAM_OUT"] = diagram_basename
        # Avoid pulling in pyc files in user-controlled code.
        env["PYTHONDONTWRITEBYTECODE"] = "1"

        try:
            completed = subprocess.run(
                [sys.executable, str(script_path)],
                cwd=tmp_path,
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise DiagramRunnerError(
                f"Diagram rendering timed out after {timeout_seconds}s."
            ) from exc

        if completed.returncode != 0:
            raise DiagramRunnerError(
                "Diagram script failed.\n"
                f"--- stdout ---\n{completed.stdout}\n"
                f"--- stderr ---\n{completed.stderr}"
            )

        produced = _locate_png(tmp_path, diagram_basename)
        if produced is None:
            raise DiagramRunnerError(
                "Diagram script ran but produced no PNG. "
                f"Working dir contents: {[p.name for p in tmp_path.iterdir()]}"
            )

        final_path = out_dir / f"{diagram_basename}.png"
        shutil.copy2(produced, final_path)

        # Persist a copy of the script next to the rendered image for debugging.
        saved_script = out_dir / f"{diagram_basename}.py"
        shutil.copy2(script_path, saved_script)

        return DiagramRunResult(
            image_path=final_path,
            script_path=saved_script,
            stdout=completed.stdout,
            stderr=completed.stderr,
        )


def _validate_script(code: str) -> None:
    for pattern in _FORBIDDEN_PATTERNS:
        if pattern in code:
            raise DiagramRunnerError(
                f"Diagram script contains a forbidden pattern: {pattern!r}."
            )

    for match in _IMPORT_RE.finditer(code):
        module = match.group(1).split(".")[0]
        if module not in _ALLOWED_IMPORT_PREFIXES:
            raise DiagramRunnerError(
                f"Diagram script imports disallowed module: {module!r}. "
                f"Allowed roots: {_ALLOWED_IMPORT_PREFIXES}."
            )


def _ensure_graphviz_available() -> None:
    if shutil.which("dot") is None:
        raise DiagramRunnerError(
            "Graphviz `dot` executable not found on PATH. "
            "Install Graphviz (e.g. `brew install graphviz` on macOS, "
            "`sudo apt-get install graphviz` on Debian/Ubuntu, "
            "or download from https://graphviz.org/download/) and retry."
        )


def _locate_png(directory: Path, basename: str) -> Path | None:
    expected = directory / f"{basename}.png"
    if expected.exists():
        return expected
    # `diagrams` may slugify the filename - fall back to any PNG produced.
    pngs = sorted(directory.glob("*.png"))
    return pngs[0] if pngs else None
