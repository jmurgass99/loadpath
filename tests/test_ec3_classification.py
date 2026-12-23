"""Clasificación por rigidez de EN 1993-1-8 §5.2.2.5.

Los límites de bases de pilar son los que cita el documento SN045a de Access Steel.
"""
from __future__ import annotations

import pytest

from loadpath.fea import classify_column_base_ec3, classify_connection_ec3

EI, L = 20_000.0, 5.0
K = EI / L


class TestCondicionKbKc:
    """k_b = 25 solo vale si K_b/K_c >= 0,1 en todas las plantas."""

    def test_sin_la_condicion_no_es_rigida(self):
        r = classify_connection_ec3(30 * K, EI, L, braced=False, Kb_over_Kc=0.09)
        assert r["classification"] == "semi-rigid"

    def test_con_la_condicion_es_rigida(self):
        r = classify_connection_ec3(30 * K, EI, L, braced=False, Kb_over_Kc=0.1)
        assert r["classification"] == "rigid" and r["Kb_Kc_checked"]

    def test_si_no_se_da_queda_avisado(self):
        r = classify_connection_ec3(30 * K, EI, L, braced=False)
        assert r["classification"] == "rigid" and not r["Kb_Kc_checked"]

    def test_no_afecta_a_arriostrados(self):
        assert classify_connection_ec3(9 * K, EI, L, braced=True, Kb_over_Kc=0.01)["classification"] == "rigid"


class TestBaseDePilar:
    @pytest.mark.parametrize("k,expected", [(29.9, "not-rigid"), (30.0, "rigid")])
    def test_no_arriostrado(self, k, expected):
        assert classify_column_base_ec3(k * K, EI, L)["classification"] == expected

    @pytest.mark.parametrize("lam,limit", [(0.5, 0.0), (1.0, 7.0), (2.0, 21.0), (3.93, 48.0), (5.0, 48.0)])
    def test_arriostrado(self, lam, limit):
        r = classify_column_base_ec3(limit * K, EI, L, braced=True, lambda0=lam)
        assert r["classification"] == "rigid"
        assert r["rigid_lower_bound"] == pytest.approx(limit)
        if limit:
            r = classify_column_base_ec3(0.99 * limit * K, EI, L, braced=True, lambda0=lam)
            assert r["classification"] == "not-rigid"

    def test_arriostrado_exige_esbeltez(self):
        with pytest.raises(ValueError, match="lambda0"):
            classify_column_base_ec3(K, EI, L, braced=True)
