# Fase 2 · Caracterización exploratoria de EMG Myo

Desde la raíz del repositorio, en PowerShell:

~~~powershell
$py = Join-Path $env:LOCALAPPDATA 'MyoPhase0/venv/Scripts/python.exe'
$src = 'EMG_Prosthesis_TD3/matlab_code/analysis/phase2'
$env:PYTHONDONTWRITEBYTECODE = '1'
& $py -B (Join-Path $src 'run_phase2.py')
~~~

Entorno utilizado: Windows, Python 3.11, MATLAB R2023b en PATH. Reutiliza el archivo de dependencias fijadas `analysis/phase0/requirements.lock` con NumPy y Matplotlib, y el lector MATLAB de Fase 1. Los insumos son la ejecución de Fase 1 `run_20261122_012435` y el mapa privado de archivos de Fase 0 `run_20261122_000655`. No se necesita conexión a internet ni hardware. La ejecución verifica los tests sintéticos, los SHA256 de los MAT, las máscaras observadas, los resultados C previos y la integridad de las dos corridas históricas. El intercambio numérico de MATLAB se guarda en un directorio temporal local. Las salidas usan IDs seudónimos.

Cada corrida crea un nuevo directorio con hora de Guayaquil en `matlab_code/results/phase2_exploratory/`. Una corrida interrumpida mantiene su estado parcial. Para pruebas sintéticas solas:

~~~powershell
& $py -B -m unittest discover -s $src -p 'test_phase2.py' -v
~~~

Para validación independiente, indicar la ruta de ejecución y, opcionalmente, otra corrida completa con la misma configuración:

~~~powershell
$dest = 'EMG_Prosthesis_TD3/matlab_code/results/phase2_exploratory'
$runs = @(Get-ChildItem $dest -Directory -Filter 'run_*' | Sort-Object Name -Descending)
& $py -B (Join-Path $src 'verify.py') $runs[0].FullName
~~~

Añadir `--compare <ruta_de_otra_ejecución_completa>` para verificar igualdad de CSV, informes, resumen y exportaciones.

## Lectura de las tablas

- `phase_eligibility.csv` contiene una fila por fase esperada y trial. Los intervalos de muestras (1-based, inclusivos), la duración nominal, el soporte observado, las ventanas completas y los indicadores strict y selected permiten reconstruir la selección. Las listas de canales son locales a cada política. C conserva exactamente la selección de Fase 1.
- `trial_phase_channels.csv` conserva métricas incluso para tramos que no cumplen la política principal. Para interpretarlos usar selected o strict; good expresa exclusivamente QC local de canal. `phase_windows.csv` contiene ventanas no solapadas de 250 ms de las dos políticas, con una sola fila por trial, fase, canal y bin. Las ventanas incompletas no contribuyen a la variabilidad de ventana; sus muestras válidas sí pueden contribuir al resumen de fase.
- `condition_coverage.csv` cuenta observaciones una vez por unidad de análisis. Los valores de posición 1–4 representan intentos 1–25, 26–50, 51–75 y posteriores. El orden cronológico de captura dentro de persona procede de la fecha registrada. No asigna visitas.
- `phase_descriptives.csv` y `condition_descriptives.csv` distinguen canal individual y ALL (mediana multicanal dentro del trial). La mediana principal primero resume trials dentro de captura y capturas dentro de persona. trial_weighted y capture_weighted permiten ver cuánto varía la estimación al cambiar el peso de esas unidades.
- `paired_prepare_move.csv`, `paired_summary.csv` y `paired_composition.csv` contienen los contrastes PREPARE menos MOVE sobre el mismo trial y canal. El contraste de 500 ms exige 100 muestras contiguas en el primer medio segundo de ambas fases. `matched_condition_contrasts.csv` usa condiciones comunes dentro de captura para separar dirección, nivel y duración observada.
- `subject_session_variability.csv` resume repeticiones dentro de condición, canal, fase y captura. `capture_profile_pairs.csv` conserva todos los pares comparables de cada persona. Las métricas de dispersión ausentes quedan vacías.
- `sensitivity_analysis.csv` documenta la grilla temporal y de canales, tanto global como por posición. `anomalies.csv` conserva los motivos de ineligibilidad y las muestras fuera del intervalo registrado. Los registros completamente fuera del reloj sólo son interpretables instrumentalmente.
- `spectral_depressions.csv` y `spectral_control_trials.csv` permiten examinar los centros de 50 y 60 Hz. `precheck_comparison.csv` es una comparación RAW entre tareas, separada de los contrastes de fase.
- Los informes Markdown y `summary.json` contienen el dictamen. Las fuentes relativas y hashes de cada figura están en `figures/manifest.json`. `provenance.json` documenta las versiones y dependencias históricas. Ninguna tabla contiene RAW identificable, rutas nominales o una correspondencia con identidades.
