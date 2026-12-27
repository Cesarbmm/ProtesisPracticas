# Procedencia de las cantidades de diseño del borrador

MANUSCRIPT_NUMBER_SOURCES.csv resuelve cada aparición de una estimación de resultados, su precisión impresa, sección y denominador. Las cifras que describen el diseño tienen las siguientes fuentes, distintas de los resultados.

| Parámetro escrito en el borrador | Fuente comprobable | Interpretación |
|---|---|---|
| 8 canales; 200 Hz; escala SDK | F0/02_sessions.csv, nominal_emg_hz; F0/07_data_dictionary.md; F1/PHASE1_REPORT.md | Frecuencia nominal. Una fila EMG es un instante reconstruido con ocho valores. |
| 48 movimientos; 49 REST; 3 descansos | F0/09_PHASE0_REPORT.md §2, F0/05_protocol_coverage.csv, protocolo oficial | Plan de cada captura completa, separado de intentos parciales. |
| 25, 50, 75, 100 % y 1–4 s | F3/trials.csv (level); F1/phase_coverage.csv (nominal_s o límites de fase); F3/LEAKAGE_AND_CONFOUNDERS.md | Niveles y duraciones nominales de MOVE. |
| C con 75 % de cada fase y ≥7 canales | F1/summary.json, policy.phase_coverage_min y usable_channels_min; F1/DATASET_QC_POLICY.md | F2 evalúa la fase por separado usando su propia máscara. |
| 500 ms, 100 muestras | F3/evaluation_plan.json, main_window; F3/features.csv, ventana move0 | Sólo el primer segmento nominal contiguo por trial en la comparación principal. |
| Canales 2–4 frente a 5–8 | F2/spatial_subject_contrasts.csv, channels_2_4_minus_5_8; F2/SIGNAL_CHARACTERIZATION.md | Contraste dentro de los mismos trials con identificación de sensor. |
| 95 %, 2000 y 5000 remuestras; 99 permutaciones | F3/evaluation_plan.json (bootstrap, permutations); F4/plan.json (bootstrap); RECONCILIATION_CHECKS.csv | Intervalo percentil de media por persona y nulo agrupado exploratorio. Un RIC descriptivo usa otro estimando. |
| 16 frente a 48 movimientos de entrenamiento; 1 o 2 por condición | F4/transfer_metrics.csv (n_train, n_cal), F4/partitions.json; F4/plan.json (calibration) | Dirección B = 48 anteriores, A = 16 posteriores. Totales C = 56 o 64. Prueba común = 32 posteriores/persona. |
| Ocho clases y cuatro niveles | F3/evaluation_plan.json y F3/confusion.csv (actual, predicted) | En la tarea combinada la etiqueta es dirección y nivel. |
| EMG-EPN-612 | Artículo original y ficha institucional en PUBLICATION_FEASIBILITY.md | Nombre de un recurso externo. Sus denominadores no se aplican a la campaña. |

El código local inspeccionado para escalado, particiones y remuestreo pertenece a analysis/phase3/modeling.py y analysis/phase4/transfer.py, cohort.py y summarize4.py. Sus huellas se conservan en el manifiesto de procedencia.
