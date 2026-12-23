# Changelog

## 0.2.0

Correcciones que cambian resultados numéricos del solver de pórticos.

- `solve_semantic_frame`: las cargas repartidas se condensan con los resortes de extremo. Antes se aplicaban los momentos de empotramiento perfecto y una viga biarticulada tenía momento en apoyos.
- Los máximos de momento y desplazamiento incluyen el interior de cada subelemento; ya no dependen de `divisions`.
- `max_displacement_mm` es el módulo del desplazamiento, no |ux| + |uz|.
- Nuevo campo `braced` (por defecto `False`, k_b = 25). Antes se clasificaba siempre como arriostrado. Los pilares con resorte devuelven `not_classified`.
- `classify_connection_ec3` admite `Kb_over_Kc`: con menos de 0,1 una unión de pórtico no arriostrado no puede ser rígida. Nueva `classify_column_base_ec3` para bases de pilar.
- El solver se contrasta con OpenSees en dos pórticos (`tests/reference/`).
- Se lanza `ValueError` con mecanismos, puntos fuera del plano X-Z, barras de longitud nula, referencias inexistentes y resortes negativos. Los nudos con todas las barras articuladas ya se resuelven.
- Los modelos rechazan NaN e infinitos, Fu < Fy y propiedades eficaces mayores que las brutas.
- `InternalForces.combination`, opcional. Un consumidor con la versión 0.1 rechaza el JSON que lo incluya, porque los modelos prohíben campos desconocidos.

## 0.1.1 — 2026-11-01

Sin cambios de comportamiento en el paquete; revisión de documentación, ejemplos y tests.

- Tests de forma cerrada nuevos (`tests/test_fea_closed_form_golden.py`): flexibilidad del voladizo con EI(x) = EI₀·(1 + x/L) (D₀₀ = (4·ln 2 − 5/2)·L³/EI₀, D₀₁ = (2·ln 2 − 1)·L²/EI₀, D₁₁ = ln 2·L/EI₀), convergencia de orden 4 de Simpson y las fórmulas de Monforton y Wu (1963) para resortes iguales y distintos (γ = 1/(1 + 3EI/(R·L)), k_θiθi = (4EI/L)·3γ_i/(4 − γ_iγ_j)). Hasta ahora las ayudas FEA solo tenían los límites rígido/articulado y cotas.
- 20 casos de uso ejecutados en `examples/` (materiales, secciones, esfuerzos y contrato JSON, ayudas FEA) con su salida en `examples/output/`. Sustituyen a los dos ejemplos genéricos; el de nudos semirrígidos pasaba una rigidez adimensional (k·L/EI) donde el helper espera kN·m/rad y todo salía articulado.
- README reescrito; descripción y keywords del paquete.

## 0.1.0

Publicación inicial como repositorio independiente (origen: `loadpath-core` del monorepo Structural JM).
