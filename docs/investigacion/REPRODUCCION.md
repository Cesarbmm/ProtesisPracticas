# Reproducción y custodia de Myo V1

[Índice](README.md) · [Resultados e interpretación](MYO_V1.md) · [Prerregistro conservado](../../EMG_Prosthesis_TD3/matlab_code/analysis/retrospective_segmentation/PREREGISTRO_R2_ABCD.md)

El corte histórico es `run_20261226_201937`, revisión v000053. Hay 27 decisiones vigentes, cero cierres explícitos y cero adjudicaciones. El estado sigue en `HUMAN_REVIEW_PARTIAL`. R2 recuperó actividad instrumental sin etiqueta verificable. Los 18 tramos corresponden a 15 archivos y sus 12.054 filas únicas quedan separadas de los 1.104 ensayos de A–D. Registrar cualquier revisión posterior como otra entrada. La repetibilidad humana sigue pendiente.

## Comprobar las cifras sin ejecutar modelos

La [tabla de BA](v53/ba_agregada.csv) y los [contrastes](v53/contrastes.csv) son públicos. Para verificar los agregados se necesita autorización de acceso a tres CSV privados del corte histórico, `segments_manifest.csv`, `participants.csv` y `effects.csv`. No se incluyen datos individuales en Git. Ejecutar desde la raíz de esta rama en PowerShell.

```powershell
$code = Resolve-Path 'EMG_Prosthesis_TD3/matlab_code'
$run = Join-Path $code 'results/myo_v1_recovery/run_20261226_201937'
py -3.11 -I -B docs/investigacion/v53/verificar_v53.py $run
```

**Resultado del respaldo.** Se comprobaron 18 tramos, 12.054 filas, 156 exactitudes balanceadas (BA) agregadas, 550 diferencias y las familias de 9 y 30 contrastes con ajuste de Holm. Se cotejaron las huellas de las 380 entradas, los 80 MAT y las 31 salidas de `provenance.json` con la copia privada verificada. El [verificador](v53/verificar_v53.py) no reconstruye los intervalos bootstrap ni requiere abrir el visor.

**Evidencia histórica.** El archivo privado `validation.json` informa PASS, 53 versiones, 774 comprobaciones de particiones, 9 BA históricas de referencia y 1.392 métricas por participante. Son resultados de la ejecución conservada. No se repitieron ensayos, ajustes, revisión humana ni prueba reservada al respaldar.

## Entorno y comprobaciones sintéticas

Windows, Python 3.11.0, NumPy 2.4.6, SciPy 1.16.3, scikit-learn 1.7.2 y Matplotlib 3.10.1. Consultar las [versiones fijadas](../../EMG_Prosthesis_TD3/matlab_code/analysis/phase3/requirements.lock). Los lectores históricos de MATLAB R2023b se conservan junto a sus fases. La comprobación de las tablas usa exclusivamente la biblioteca estándar de Python.

Desde la raíz, con un entorno aislado ya provisto de esas versiones, ejecutar lo siguiente. Para un entorno nuevo, instalar antes las dependencias del archivo de versiones en un entorno virtual externo al repositorio.

```powershell
$py = (Get-Command python).Source
$analysis = Resolve-Path 'EMG_Prosthesis_TD3/matlab_code/analysis'
Push-Location "$analysis/retrospective_segmentation"
& $py -B -c "import run_myo_r2, run_recovery_experiments, spatial_followup, recovery_graphics, verify_human_pilot, check_exploration"
& $py -B -m unittest test_r0 test_r1 test_human_review
Pop-Location
Push-Location "$analysis/phase3"
& $py -B -m unittest test_phase3.ProtocolTests.test_block_and_capture test_phase3.ProtocolTests.test_loso_groups_and_unique_test test_phase3.ProtocolTests.test_balanced_and_ordinal
Pop-Location
```

