# Fase 5 · Expediente científico Myo

Desde la raíz del repositorio en Windows se utiliza el entorno de Fase 3 (Python 3.11, NumPy, Matplotlib y Pillow con versiones fijadas en `analysis/phase3/requirements.lock`). El análisis funciona sin conexión. Los enlaces editoriales se consultaron el 25 de noviembre de 2026; el runner reproduce la síntesis documental de esa fecha.

```powershell
$phase5 = 'EMG_Prosthesis_TD3/matlab_code/analysis/phase5'
$python = Join-Path $env:LOCALAPPDATA 'MyoPhase3/venv/Scripts/python.exe'
$env:PYTHONDONTWRITEBYTECODE = '1'
& $python -B -m unittest discover -s $phase5 -p test_phase5.py -v
& $python -B "$phase5/run_phase5.py"
```

Los cinco directorios definitivos están fijados en sources.py. Se requieren acceso de lectura a sus resultados, el índice privado de F0 para resolver los file_id y las fuentes originales correspondientes. La lectura de los MAT se limita al cálculo de SHA256. Las carpetas excluidas no forman parte del manifest científico. Los únicos archivos de resultados nuevos se escriben en una corrida exclusiva de phase5_scientific_synthesis. Un fallo deja el estado parcial.

## Reconstrucción de la evidencia

- ledger.py genera MASTER_RESULTS_TABLE.csv. La clave identifica población, tarea, variante y estadístico según la fuente. Se conservan valores de escala original, unidad y denominador, intervalo y tipo de intervalo. Las filas incluyen resultados secundarios y controles que no entran en el borrador.
- audit.py coteja inclusiones, máscaras de elegibilidad, agregados por persona, bootstrap y predicciones persistidas. text_audit.py comprueba cantidades de diseño y busca repeticiones de oraciones numéricas. La comparación automática de informes cubre oraciones con la misma estructura y tablas con idénticas cabeceras y claves de fila. CROSS_PHASE_AUDIT.md interpreta las comparaciones entre poblaciones y reformulaciones con definiciones distintas.
- claims.tsv y las plantillas Markdown enlazan interpretaciones con indicadores del registro. editorial.py sustituye las referencias con cifras y guarda la correspondencia por línea del borrador. MANUSCRIPT_METHOD_SOURCES.md cubre las constantes del diseño.
- figures5.py genera el esquema de protocolo/selección, verifica los hashes de figuras históricas y tablas fuente, y enlaza los paneles seleccionados. Los archivos históricos se referencian en su ubicación original.
- El manifiesto registra los hashes de insumos públicos y salidas, además de huellas agregadas de los resultados históricos y los MAT elegibles. La documentación ética o institucional que no forma parte de los resultados auditados requiere verificación humana.

Para comparar dos ejecuciones se pueden cotejar los hashes de los CSV, documentos y figuras de `provenance_manifest.json`. El tiempo de las pruebas en tests.txt puede variar. Los ensayos sintéticos cubren colisión de claves, fuente ausente, denominadores, escalas, intervalos, duplicación de trials y cambios de bytes.

El verificador automatiza ese cotejo y comprueba con Poppler que el diagrama tiene una página. Tras ejecutar dos veces el runner con la misma versión, usar:

```powershell
$root5 = 'EMG_Prosthesis_TD3/matlab_code/results/phase5_scientific_synthesis'
$runs5 = @(Get-ChildItem $root5 -Directory | Where-Object { (Get-Content -Raw (Join-Path $_.FullName 'summary.json') | ConvertFrom-Json).status -eq 'PHASE5_COMPLETE' } | Sort-Object Name)
& $python -B "$phase5/verify_runs5.py" $runs5[-1].FullName $runs5[-2].FullName
```
