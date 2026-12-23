"""Suite 5.2 — Conexiones semirrígidas (resortes rotacionales de extremo).

Cada extremo de la viga lleva un resorte rotacional (rigidez R_i, R_j) entre
el giro del nudo (externo) y el giro real del extremo de la barra (interno):

        M = R · (θ_nudo − θ_barra)

Se ensambla el sistema viga + resortes con los giros internos como GDL
adicionales y se condensan estáticamente. El método es general: vale para
cualquier matriz de flexión base `Kb` (prismática o no prismática de la
Suite 5.1).

Límites verificables:
  * R → ∞  : extremo rígido (recupera `Kb`).
  * R → 0  : rótula (momento de extremo nulo; rigidez en el otro extremo
             cae de 4EI/L a 3EI/L para viga prismática).
"""
from __future__ import annotations

import math

import numpy as np


def fixity_factor_monforton_wu(R: float, EI: float, L: float) -> float:
    """Factor de fijación de Monforton-Wu γ = 1 / (1 + 3·EI / (L·R)).

    Para R = 0 devuelve 0.0 (rótula); para R = ∞ devuelve 1.0 (empotramiento).
    """
    if R < 0.0:
        raise ValueError("R debe ser >= 0")
    if EI <= 0.0 or L <= 0.0:
        raise ValueError("EI y L deben ser > 0")
    if R == 0.0:
        return 0.0
    if math.isinf(R):
        return 1.0
    return 1.0 / (1.0 + 3.0 * EI / (L * R))


def classify_connection_ec3(
    Sj_ini: float,
    EI: float,
    L: float,
    *,
    braced: bool = True,
    Kb_over_Kc: float | None = None,
) -> dict:
    """Clasificación por rigidez rotacional según EN 1993-1-8 §5.2.2.5.

    Parámetro adimensional k_b = S_{j,ini} · L / (E · I_b):
      - Nominalmente articulada (pinned): k_b <= 0.5
      - Rígida (rigid): k_b >= 8.0 (pórtico arriostrado) o k_b >= 25.0 (no arriostrado)
      - Semirrígida (semi-rigid): entre ambos límites.

    El límite 25 exige además K_b/K_c >= 0.1 en todas las plantas, con K_b = I_b/L_b
    y K_c = I_c/L_c. Pasa en `Kb_over_Kc` el valor más bajo; si no se cumple, la unión
    no puede ser rígida. Sin ese dato, `Kb_Kc_checked` sale `False`.
    """
    if Sj_ini < 0.0:
        raise ValueError("Sj_ini debe ser >= 0")
    if EI <= 0.0 or L <= 0.0:
        raise ValueError("EI y L deben ser > 0")
    if Kb_over_Kc is not None and not Kb_over_Kc >= 0.0:
        raise ValueError("Kb_over_Kc debe ser >= 0")
    upper_bound = 8.0 if braced else 25.0
    lower_bound = 0.5
    if math.isinf(Sj_ini):
        kb = math.inf
        classification = "rigid"
    else:
        kb = (Sj_ini * L) / EI
        if kb <= lower_bound:
            classification = "pinned"
        elif kb >= upper_bound:
            classification = "rigid"
        else:
            classification = "semi-rigid"
    if classification == "rigid" and not braced and Kb_over_Kc is not None and Kb_over_Kc < 0.1:
        classification = "semi-rigid"
    return {
        "classification": classification,
        "kb_dimensionless": kb,
        "pinned_upper_bound": lower_bound,
        "rigid_lower_bound": upper_bound,
        "braced": braced,
        "Kb_Kc_checked": braced or Kb_over_Kc is not None,
        "fixity_factor_gamma": fixity_factor_monforton_wu(Sj_ini, EI, L),
    }