En el respaldo pasaron las importaciones y 32 + 3 pruebas con el entorno existente y una copia aislada del código. Hubo avisos de deprecación de Pyparsing en Matplotlib. Se sustituyeron identificadores literales por reglas de número de capturas y casos sintéticos, se retiraron relatos individuales de las plantillas y el orden de prioridad se obtiene del paquete privado del visor. La versión pública normaliza finales de línea. Para auditar las huellas históricas del código utilizar los originales privados. El plan R2 A–D mantiene el SHA256 `b51952caa5e745893afa1d389517fa9918d2a836177886c9206529caefcc2c4f`.

## Insumos para una reproducción completa autorizada

En el [código publicado para la reproducción](https://github.com/Cesarbmm/ProtesisPracticas/commit/82de463dde3529af5c7a95b8a3e4c48690e3bac2) se comprobó también la lectura con `protect()` en modo de solo verificación. Pasaron las 377 entradas de esa función y los 80 MAT. Las tres entradas restantes de las 380 corresponden a los scripts que se añaden al validar la salida. Al comparar los insumos de `protect()` con el manifiesto histórico solo cambiaron las huellas de siete archivos del árbol de análisis, por edición para publicación o formato de texto. Son `explore_review.py`, `quality.py`, `run_recovery_experiments.py`, `human_review.py`, `modeling.py`, `features3.py` y `evaluation_plan.json`. Esta comprobación de insumos no acredita una nueva ejecución integral.

Conservar la jerarquía relativa a `EMG_Prosthesis_TD3/matlab_code`. No improvisar sustitutos para entradas ausentes. Las carpetas de esta tabla están bajo `results/`.

| Ejecución | Insumos privados |
|---|---|
| `phase0_audit/run_20261122_000655` | `02_sessions.csv`, `private/files.csv` y los 80 MAT referidos por el sello de R1 en el árbol original `data_acquisition/` |
| `phase1_signal_quality/run_20261122_012435` | `channel_metrics.csv`, `eligibility.csv` |
| `phase3_separability/run_20261122_161348` | `features.csv`, `trials.csv`, `metrics.csv`, `predictions.csv` |
| `phase4_longitudinal/run_20261123_013001` | `longitudinal_pairs.csv` |
| `phase5_scientific_synthesis/run_20261125_012500` | `provenance_manifest.json` |
| `myo_v1_recovery/run_20261130_113159` | `provenance.json`, `blind_freeze.json`, selección, candidatos, anotaciones y evaluación temporal de R1 |
| `myo_v1_recovery/run_20261217_231101` | `bundle.json`, `viewer_provenance.json`, `technical_check.json`, vistas binarias en `blind/` y versiones completas v000001 a v000053, incluidos sus sellos |
| `myo_v1_recovery/run_20261226_001654` | `provenance.json`, `pilot_contrast.csv`, `provisional_cores.csv`, `pilot_channels.csv` |

**Solo para una futura reproducción autorizada con ajustes estadísticos.** El [lanzador](../../EMG_Prosthesis_TD3/matlab_code/analysis/retrospective_segmentation/run_myo_r2.py) usa [recuperación y experimentos](../../EMG_Prosthesis_TD3/matlab_code/analysis/retrospective_segmentation/run_recovery_experiments.py), [análisis espacial](../../EMG_Prosthesis_TD3/matlab_code/analysis/retrospective_segmentation/spatial_followup.py) y [gráficos](../../EMG_Prosthesis_TD3/matlab_code/analysis/retrospective_segmentation/recovery_graphics.py), con funciones de las fases previas. En el entorno anterior, `& $py -B "$analysis/retrospective_segmentation/run_myo_r2.py"` sin optimización crea una carpeta nueva `results/myo_v1_recovery/run_YYYYMMDD_HHMMSS/` en hora de Guayaquil. Revisar `validation.json`, `provenance.json` y ejecutar el verificador contra la nueva salida. Los informes interpretativos del corte original son documentos históricos. Cualquier discrepancia se estudia conservando ambas salidas privadas.
