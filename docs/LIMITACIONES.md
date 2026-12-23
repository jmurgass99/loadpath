# Limitaciones conocidas de loadpath

Lo que el paquete no hace o hace de forma simplificada.

- No hay catálogo de perfiles ni de materiales: el paquete valida lo que recibe, no lo rellena.
- `FrameSection` no almacena geometría (alas, almas). Admite propiedades eficaces de clase 4, pero no las calcula: solo comprueba que no superen a las brutas. Tampoco exige que existan cuando `section_class` es 4.
- `InternalForces` es una estación de barra; no modela esfuerzos de placa ni apoyos. `combination` es solo una etiqueta: no se genera ni se valida ninguna combinación.
- `beam_stiffness_2d` es flexión plana con hipótesis de Euler-Bernoulli (sin deformación por cortante) y EI(x) dado por el usuario; con EI a trozos, pasa los quiebros en `breakpoints_x` (Simpson por tramos) o usa un n suficiente para que caigan cerca de un nodo de Simpson.
- `semi_rigid_bending_stiffness` recibe R en las unidades de K_b (kN·m/rad si K_b está en kN y m); pasar una rigidez relativa k·L/EI hace que todo salga articulado.
- `solve_semantic_frame` es elástico lineal de primer orden en el plano X-Z, con la misma E, A e I en todas las barras. Sin deformación por cortante, sin efectos P-Δ y sin peso propio automático.
- La clasificación de uniones usa los límites de EN 1993-1-8 §5.2.2.5 para vigas (0,5 y 8 o 25). `solve_semantic_frame` no comprueba la condición K_b/K_c ≥ 0,1 de los pórticos no arriostrados ni clasifica bases de pilar (devuelve `not_classified`); para eso están `classify_connection_ec3(Kb_over_Kc=...)` y `classify_column_base_ec3`. Los límites se cotejaron con SN045a (Access Steel) y la documentación de IDEA StatiCa, no con el texto original de la norma ni con los anexos nacionales. La luz es la distancia entre los puntos de la barra: si una viga se parte en varias barras, la clase no es válida.
- Los convenios de ejes (x fuerte, M_z fuerte) son los del ecosistema Loadpath y de SAP2000; otros programas usan otros y el mapeo es tarea del importador.
