"""Solver de pórticos contra soluciones cerradas de resistencia de materiales.

Los valores de referencia se deducen a mano (sin usar loadpath) para que un error
del ensamblaje no pueda esconderse en la propia referencia.
"""
from __future__ import annotations

import math

import pytest

from loadpath.fea import SemanticFrameInput, solve_semantic_frame

L, W = 8.0, 24.0                       # m, kN/m
EI = 210_000.0 * 8.356e7 * 1e-9        # kN·m² (valores por defecto del modelo)
FIXED = (True, True, True)
PINNED = (True, True, False)
DIVISIONS = (1, 2, 5, 10)


def _beam(divisions, springs=None, supports=(FIXED, FIXED), end=(L, 0.0, 0.0), q=-W, **kw):
    return solve_semantic_frame(SemanticFrameInput(
        points={1: (0.0, 0.0, 0.0), 2: end}, lines={1: (1, 2)},
        supports={i: s for i, s in zip((1, 2), supports) if s},
        distributed_loads_kN_m={1: q} if q else {},
        end_springs_kNm_rad={1: springs} if springs else {}, divisions=divisions, **kw))


@pytest.mark.parametrize("n", DIVISIONS)
class TestVigaConCargaRepartida:
    def test_resortes_nulos_es_biarticulada(self, n):
        r = _beam(n, springs=(0.0, 0.0))
        assert r["base_reactions_kN"][1][2] == pytest.approx(0.0, abs=1e-3)
        assert r["base_reactions_kN"][2][2] == pytest.approx(0.0, abs=1e-3)
        assert r["line_max_moment_kNm"][1] == pytest.approx(W * L**2 / 8, abs=1e-3)
        assert r["max_displacement_mm"] == pytest.approx(5 * W * L**4 / (384 * EI) * 1e3, abs=1e-2)

    def test_resorte_nulo_y_empotramiento(self, n):
        r = _beam(n, springs=(0.0, math.inf))
        assert r["base_reactions_kN"][1] == pytest.approx([0.0, 3 * W * L / 8, 0.0], abs=1e-3)
        assert r["base_reactions_kN"][2] == pytest.approx([0.0, 5 * W * L / 8, -W * L**2 / 8], abs=1e-3)
        assert r["line_max_shear_kN"][1] == pytest.approx(5 * W * L / 8, abs=1e-3)

    @pytest.mark.parametrize("R", [2_000.0, 15_000.0, 200_000.0])
    def test_resortes_intermedios(self, n, R):
        # Compatibilidad en el extremo: M/R = giro = (wL³/24 − M·L/2)/EI
        m_end = (W * L**2 / 12) / (1 + 2 * EI / (R * L))
        r = _beam(n, springs=(R, R))
        assert r["base_reactions_kN"][1][2] == pytest.approx(m_end, abs=1e-3)
        assert r["line_max_moment_kNm"][1] == pytest.approx(max(m_end, W * L**2 / 8 - m_end), abs=1e-3)

    def test_biapoyada_maximo_en_vano(self, n):
        r = _beam(n, supports=(PINNED, PINNED))
        assert r["line_max_moment_kNm"][1] == pytest.approx(W * L**2 / 8, abs=1e-3)
        assert r["max_displacement_mm"] == pytest.approx(5 * W * L**4 / (384 * EI) * 1e3, abs=1e-2)

    def test_biempotrada(self, n):
        r = _beam(n)
        assert r["line_max_moment_kNm"][1] == pytest.approx(W * L**2 / 12, abs=1e-3)
        assert r["max_displacement_mm"] == pytest.approx(W * L**4 / (384 * EI) * 1e3, abs=1e-2)

    def test_barra_inclinada_carga_perpendicular(self, n):
        # 6-8-10: q es local (perpendicular a la barra); la resultante q·10 se reparte
        r = _beam(n, supports=(PINNED, PINNED), end=(6.0, 0.0, 8.0))
        assert r["line_max_moment_kNm"][1] == pytest.approx(W * 10.0**2 / 8, abs=1e-3)
        rx = sum(r["base_reactions_kN"][i][0] for i in (1, 2))
        rz = sum(r["base_reactions_kN"][i][1] for i in (1, 2))
        assert (rx, rz) == pytest.approx((-W * 8.0, W * 6.0), abs=1e-3)


