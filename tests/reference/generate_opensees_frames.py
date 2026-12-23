"""Genera `opensees_frames.json`: dos pórticos con uniones semirrígidas en OpenSees.

No importa loadpath ni se ejecuta con pytest; solo hace falta para regenerar los datos:

    pip install openseespy
    python tests/reference/generate_opensees_frames.py

Cada barra se divide en 200 `elasticBeamColumn` y cada resorte es un `zeroLength`
de giro con las traslaciones ligadas. Los máximos se leen en los nudos de esa malla.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import openseespy.opensees as ops

E, A, I = 210e6, 5380e-6, 8.356e-5     # kN/m², m², m⁴
N_DIV = 200
FIXED, PINNED = [1, 1, 1], [1, 1, 0]

# Resorte None = unión continua. Unidades kN, m, rad.
CASES = {
    "dos_aguas_asimetrico": {
        "points": {1: [0, 0], 2: [0, 5], 3: [7, 7.5], 4: [16, 4], 5: [16, 0]},
        "lines": {1: [1, 2], 2: [2, 3], 3: [3, 4], 4: [5, 4]},
        "supports": {1: FIXED, 5: PINNED},
        "point_loads": {2: [20, 0, 0], 3: [0, -15, 8]},
        "distributed": {1: -3, 2: -12, 3: -9},
        "springs": {2: [18000, 40000], 3: [25000, 6000]},
    },
    "dos_plantas": {
        "points": {1: [0, 0], 2: [6, 0], 3: [14, 0], 4: [0, 4], 5: [6, 4], 6: [14, 4], 7: [0, 7.5], 8: [6, 7.5]},
        "lines": {1: [1, 4], 2: [2, 5], 3: [3, 6], 4: [4, 5], 5: [5, 6], 6: [4, 7], 7: [5, 8], 8: [7, 8]},
        "supports": {1: FIXED, 2: FIXED, 3: PINNED},
        "point_loads": {4: [30, 0, 0], 7: [18, 0, 0]},
        "distributed": {4: -20, 5: -28, 8: -14},
        "springs": {2: [20000, None], 4: [12000, 12000], 5: [30000, 0], 8: [5000, 5000]},
    },
}


def solve(case: dict) -> dict:
    ops.wipe()
    ops.model("basic", "-ndm", 2, "-ndf", 3)
    points = case["points"]
    for n, (x, z) in points.items():
        ops.node(n, x, z)
    for n, flags in case["supports"].items():
        ops.fix(n, *flags)
    ops.geomTransf("Linear", 1)
    tag = {"node": 1000, "ele": 0, "mat": 0}

    def new(kind: str) -> int:
        tag[kind] += 1
        return tag[kind]

    def end_node(point: int, R: float | None) -> int:
        if R is None:
            return point
        n, m, e = new("node"), new("mat"), new("ele")
        ops.node(n, *points[point])
        ops.equalDOF(point, n, 1, 2)
        ops.uniaxialMaterial("Elastic", m, float(R))
        ops.element("zeroLength", e, point, n, "-mat", m, "-dir", 6)
        return n

    members = {}
    for line, (a, b) in case["lines"].items():
        Ri, Rj = case["springs"].get(line, [None, None])
        chain = [end_node(a, Ri)]
        for k in range(1, N_DIV):
            n = new("node")
            ops.node(n, *(pa + (pb - pa) * k / N_DIV for pa, pb in zip(points[a], points[b])))
            chain.append(n)
        chain.append(end_node(b, Rj))
        members[line] = []
        for ni, nj in zip(chain, chain[1:]):
            e = new("ele")
            ops.element("elasticBeamColumn", e, ni, nj, A, E, I, 1)
            members[line].append(e)

    ops.timeSeries("Linear", 1)
    ops.pattern("Plain", 1, 1)
    for n, load in case["point_loads"].items():
        ops.load(n, *map(float, load))
    for line, q in case["distributed"].items():
        for e in members[line]:
            ops.eleLoad("-ele", e, "-type", "-beamUniform", float(q))
    ops.constraints("Transformation")
    ops.numberer("RCM")
    ops.system("BandGeneral")
    ops.integrator("LoadControl", 1.0)
    ops.algorithm("Linear")
    ops.analysis("Static")
    if ops.analyze(1) != 0:
        raise RuntimeError("OpenSees no converge")

    def peak(line: int, i: int, j: int) -> float:
        forces = [ops.eleResponse(e, "localForce") for e in members[line]]
        return round(max(max(abs(f[i]), abs(f[j])) for f in forces), 4)

    return {
        "max_moment_kNm": {ln: peak(ln, 2, 5) for ln in members},
        "max_shear_kN": {ln: peak(ln, 1, 4) for ln in members},
        "max_displacement_mm": round(1e3 * max(math.hypot(*ops.nodeDisp(n)[:2]) for n in ops.getNodeTags()), 4),
        "point_displacements_mm": {n: [round(1e3 * d, 4) for d in ops.nodeDisp(n)[:2]] for n in points},
    }


if __name__ == "__main__":
    out = {"program": f"OpenSees {ops.version()}",
           "cases": {name: {"input": c, "output": solve(c)} for name, c in CASES.items()}}
    Path(__file__).with_name("opensees_frames.json").write_text(
        json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
