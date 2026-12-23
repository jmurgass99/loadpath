"""Elementos finitos de barra (Suite 5).

- non_prismatic: rigidez elástica de vigas de sección variable (Simpson).
- semi_rigid: conexiones semirrígidas con resortes rotacionales de extremo.
- geometry_mapping: mapeo semántico -> malla MEF (point_to_nodes, line_to_elements)
  y solver elástico lineal de pórticos planos X-Z.
"""
from loadpath.fea.geometry_mapping import (
    GeometryMapping,
    SemanticFrameInput,
    build_frame_mesh,
    solve_semantic_frame,
)
from loadpath.fea.non_prismatic import beam_stiffness_2d
from loadpath.fea.semi_rigid import (
    classify_column_base_ec3,
    classify_connection_ec3,
    fixity_factor_monforton_wu,
    semi_rigid_bending_stiffness,
    semi_rigid_equivalent_loads,
    semi_rigid_member_displacements,
)

__all__ = [
    "beam_stiffness_2d",
    "semi_rigid_bending_stiffness",
    "semi_rigid_equivalent_loads",
    "semi_rigid_member_displacements",
    "fixity_factor_monforton_wu",
    "classify_column_base_ec3",
    "classify_connection_ec3",
    "GeometryMapping",
    "SemanticFrameInput",
    "build_frame_mesh",
    "solve_semantic_frame",
]
