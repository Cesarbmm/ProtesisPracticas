# Fase 3 · separabilidad de etiquetas instruidas

El análisis principal estima la balanced accuracy de una regresión logística al distinguir OPEN de CLOSE en una persona excluida por completo del entrenamiento. Cada trial aporta los primeros 100 valores consecutivos de la máscara MOVE en la ventana nominal de 0 a 500 ms. El plan fijo en `evaluation_plan.json` define controles, escenarios, modelos, presupuesto y semillas.

## Entorno y ejecución

Desde la raíz del repositorio en PowerShell, con Python 3.11, MATLAB R2023b accesible como `matlab` y acceso local de lectura a las fuentes y resultados de Fases 0–2, incluidos los índices privados de Fase 0. Poppler (`pdfinfo`) se utiliza para la verificación independiente de los PDF. La instalación de dependencias no necesita acceso a datos. Las operaciones analíticas se ejecutan localmente.

```powershell
$phase = 'EMG_Prosthesis_TD3/matlab_code/analysis/phase3'
$results = 'EMG_Prosthesis_TD3/matlab_code/results/phase3_separability'
$venv = Join-Path $env:LOCALAPPDATA 'MyoPhase3/venv'
py -3.11 -m venv $venv
$python = Join-Path $venv 'Scripts/python.exe'
& $python -m pip install -r "$phase/requirements.lock"
$env:PYTHONDONTWRITEBYTECODE = '1'
& $python -B -m unittest discover -s $phase -p test_phase3.py -v
& $python -B "$phase/run_phase3.py"
```

Con un entorno ya preparado se puede comenzar en la línea que define `$python`. El runner crea un directorio exclusivo por ejecución, guarda el plan antes del entrenamiento, enlaza los file_id aprobados y lee los MAT con el lector MATLAB local de Fase 1. La extracción comprueba RMS y MAV contra Fase 2. El bin secundario usa 0,5 a 1 s en el reloj nominal. `first` y `last` son filas originales MATLAB, numeradas desde uno. Las columnas `allowed` y `strict_channels` son máscaras. Para el análisis primario se requieren ocho canales autorizados.

Para separar extracción y ajuste, ejecutar `run_phase3.py --extract-only` y después `run_phase3.py --evaluate <directorio_creado>`. Si los ajustes ya escribieron todas las tablas pero se interrumpió la publicación, `--finalize <directorio_parcial>` vuelve a comprobar las predicciones y completa los informes. El runner exige verificación de hashes de los MAT usados y de los resultados históricos antes de emitir el dictamen.

## Verificación de la reproducibilidad

```powershell
& $python -B "$phase/run_phase3.py"
$runs = @(Get-ChildItem $results -Directory | Sort-Object Name)
& $python -B "$phase/reproduce3.py" $runs[-1].FullName $runs[-2].FullName
```

El último comando compara los archivos cuantitativos y la asignación exacta de los folds entre dos corridas terminadas. Regenera en un directorio temporal los cinco informes, las nueve figuras en ambos formatos y su manifiesto a partir de los CSV, comprueba los PDF y guarda `reproducibility.json` en la ejecución indicada como primer argumento.

## Lectura de las salidas

| Archivo | Unidad y uso |
|---|---|
| trials.csv, features.csv | Identidad seudónima y condición por trial; características por trial, canal y ventana nominal. |
| fold_membership.json, designs.csv | Miembros de entrenamiento y prueba por partición; enlace al modelo, tarea y lista de variables. |
| predictions.csv | Un resultado por trial evaluado dentro de un modelo, variante, esquema y fold. La misma observación se evalúa en diseños distintos. |
| fold_capture_metrics.csv, subject_metrics.csv | Rendimiento por fold, captura de prueba y persona. |
| metrics.csv, sensitivity_controls.csv | Resumen con peso igual de personas; intervalos percentiles agrupados. |
| confusion.csv, class_metrics.csv | Matrices en conteos, soporte, precisión y recall agrupando predicciones. Una celda vacía señala un denominador indefinido. |
| permutations.csv | Distribución nula de la métrica primaria de cada tarea con 99 permutaciones estratificadas. |
| direction_by_level.csv, cohort_comparison.csv | Recall por nivel y dirección; participantes, capturas, posiciones y condiciones en MOVE y C. |
| summary.json, validation.json, inputs.json, provenance.json | Dictamen, verificaciones y huellas para relacionar fuente, código y resultados. |
| figures/manifest.json | Exportaciones PDF/PNG con hashes, dimensiones, denominadores y tablas de origen. |

`features3.py` aplica las máscaras originales y mantiene un pipeline predictor con variables EMG explícitas. `modeling.py` define particiones, escalado exclusivo de entrenamiento, modelos, métricas y permutaciones. `verify3.py` vuelve a calcular métricas a partir de predicciones y verifica asignaciones. `outputs.py` y `figures3.py` usan las tablas persistidas. La carpeta privada queda reservada al control local de inmutabilidad.

Los informes distinguen separabilidad de la instrucción, repetibilidad entre capturas, sincronía física y transferibilidad a un usuario nuevo. El control de duración incluye WL acumulada (suma de incrementos absolutos) y WL por paso (suma dividida por N−1). La coincidencia entre postura inicial instruida y dirección limita la interpretación causal de cualquier acierto.
