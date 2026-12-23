"""Pórticos sin solución cerrada, contra OpenSees (ver tests/reference/)."""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from loadpath.fea import SemanticFrameInput, solve_semantic_frame

DATA = json.loads((Path(__file__).parent / "reference" / "opensees_frames.json").read_text(encoding="utf-8"))


def _ints(d: dict) -> dict:
    return {int(k): v for k, v in d.items()}


@pytest.mark.parametrize("divisions", [1, 5])
@pytest.mark.parametrize("name", DATA["cases"])
def test_coincide_con_opensees(name, divisions):
    inp, ref = DATA["cases"][name]["input"], DATA["cases"][name]["output"]
    points = {n: (x, 0.0, z) for n, (x, z) in _ints(inp["points"]).items()}
    r = solve_semantic_frame(SemanticFrameInput(
        points=points, lines=_ints(inp["lines"]), supports=_ints(inp["supports"]),
        point_loads_kN=_ints(inp["point_loads"]), distributed_loads_kN_m=_ints(inp["distributed"]),
        end_springs_kNm_rad={k: tuple(math.inf if v is None else v for v in s)
                             for k, s in _ints(inp["springs"]).items()},
        divisions=divisions))
    # 1e-3 kN·m: OpenSees lee el máximo en los nudos de una malla de 200 elementos
    assert r["line_max_moment_kNm"] == pytest.approx(_ints(ref["max_moment_kNm"]), abs=1e-3)
    assert r["line_max_shear_kN"] == pytest.approx(_ints(ref["max_shear_kN"]), abs=1e-3)
    assert r["max_displacement_mm"] == pytest.approx(ref["max_displacement_mm"], rel=1e-4)
    for i, n in enumerate(sorted(points)):
        x, _, z = r["deformed_positions"][3 * i:3 * i + 3]
        got = [(x - points[n][0]) * 1e3, (z - points[n][2]) * 1e3]
        assert got == pytest.approx(ref["point_displacements_mm"][str(n)], abs=1e-3)
