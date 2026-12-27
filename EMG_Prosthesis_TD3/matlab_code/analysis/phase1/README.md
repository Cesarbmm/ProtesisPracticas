# Fase 1 · Calidad de señal EMG y validez temporal

Requiere la ejecución cerrada de Fase 0 `run_20261122_000655`, incluidos sus índices privados de recursos. El runner une sus file_id y solo lee los MAT definitivos y prechecks ya seleccionados. Trabaja localmente en Windows con MATLAB R2023b y Python 3.11. El entorno de Fase 0 proporciona NumPy, Matplotlib y Pillow; las versiones están fijadas en el archivo de dependencias de esa fase. No necesita hardware ni servicios externos.

Desde la raíz del repositorio, en PowerShell:

~~~powershell
$py = Join-Path $env:LOCALAPPDATA 'MyoPhase0/venv/Scripts/python.exe'
$src = 'EMG_Prosthesis_TD3/matlab_code/analysis/phase1'
$dest = 'EMG_Prosthesis_TD3/matlab_code/results/phase1_signal_quality'
& $py -B (Join-Path $src 'run_phase1.py')
$runs = @(Get-ChildItem $dest -Directory -Filter 'run_*' | Sort-Object Name -Descending)
& $py -B (Join-Path $src 'verify_run.py') $runs[0].FullName
~~~

Para verificar reproducibilidad, ejecutar de nuevo el runner y comparar las dos salidas:

~~~powershell
& $py -B (Join-Path $src 'run_phase1.py')
$runs = @(Get-ChildItem $dest -Directory -Filter 'run_*' | Sort-Object Name -Descending)
& $py -B (Join-Path $src 'verify_run.py') $runs[0].FullName --compare $runs[1].FullName
~~~

Las pruebas sintéticas corren al inicio. También se pueden invocar por separado con `& $py -B -m unittest discover -s $src -p 'test_phase1.py' -v`. Cada corrida crea un directorio exclusivo con hora de Guayaquil. La lectura nativa de MATLAB produce un intercambio numérico temporal local que se retira al terminar. El runner conserva un resumen parcial si se interrumpe y verifica hashes de todas las fuentes leídas. Los resultados incluyen trazas humanas seudonimizadas y deben conservarse en el entorno autorizado del proyecto.

## Interpretación y trazabilidad

- `temporal_trials.csv` registra ancla, límites, llegadas, bordes de fuente, eventos y desfases por intento. `phase_coverage.csv` registra muestras etiquetadas, muestras nominales, duración del soporte, fracción y eventos por fase esperada. Los huecos y el desfase entre lotes pueden examinarse en `clock_trajectory.csv`, `precheck_clock.csv` y `clock_by_capture.csv`.
- `channel_metrics.csv` contiene métricas instrumentales por archivo/canal. `channel_windows.csv` conserva RMS y MAV, índices de muestra (1-based), bordes del reloj y marca de ventana completa. Una fila temporal de ocho canales cuenta como una muestra EMG. Los segundos equivalentes se obtienen dividiendo ese conteo por 200.
- `phase_channel_quality.csv` conserva métricas por fase y canal admitidos de C. `precheck.csv`, `precheck_capture_pairs.csv`, `phase_quality_by_capture.csv` y `welch_psd.csv` permiten reconstruir resúmenes sin exportar el resto del RAW.
- `eligibility.csv` registra A/B/C, causas de exclusión de C, canales e intervalos inclusivos de muestras por MAT. `subset_coverage.csv` desglosa cobertura por participante, captura y condición en las dos cohortes. `sensitivity.csv` evalúa la grilla completa definida en `policy.json`.
- `trace_examples.csv` conserva los ocho canales originales exclusivamente de los tres ejemplos de la figura 06. phase_code 1–6 corresponde a PREPARE, MOVE, HOLD, RELEASE, REST y OUTSIDE_STIMULUS_CLOCK. Los archivos por figura y sus huellas se encuentran en `figures/manifest.json`.
- `environment.json` documenta versiones, hashes del código de análisis, insumos de Fase 0 y comprobación de las skills locales. `summary.json` contiene los denominadores y la conciliación con Fase 0. Los detalles de método y de interpretación están en los cuatro informes Markdown.

Una celda numérica vacía indica que el estimador carecía de soporte. Cero en una fase esperada indica que se evaluó su cobertura. Las etiquetas y los timestamps originales se mantienen en todas las comparaciones.
