"""Mapeo semántico -> malla MEF (``GeometryMapping``) y solver de pórticos 2D
con uniones semirrígidas (Monforton-Wu / EN 1993-1-8) y cargas distribuidas.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Dict, List, Tuple
import math
import numpy as np

from .semi_rigid import (
    classify_connection_ec3,
    semi_rigid_bending_stiffness,
    semi_rigid_equivalent_loads,
    semi_rigid_member_displacements,
)


@dataclass
class GeometryMapping:
    """Mapeo bidireccional entre geometría semántica y malla discreta MEF."""

    point_to_nodes: Dict[int, int] = field(default_factory=dict)
    line_to_elements: Dict[int, List[int]] = field(default_factory=dict)
    nodes: List[Tuple[float, float, float]] = field(default_factory=list)
    elements: List[Tuple[int, int]] = field(default_factory=list)


@dataclass
class SemanticFrameInput:
    """Modelo semántico de pórtico plano X-Z con apoyos, cargas y resortes rotacionales.

    Todas las barras comparten E, A e I. Cada tupla de `points` es (x, y, z) en m, con
    la misma y para todos. `supports` y `point_loads_kN` siguen el orden (x, z, giro);
    el giro positivo va de x hacia z. `distributed_loads_kN_m` es perpendicular a la
    barra, positiva hacia la izquierda al recorrerla del primer al segundo punto
    (en una viga de izquierda a derecha, hacia arriba), y referida a su longitud.
    `end_springs_kNm_rad` da (R_inicio, R_fin): 0 es rótula y `math.inf` unión continua.

    `braced` elige el límite de unión rígida de EN 1993-1-8 §5.2.2.5: 8 si el
    arriostramiento reduce el desplazamiento horizontal al menos un 80 %, 25 si no.
    El valor por defecto es el exigente, porque este solver no modela arriostramientos.
    """

    points: Dict[int, Tuple[float, float, float]]
    lines: Dict[int, Tuple[int, int]]
    supports: Dict[int, Tuple[bool, bool, bool]] = field(default_factory=dict)
    point_loads_kN: Dict[int, Tuple[float, float, float]] = field(default_factory=dict)
    distributed_loads_kN_m: Dict[int, float] = field(default_factory=dict)
    end_springs_kNm_rad: Dict[int, Tuple[float, float]] = field(default_factory=dict)
    E_MPa: float = 210_000.0
    A_mm2: float = 5_380.0
    I_mm4: float = 8.356e7
    divisions: int = 5
    braced: bool = False


def build_frame_mesh(inp: SemanticFrameInput) -> GeometryMapping:
    """Subdivide cada barra semántica en ``inp.divisions`` elementos finitos
    manteniendo invariantes ``point_to_nodes`` y ``line_to_elements``.
    """
    n_div = max(1, int(inp.divisions))
    point_to_nodes: Dict[int, int] = {}
    line_to_elements: Dict[int, List[int]] = {}
    nodes: List[Tuple[float, float, float]] = []
    elements: List[Tuple[int, int]] = []

    for pt_id in sorted(inp.points.keys()):
        c = inp.points[pt_id]
        point_to_nodes[pt_id] = len(nodes)
        nodes.append((float(c[0]), float(c[1]), float(c[2])))

    for line_id in sorted(inp.lines.keys()):
        p1, p2 = inp.lines[line_id]
        n1 = point_to_nodes[p1]
        n2 = point_to_nodes[p2]
        c1, c2 = nodes[n1], nodes[n2]

        chain: List[int] = [n1]
        for k in range(1, n_div):
            t = k / float(n_div)
            chain.append(len(nodes))
            nodes.append((
                c1[0] + t * (c2[0] - c1[0]),
                c1[1] + t * (c2[1] - c1[1]),
                c1[2] + t * (c2[2] - c1[2]),
            ))
        chain.append(n2)

        el_ids: List[int] = []
        for k in range(n_div):
            el_ids.append(len(elements))
            elements.append((chain[k], chain[k + 1]))
        line_to_elements[line_id] = el_ids

    return GeometryMapping(
        point_to_nodes=point_to_nodes,
        line_to_elements=line_to_elements,
        nodes=nodes,
        elements=elements,
    )


def _validate(inp: SemanticFrameInput) -> None:
    """Rechaza lo que el solver plano no puede representar, en vez de ignorarlo."""
    for name, value in (("E_MPa", inp.E_MPa), ("A_mm2", inp.A_mm2), ("I_mm4", inp.I_mm4)):
        if not (math.isfinite(value) and value > 0.0):
            raise ValueError(f"{name} debe ser finito y > 0")
    if not all(math.isfinite(v) for c in inp.points.values() for v in c):
        raise ValueError("las coordenadas deben ser finitas")
    ys = [c[1] for c in inp.points.values()]
    if ys and max(ys) - min(ys) > 1e-9:
        raise ValueError("los puntos deben estar en un mismo plano X-Z (y constante)")
    for line_id, ends in inp.lines.items():
        if any(p not in inp.points for p in ends):
            raise ValueError(f"la barra {line_id} usa un punto inexistente")
        a, b = (inp.points[p] for p in ends)
        if math.hypot(b[0] - a[0], b[2] - a[2]) < 1e-9:
            raise ValueError(f"la barra {line_id} tiene longitud nula")
    for what, refs, valid in (
        ("apoyo", inp.supports, inp.points),
        ("carga puntual", inp.point_loads_kN, inp.points),
        ("carga repartida", inp.distributed_loads_kN_m, inp.lines),
        ("resorte", inp.end_springs_kNm_rad, inp.lines),
    ):
        missing = [k for k in refs if k not in valid]
        if missing:
            raise ValueError(f"{what} en punto o barra inexistente: {missing}")
    loads = [v for f in inp.point_loads_kN.values() for v in f]
    if not all(math.isfinite(v) for v in [*loads, *inp.distributed_loads_kN_m.values()]):
        raise ValueError("las cargas deben ser finitas")
    if not all(r >= 0.0 for pair in inp.end_springs_kNm_rad.values() for r in pair):
        raise ValueError("los resortes deben ser >= 0")


@dataclass
class _Element:
    """Subelemento ensamblado; magnitudes en ejes locales, N y m."""

    line_id: int
    dofs: List[int]
    T: np.ndarray
    k: np.ndarray
    f: np.ndarray       # cargas equivalentes ya condensadas
    kb: np.ndarray      # flexión sin resortes
    fb: np.ndarray      # cargas de biempotramiento sin condensar
    springs: Tuple[float, float]
    q: float
    L: float
    EI: float

    def internal_extremes(self, u: np.ndarray) -> Tuple[float, float, float]:
        """|M| máx, |V| máx y desplazamiento máx del subelemento, incluido su interior."""
        ul = self.T @ u[self.dofs]
        fi = self.k @ ul - self.f
        V0, M0, V1, M1 = fi[1], fi[2], fi[4], fi[5]
        moment = max(abs(M0), abs(M1))
        if self.q != 0.0:
            x0 = -V0 / self.q  # cortante nulo: M(x) = −M0 + V0·x + q·x²/2
            if 0.0 < x0 < self.L:
                moment = max(moment, abs(-M0 + V0 * x0 + 0.5 * self.q * x0 ** 2))

        # Deformada exacta (Hermite más solución particular de q), muestreada en 201 puntos
        v0, t0, v1, t1 = semi_rigid_member_displacements(
            self.kb, self.fb, ul[[1, 2, 4, 5]], *self.springs)
        s = np.linspace(0.0, 1.0, 201)
        L = self.L
        v = (v0 * (1 - 3 * s**2 + 2 * s**3) + t0 * L * (s - 2 * s**2 + s**3)
             + v1 * (3 * s**2 - 2 * s**3) + t1 * L * (s**3 - s**2)
             + self.q * L**4 * s**2 * (1 - s)**2 / (24 * self.EI))
        axial = ul[0] + s * (ul[3] - ul[0])
        return moment, max(abs(V0), abs(V1)), float(np.max(np.hypot(axial, v)))


def _assemble(inp: SemanticFrameInput, mapping: GeometryMapping):
    """Rigidez global, cargas globales y subelementos. GDL [ux, uz, ry] por nudo."""
    n_dof = 3 * len(mapping.nodes)
    EI = float(inp.E_MPa) * float(inp.I_mm4) * 1e-6     # N·m²
    EA = float(inp.E_MPa) * float(inp.A_mm2)            # N
    K = np.zeros((n_dof, n_dof))
    F = np.zeros(n_dof)

    for pt_id, load in inp.point_loads_kN.items():
        ni = mapping.point_to_nodes[pt_id]
        F[3 * ni:3 * ni + 3] += np.array(load, dtype=float) * 1e3

    elements: List[_Element] = []
    for line_id, el_indices in mapping.line_to_elements.items():
        Ri, Rj = (float(r) * 1e3 for r in inp.end_springs_kNm_rad.get(line_id, (math.inf, math.inf)))
        q = float(inp.distributed_loads_kN_m.get(line_id, 0.0)) * 1e3
        for pos, e_idx in enumerate(el_indices):
            na, nb = mapping.elements[e_idx]
            ca, cb = mapping.nodes[na], mapping.nodes[nb]
            L = math.hypot(cb[0] - ca[0], cb[2] - ca[2])
            c, s = (cb[0] - ca[0]) / L, (cb[2] - ca[2]) / L
            # El resorte solo existe en los extremos de la barra semántica
            springs = (Ri if pos == 0 else math.inf, Rj if pos == len(el_indices) - 1 else math.inf)

            kb = EI / L**3 * np.array([
                [12.0, 6 * L, -12.0, 6 * L],
                [6 * L, 4 * L**2, -6 * L, 2 * L**2],
                [-12.0, -6 * L, 12.0, -6 * L],
                [6 * L, 2 * L**2, -6 * L, 4 * L**2],
            ])
            fb = q * L * np.array([0.5, L / 12.0, 0.5, -L / 12.0])
            b_idx = [1, 2, 4, 5]
            k_loc = np.zeros((6, 6))
            k_loc[np.ix_([0, 3], [0, 3])] = EA / L * np.array([[1.0, -1.0], [-1.0, 1.0]])
            k_loc[np.ix_(b_idx, b_idx)] = semi_rigid_bending_stiffness(kb, *springs)
            f_loc = np.zeros(6)
            f_loc[b_idx] = semi_rigid_equivalent_loads(kb, fb, *springs)

            T = np.zeros((6, 6))
            T[:3, :3] = T[3:, 3:] = [[c, s, 0.0], [-s, c, 0.0], [0.0, 0.0, 1.0]]
            dofs = [*range(3 * na, 3 * na + 3), *range(3 * nb, 3 * nb + 3)]
            K[np.ix_(dofs, dofs)] += T.T @ k_loc @ T
            F[dofs] += T.T @ f_loc
            elements.append(_Element(line_id, dofs, T, k_loc, f_loc, kb, fb, springs, q, L, EI))
    return K, F, elements


def _free_dofs(inp: SemanticFrameInput, mapping: GeometryMapping, K: np.ndarray, F: np.ndarray) -> np.ndarray:
    """GDL incógnita: sin apoyo y con rigidez.

    Un nudo al que solo llegan rótulas no tiene rigidez de giro; ese giro no está
    definido ni influye en las barras, así que se excluye (salvo que se cargue).
    """
    fixed = {3 * mapping.point_to_nodes[p] + d
             for p, flags in inp.supports.items() for d in range(3) if flags[d]}
    k_ref = float(np.max(np.diag(K)))
    free = []
    for d in range(len(F)):
        if d in fixed:
            continue
        if d % 3 == 2 and K[d, d] <= 1e-12 * k_ref:
            if F[d] != 0.0:
                raise ValueError("mecanismo: momento aplicado en un nudo articulado")
            continue
        free.append(d)
    return np.array(free, dtype=int)


def _check_stable(inp: SemanticFrameInput) -> None:
    """Detecta mecanismos: `np.linalg.solve` no siempre falla con una matriz singular.

    Se mira con una división por barra, porque el condicionamiento crece con la
    subdivisión pero la estabilidad no depende de ella. La matriz se escala por su
    diagonal para que el umbral no dependa de unidades.
    """
    coarse = replace(inp, divisions=1)
    mapping = build_frame_mesh(coarse)
    K, F, _ = _assemble(coarse, mapping)
    free = _free_dofs(coarse, mapping, K, F)
    if free.size == 0:
        return
    Kff = K[np.ix_(free, free)]
    d = np.diag(Kff)
    if np.min(d) <= 0.0 or np.linalg.eigvalsh(Kff / np.sqrt(np.outer(d, d)))[0] < 1e-11:
        raise ValueError("la estructura es un mecanismo: faltan apoyos o sobran rótulas")


def _classify_line(inp: SemanticFrameInput, line_id: int) -> str:
    """Clase de la unión menos rígida de la barra, o `not_classified` en pilares.

    Los límites 0,5 y 8/25 son de uniones viga-pilar y usan EI/L de la viga; las
    bases de pilar tienen criterio propio, en `classify_column_base_ec3`, que en
    pórticos arriostrados necesita una esbeltez que este modelo no conoce.
    """
    if line_id not in inp.end_springs_kNm_rad:
        return "rigid"
    a, b = (inp.points[p] for p in inp.lines[line_id])
    L = math.hypot(b[0] - a[0], b[2] - a[2])
    if abs(b[0] - a[0]) < 1e-6 * L:
        return "not_classified"
    info = classify_connection_ec3(
        Sj_ini=min(inp.end_springs_kNm_rad[line_id]),
        EI=inp.E_MPa * inp.I_mm4 * 1e-9, L=L, braced=inp.braced)
    return info["classification"].replace("-", "_")


def solve_semantic_frame(inp: SemanticFrameInput) -> Dict[str, object]:
    """Análisis elástico lineal de primer orden del pórtico en el plano X-Z.

    Los máximos de momento, cortante y desplazamiento incluyen el interior de cada
    subelemento, así que no dependen de `divisions`. Lanza `ValueError` si la entrada
    no es representable o la estructura es un mecanismo.
    """
    _validate(inp)
    _check_stable(inp)
    mapping = build_frame_mesh(inp)
    K, F, elements = _assemble(inp, mapping)
    free = _free_dofs(inp, mapping, K, F)
    u = np.zeros(len(F))
    if free.size > 0:
        u[free] = np.linalg.solve(K[np.ix_(free, free)], F[free])
    reactions = (K @ u - F) / 1e3

    moment = {lid: 0.0 for lid in mapping.line_to_elements}
    shear = dict(moment)
    disp = 0.0
    for el in elements:
        m, v, d = el.internal_extremes(u)
        moment[el.line_id] = max(moment[el.line_id], m / 1e3)
        shear[el.line_id] = max(shear[el.line_id], v / 1e3)
        disp = max(disp, d)

    deformed_positions: List[float] = []
    for i, (nx, ny, nz) in enumerate(mapping.nodes):
        deformed_positions.extend([
            round(nx + float(u[3 * i]), 6),
            round(ny, 6),
            round(nz + float(u[3 * i + 1]), 6),
        ])

    return {
        "nodes": [list(c) for c in mapping.nodes],
        "elements": [list(e) for e in mapping.elements],
        "geometry_mapping": {
            "point_to_nodes": mapping.point_to_nodes,
            "line_to_elements": mapping.line_to_elements,
        },
        "deformed_positions": deformed_positions,
        "max_displacement_mm": round(disp * 1e3, 4),
        "line_max_moment_kNm": {k: round(float(v), 4) for k, v in moment.items()},
        "line_max_shear_kN": {k: round(float(v), 4) for k, v in shear.items()},
        "connection_classes": {lid: _classify_line(inp, lid) for lid in mapping.line_to_elements},
        "base_reactions_kN": {
            p: [round(float(r), 4) for r in reactions[3 * n:3 * n + 3]]
            for p, n in ((p, mapping.point_to_nodes[p]) for p in inp.supports)
        },
    }
