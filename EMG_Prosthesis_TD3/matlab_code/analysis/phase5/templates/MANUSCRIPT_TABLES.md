# Tablas principales para revisión del manuscrito

### Tabla 1. Disponibilidad en capturas técnicamente completas

| Ámbito | Personas | Capturas | Movimientos | REST | Muestras EMG en el ámbito |
|---|---:|---:|---:|---:|---:|
| A · caracterización instrumental | {{principal_A_participants|n}} | {{principal_A_sessions|n}} | {{principal_A_movement|n}} | {{principal_A_rest|n}} | {{principal_A_samples|n}} |
| B · alguna muestra interior | {{principal_B_participants|n}} | {{principal_B_sessions|n}} | {{principal_B_movement|n}} | {{principal_B_rest|n}} | {{principal_B_samples|n}} |
| C · cobertura de todas las fases y QC | {{principal_C_participants|n}} | {{principal_C_sessions|n}} | {{principal_C_movement|n}} | {{principal_C_rest|n}} | {{principal_C_samples|n}} |

Un registro en B sólo contribuye sus muestras interiores. Los subconjuntos se superponen. Los registros REST de C explican que la tabla conserve 23 capturas mientras sólo 18 aportan movimientos C. Fuentes: F1/subset_coverage.csv, F2/condition_coverage.csv y F3/cohort_comparison.csv.

### Tabla 2. Clasificación de la instrucción con una persona excluida por fold

| Tarea | Movimientos de prueba únicos | BA, media por persona [IC 95 %] | Macro-F1, media por persona [IC 95 %] | Permutaciones con BA ≥ observada / 99 |
|---|---:|---:|---:|---:|
| Dirección | 1.104 | {{direction.LOSO.reference.logistic.ba|ci}} | {{direction.LOSO.reference.logistic.macro_f1|ci}} | {{null_direction|n}} |
| Nivel dentro de OPEN | 552 | {{opening_level.LOSO.reference.logistic.ba|ci}} | {{opening_level.LOSO.reference.logistic.macro_f1|ci}} | {{null_opening_level|n}} |
| Nivel dentro de CLOSE | 552 | {{closing_level.LOSO.reference.logistic.ba|ci}} | {{closing_level.LOSO.reference.logistic.macro_f1|ci}} | {{null_closing_level|n}} |
| Ocho condiciones | 1.104 | {{eight.LOSO.reference.logistic.ba|ci}} | {{eight.LOSO.reference.logistic.macro_f1|ci}} | {{null_eight|n}} |

Logística regularizada, primeros 500 ms nominales de MOVE y ocho canales. Doce personas y 23 capturas; cada persona tiene el mismo peso. El nulo conserva el balance dentro de participante, captura y bloque. Los conteos nulos son descriptivos. Fuentes: F3/metrics.csv, F3/summary.json y F3/permutations.csv.

### Tabla 3. Transferencia de dirección y recalibración en los mismos bloques posteriores

| Escenario | Train anterior / posterior por persona | BA media [IC 95 %] | Cambio frente a B, puntos [IC 95 %] |
|---|---:|---:|---:|
| A · bloque inicial posterior | 0 / 16 | {{f4.direction.reference.A_within|ci}} | Véase contraste B−A en paired_effects.csv |
| Control de tamaño · bloque inicial anterior | 16 / 0 | {{f4.direction.reference.B_first_block|ci}} | — |
| B · captura anterior completa | 48 / 0 | {{f4.direction.reference.B_transfer|ci}} | Referencia |
| C · un trial posterior por condición | 48 / 8 | {{f4.direction.reference.C_1|ci}} | {{direction.C_1 − B_transfer|ppci}} |
| C · dos trials posteriores por condición | 48 / 16 | {{f4.direction.reference.C_2|ci}} | {{direction.C_2 − B_transfer|ppci}} |

Nueve pares, 32 movimientos de prueba por persona. Cada diferencia se calcula antes de resumir personas. El resultado de {{f4.direction.reference.baseline|pct}} usa toda la captura posterior y se informa por separado. Fuentes: F4/transfer_metrics.csv, F4/model_summary.csv y F4/paired_effects.csv. Los guiones son comparaciones que esta tabla no estima.