def classify_column_base_ec3(
    Sj_ini: float,
    EIc: float,
    Lc: float,
    *,
    braced: bool = False,
    lambda0: float | None = None,
) -> dict:
    """Base de pilar rígida o no, según EN 1993-1-8 §5.2.2.5(2).

    `Lc` es la altura de planta. `braced` significa que el arriostramiento reduce el
    desplazamiento horizontal al menos un 80 %; entonces hace falta `lambda0`, la
    esbeltez relativa del pilar supuesto biarticulado:
      - lambda0 <= 0.5: rígida con cualquier rigidez
      - 0.5 < lambda0 < 3.93: S_{j,ini} >= 7·(2·lambda0 − 1)·E·I_c/L_c
      - lambda0 >= 3.93: S_{j,ini} >= 48·E·I_c/L_c
    En el resto de pórticos, S_{j,ini} >= 30·E·I_c/L_c.

    Devuelve `rigid` o `not-rigid`: la norma no da un límite inferior de base articulada.
    """
    if not Sj_ini >= 0.0:
        raise ValueError("Sj_ini debe ser >= 0")
    if not (EIc > 0.0 and Lc > 0.0):
        raise ValueError("EIc y Lc deben ser > 0")
    if not braced:
        bound = 30.0
    elif lambda0 is None or not lambda0 >= 0.0:
        raise ValueError("con braced=True hace falta lambda0 >= 0")
    elif lambda0 <= 0.5:
        bound = 0.0
    elif lambda0 < 3.93:
        bound = 7.0 * (2.0 * lambda0 - 1.0)
    else:
        bound = 48.0
    k = Sj_ini * Lc / EIc
    return {
        "classification": "rigid" if k >= bound * (1.0 - 1e-12) else "not-rigid",
        "k_dimensionless": k,
        "rigid_lower_bound": bound,
        "braced": braced,
    }


def _beam_with_springs(Kb, Ri: float, Rj: float) -> tuple[np.ndarray, list[int]]:
    """Sistema viga + resortes sin condensar y GDL de la barra en ese sistema.

    GDL 0-3: externos [vi, θi, vj, θj]; a partir del 4, giros internos de los
    extremos con resorte. La lista devuelta dice en qué GDL queda cada uno de los
    cuatro grados de libertad de la barra.
    """
    Kb = np.asarray(Kb, dtype=float)
    beam_map = [0, 1, 2, 3]
    springs: list[tuple[int, int, float]] = []
    for ext, R in ((1, Ri), (3, Rj)):
        if not R >= 0.0:  # también descarta NaN
            raise ValueError("Ri y Rj deben ser >= 0")
        if not math.isinf(R):
            beam_map[ext] = 4 + len(springs)
            springs.append((ext, beam_map[ext], R))

    N = 4 + len(springs)
    K = np.zeros((N, N))
    K[np.ix_(beam_map, beam_map)] += Kb
    for e, i, R in springs:
        K[e, e] += R
        K[i, i] += R
        K[e, i] -= R
        K[i, e] -= R
    return K, beam_map


def semi_rigid_bending_stiffness(Kb, Ri: float, Rj: float) -> np.ndarray:
    """Matriz de flexión 4×4 con resortes de extremo. GDL [vi, θi, vj, θj]."""
    K, _ = _beam_with_springs(Kb, Ri, Rj)
    Kred = K[:4, :4]
    if len(K) > 4:
        Kred = Kred - K[:4, 4:] @ np.linalg.solve(K[4:, 4:], K[4:, :4])
    return 0.5 * (Kred + Kred.T)


def semi_rigid_equivalent_loads(Kb, f, Ri: float, Rj: float) -> np.ndarray:
    """Cargas nodales equivalentes condensadas con los resortes de extremo.

    `f` son las cargas equivalentes de la barra biempotrada [vi, θi, vj, θj]. Los
    momentos de `f` actúan en la barra, dentro del resorte, y no en el nudo: hay que
    condensarlos igual que la rigidez, o el nudo recibe un momento que la unión no
    puede transmitir (con R = 0 el resultado debe ser momento nulo).
    """
    K, beam_map = _beam_with_springs(Kb, Ri, Rj)
    F = np.zeros(len(K))
    F[beam_map] = np.asarray(f, dtype=float)
    if len(K) == 4:
        return F
    return F[:4] - K[:4, 4:] @ np.linalg.solve(K[4:, 4:], F[4:])


def semi_rigid_member_displacements(Kb, f, u, Ri: float, Rj: float) -> np.ndarray:
    """Desplazamientos de la propia barra [vi, θi, vj, θj] a partir de los del nudo `u`.

    Los giros de extremo de la barra difieren de los del nudo en el giro del resorte.
    """
    K, beam_map = _beam_with_springs(Kb, Ri, Rj)
    F = np.zeros(len(K))
    F[beam_map] = np.asarray(f, dtype=float)
    full = np.concatenate([np.asarray(u, dtype=float), np.zeros(len(K) - 4)])
    if len(K) > 4:
        full[4:] = np.linalg.solve(K[4:, 4:], F[4:] - K[4:, :4] @ full[:4])
    return full[beam_map]