@pytest.mark.parametrize("n", DIVISIONS)
class TestPorticoBiempotrado:
    """Pórtico L×h de EI constante y barras inextensibles (A muy grande)."""
    H = 4.5

    def _portal(self, n, springs=None, w=0.0, p=0.0):
        return solve_semantic_frame(SemanticFrameInput(
            points={1: (0, 0, 0), 2: (L, 0, 0), 3: (0, 0, self.H), 4: (L, 0, self.H)},
            lines={1: (1, 3), 2: (2, 4), 3: (3, 4)}, supports={1: FIXED, 2: FIXED},
            point_loads_kN={3: (p, 0.0, 0.0)}, distributed_loads_kN_m={3: -w},
            end_springs_kNm_rad={3: springs} if springs else {}, A_mm2=5e9, divisions=n))

    def test_carga_vertical(self, n):
        # k = h/L; momento en cabeza wL²/(6(k+2)), en base la mitad
        k = self.H / L
        r = self._portal(n, w=W)
        assert r["line_max_moment_kNm"][1] == pytest.approx(W * L**2 / (6 * (k + 2)), rel=1e-4)
        assert abs(r["base_reactions_kN"][1][2]) == pytest.approx(W * L**2 / (12 * (k + 2)), rel=1e-4)

    def test_carga_horizontal(self, n):
        k, p = self.H / L, 35.0
        r = self._portal(n, p=p)
        assert abs(r["base_reactions_kN"][1][2]) == pytest.approx(p * self.H / 2 * (3 * k + 1) / (6 * k + 1), rel=1e-4)
        assert r["line_max_moment_kNm"][3] == pytest.approx(p * self.H / 2 * 3 * k / (6 * k + 1), rel=1e-4)

    def test_dintel_semirrigido_carga_vertical(self, n):
        # Pilar: M = 4EI·θ/h. Unión: M = R(φ−θ). Dintel: M = wL²/12 − 2EI·φ/L.
        R = 15_000.0
        m = (W * L**2 / 12) / (1 + 2 * EI / L * (1 / R + self.H / (4 * EI)))
        r = self._portal(n, springs=(R, R), w=W)
        assert r["line_max_moment_kNm"][1] == pytest.approx(m, rel=1e-4)
        assert abs(r["base_reactions_kN"][1][2]) == pytest.approx(m / 2, rel=1e-4)
        assert r["line_max_moment_kNm"][3] == pytest.approx(max(m, W * L**2 / 8 - m), rel=1e-4)


class TestClasificacionEC3:
    """EN 1993-1-8 §5.2.2.5: k_b = 8 arriostrado, 25 no arriostrado."""

    def test_no_arriostrado_por_defecto(self):
        s = 10.0 * EI / L
        assert _beam(2, springs=(s, s))["connection_classes"][1] == "semi_rigid"
        assert _beam(2, springs=(s, s), braced=True)["connection_classes"][1] == "rigid"

    def test_pilar_no_se_clasifica_con_criterio_de_viga(self):
        r = _beam(2, springs=(1e4, 1e4), end=(0.0, 0.0, 4.0))
        assert r["connection_classes"][1] == "not_classified"


class TestEntradasInvalidas:
    def test_mecanismo(self):
        with pytest.raises(ValueError, match="mecanismo"):
            _beam(2, supports=(PINNED, None))

    def test_mecanismo_traslacional(self):
        with pytest.raises(ValueError, match="mecanismo"):
            _beam(5, supports=((False, True, False), (False, True, False)))

    def test_fuera_del_plano(self):
        with pytest.raises(ValueError, match="plano"):
            _beam(1, end=(6.0, 8.0, 0.0))

    def test_plano_con_y_constante_es_valido(self):
        r = solve_semantic_frame(SemanticFrameInput(
            points={1: (0, 3, 0), 2: (L, 3, 0)}, lines={1: (1, 2)},
            supports={1: FIXED, 2: FIXED}, distributed_loads_kN_m={1: -W}))
        assert r["line_max_moment_kNm"][1] == pytest.approx(W * L**2 / 12, abs=1e-3)

    def test_longitud_nula(self):
        with pytest.raises(ValueError, match="longitud"):
            _beam(1, end=(0.0, 0.0, 0.0))

    @pytest.mark.parametrize("kw", [
        {"supports": {1: FIXED, 9: FIXED}}, {"point_loads_kN": {9: (1.0, 0.0, 0.0)}},
        {"distributed_loads_kN_m": {9: -1.0}}, {"end_springs_kNm_rad": {9: (1.0, 1.0)}},
        {"lines": {1: (1, 9)}},
    ])
    def test_referencia_inexistente(self, kw):
        base = dict(points={1: (0, 0, 0), 2: (L, 0, 0)}, lines={1: (1, 2)}, supports={1: FIXED, 2: FIXED})
        with pytest.raises(ValueError, match="inexistente"):
            solve_semantic_frame(SemanticFrameInput(**{**base, **kw}))

    def test_resorte_negativo_o_carga_nan(self):
        with pytest.raises(ValueError):
            _beam(1, springs=(-1.0, 0.0))
        with pytest.raises(ValueError):
            _beam(1, q=float("nan"))


def test_desplazamiento_maximo_es_el_modulo():
    # Voladizo: ux = PL/EA, uz = QL³/3EI
    r = _beam(1, supports=(FIXED, None), q=0.0, point_loads_kN={2: (1000.0, -10.0, 0.0)})
    ux, uz = 1000.0 * L / (210_000.0 * 5_380.0 * 1e-3), 10.0 * L**3 / (3 * EI)
    assert r["max_displacement_mm"] == pytest.approx(math.hypot(ux, uz) * 1e3, abs=1e-3)


def test_celosia_con_nudo_articulado():
    # Triángulo 3-4-5 simétrico, P vertical en cúspide: N = P/(2·sen α), δ = P·L/(2EA·sen²α)
    p, a = 100.0, 4.0 / 5.0
    r = solve_semantic_frame(SemanticFrameInput(
        points={1: (0, 0, 0), 2: (6, 0, 0), 3: (3, 0, 4)}, lines={1: (1, 3), 2: (2, 3)},
        supports={1: PINNED, 2: PINNED}, point_loads_kN={3: (0.0, -p, 0.0)},
        end_springs_kNm_rad={1: (0.0, 0.0), 2: (0.0, 0.0)}, divisions=1))
    ea = 210_000.0 * 5_380.0 * 1e-3
    assert r["max_displacement_mm"] == pytest.approx(p * 5.0 / (2 * ea * a**2) * 1e3, abs=1e-3)
    assert r["base_reactions_kN"][1] == pytest.approx([p * 3 / 8, p / 2, 0.0], abs=1e-3)
