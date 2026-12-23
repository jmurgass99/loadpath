"""Los modelos rechazan datos no finitos o físicamente incompatibles entre sí."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from loadpath import FrameSection, InternalForces, StructuralMaterial

MAT = dict(name="S355", material_type="steel", E_MPa=210_000, poisson=0.3, density_kg_m3=7850)
SEC = dict(name="C200", A_mm2=1200.0, Ix_mm4=6.5e6, Iy_mm4=1.1e6, J_mm4=1600.0,
           Sx_mm3=65_000.0, Sy_mm3=20_000.0)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
class TestNoFinitos:
    @pytest.mark.parametrize("campo", ["station_m", "N_kN", "Vy_kN", "Vz_kN", "T_kNm", "My_kNm", "Mz_kNm"])
    def test_esfuerzos(self, bad, campo):
        with pytest.raises(ValidationError):
            InternalForces(**{"member_id": "V1", "station_m": 0.0, campo: bad})

    def test_material_y_seccion(self, bad):
        with pytest.raises(ValidationError):
            StructuralMaterial(**{**MAT, "E_MPa": bad})
        with pytest.raises(ValidationError):
            FrameSection(**{**SEC, "A_mm2": bad})


class TestCoherencia:
    def test_fu_menor_que_fy(self):
        with pytest.raises(ValidationError, match="Fu_MPa"):
            StructuralMaterial(**MAT, Fy_MPa=500, Fu_MPa=100)

    def test_s355_de_en_10025_es_valido(self):
        assert StructuralMaterial(**MAT, Fy_MPa=355, Fu_MPa=470).Fu_MPa == 470

    @pytest.mark.parametrize("eff,gross", [
        ("A_eff_mm2", "A_mm2"), ("Ix_eff_mm4", "Ix_mm4"), ("Iy_eff_mm4", "Iy_mm4"),
        ("Sx_eff_mm3", "Sx_mm3"), ("Sy_eff_mm3", "Sy_mm3"),
    ])
    def test_eficaz_no_supera_bruta(self, eff, gross):
        with pytest.raises(ValidationError, match=eff):
            FrameSection(**SEC, **{eff: 1.01 * SEC[gross]})
        assert getattr(FrameSection(**SEC, **{eff: SEC[gross]}), eff) == SEC[gross]


class TestCombinacion:
    def test_campo_propio_y_opcional(self):
        f = InternalForces(member_id="V1", station_m=0.0, combination="ELU-1")
        assert (f.member_id, f.combination) == ("V1", "ELU-1")
        assert InternalForces(member_id="V1", station_m=0.0).combination is None
        assert "combination" not in InternalForces.model_json_schema()["required"]
