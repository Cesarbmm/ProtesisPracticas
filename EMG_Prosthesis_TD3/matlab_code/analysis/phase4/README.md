# Fase 4 · Repetibilidad de la señal y transferencia entre capturas

El runner utiliza las máscaras de Fase 2 y las características, seudónimos y particiones persistidas por la ejecución de Fase 3 `run_20261122_161348`. La extracción de características ya está verificada. En esta fase se usan las tablas derivadas para el análisis y se abren los MAT de la cohorte de procedencia sólo para verificar SHA256. La correspondencia privada de Fase 0 permanece en disco.

## Ejecución local

Desde la raíz del repositorio en PowerShell, con Python 3.11, las dependencias fijadas por Fase 3 y Poppler (`pdfinfo`) para la comprobación de exportación. Se puede reutilizar el entorno local de Fase 3. Para prepararlo en otra instalación:

```powershell
$base = 'EMG_Prosthesis_TD3/matlab_code'
$code = "$base/analysis/phase4"
$results = "$base/results/phase4_longitudinal"
$venv = Join-Path $env:LOCALAPPDATA 'MyoPhase3/venv'
py -3.11 -m venv $venv
$python = Join-Path $venv 'Scripts/python.exe'
& $python -m pip install -r "$base/analysis/phase3/requirements.lock"
```

Con el entorno disponible, estas instrucciones ejecutan las pruebas y el análisis:

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
& $python -B -m unittest discover -s $code -p test_phase4.py -v
& $python -B "$code/run_phase4.py"
```

Cada corrida utiliza un directorio nuevo con la hora de Ecuador. El plan se guarda antes del análisis y los pares se escriben antes de ajustar la regresión. La opción `--tables-only` persiste la etapa numérica y `--finish <directorio_parcial>` termina informes, figuras, tests y la verificación de fuentes. Para comprobar un segundo recorrido independiente:

```powershell
& $python -B "$code/run_phase4.py"
$runs = @(Get-ChildItem $results -Directory | Where-Object { (Get-Content -Raw (Join-Path $_.FullName 'summary.json') | ConvertFrom-Json).status -eq 'PHASE4_COMPLETE' } | Sort-Object Name)
& $python -B "$code/verify_runs.py" $runs[-1].FullName $runs[-2].FullName
```

## Diseño y tablas

- `plan.json` fija los estimandos, controles, presupuesto y semilla. `cohort.py` enlaza las fechas UTC y los folds TRANSFER y TRIPLE; `longitudinal_pairs.csv` registra fecha anterior/posterior, estado, origen, condiciones, canales, duración útil y cobertura de cada lado. La fracción fuera de reloj se calcula sobre todos los samples EMG de la captura.
- `stability.py` compara únicamente la misma condición en la intersección de canales. `feature_stability.csv` contiene medianas y cambios por canal. `channel_similarity.csv` incluye forma y escala de los perfiles. `within_between_variability.csv` compara distancias entre repeticiones con la misma métrica y unidades. RMS, MAV y WL por paso se expresan en unidades del SDK.
- `transfer.py` reproduce primero la predicción histórica de cada trial para las cuatro tareas. Los bloques 2 y 3 de la captura posterior son la prueba común para A, B y C. `partitions.json` conserva listas de file_id de entrenamiento, calibración y evaluación. La calibración se incluye en la lista de entrenamiento. Las variantes con soporte insuficiente quedan en `anomalies.csv`. Los campos calculados con denominador indefinido se escriben vacíos.
- `prediction_by_trial.csv`, `transfer_metrics.csv` y `calibration_sensitivity.csv` conservan los resultados individuales. Un trial puede participar en varios escenarios explícitamente etiquetados. `condition_recall.csv` registra el acierto de dirección por condición instruida. `participant_results.csv`, `model_summary.csv`, `signal_summary.csv`, `paired_effects.csv` y `associations.csv` contienen los agregados y sus denominadores.
- `summarize4.py`, `publication.py` y `figures4.py` generan los resúmenes, informes y exportaciones desde las tablas. `figures/manifest.json` contiene la procedencia de cada figura. `source_integrity.json`, `provenance.json` y `reproducibility.json` documentan integridad, entorno y comparación entre ejecuciones.

Los intervalos percentiles y la sensibilidad de omisión usan a la persona como unidad. Los tres pares de la persona con tres capturas se conservan individualmente. La preparación científica para estudios posteriores se expone en NEXT_STAGE_READINESS.md.
