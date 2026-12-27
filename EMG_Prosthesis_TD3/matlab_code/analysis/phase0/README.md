# Auditoría Myo de Fase 0

El runner recorre la raíz local de adquisición y lee señales únicamente después del filtro nominal y de procedencia. La unidad de sesión de este software es una captura persistida. La aprobación nominal del investigador para esta campaña se conserva en una lista privada local. Un mismo participante puede tener varias capturas y visitas sin correspondencia uno a uno.

## Entorno utilizado

Windows, PowerShell, Python 3.11, MATLAB R2023b en PATH y el checkout que contiene el directorio acquisition. No se necesita conectar el Myo. Las dependencias Python resueltas para Windows están fijadas en requirements.lock. Desde la raíz del repositorio, preparar el entorno una sola vez:

~~~powershell
$src = 'EMG_Prosthesis_TD3/matlab_code/analysis/phase0'
$venv = Join-Path $env:LOCALAPPDATA 'MyoPhase0/venv'
python -m venv $venv
$py = Join-Path $venv 'Scripts/python.exe'
& $py -m pip install -r (Join-Path $src 'requirements.lock')
~~~

Las tres skills metodológicas se instalaron en un directorio aislado. El runner trabaja sin red. En una máquina nueva se pueden reproducir las referencias desde el repositorio público con el instalador de Codex, fuera de la adquisición. El cuarto SKILL.md, statistical-analysis, se consultó en la misma revisión para el diseño longitudinal posterior. La licencia del conjunto y de las cuatro skills es MIT. No se ejecutan utilidades de K-Dense sobre los datos humanos.

~~~powershell
$rev = 'ec59a29a03d5c40f73ab40878df04860bc00e876'
$installer = Join-Path $env:USERPROFILE '.codex/skills/.system/skill-installer/scripts/install-skill-from-github.py'
$skillDest = Join-Path $env:LOCALAPPDATA 'MyoPhase0/skills/ec59a29'
python $installer --repo K-Dense-AI/scientific-agent-skills --ref $rev --path skills/exploratory-data-analysis skills/scientific-visualization skills/scientific-critical-thinking --method download --dest $skillDest
~~~

## Ejecución desde la raíz del repositorio

~~~powershell
$src = 'EMG_Prosthesis_TD3/matlab_code/analysis/phase0'
$py = Join-Path $env:LOCALAPPDATA 'MyoPhase0/venv/Scripts/python.exe'
$env:PYTHONDONTWRITEBYTECODE = '1'
& $py -B (Join-Path $src 'run_phase0_audit.py')
~~~

El runner ejecuta los tests antes de abrir la adquisición humana y registra la evidencia en 00_environment.json. Para ejecutar únicamente los fixtures, usar `& $py -B -m unittest discover -s (Join-Path $src 'tests') -v`.

La lista confirmada está fuera del código, en results/phase0_audit/private/approved.csv. Contiene subject, participant_id y alias. El runner conserva una copia privada dentro de cada ejecución. Para reproducir una corrida con su lista original se puede pasar --approved seguido de la ruta privada a esa copia. Un ID, una expresión nominal o un número de sesiones por sí solos son insuficientes. Los alias deben coincidir entre la lista confirmada, el registro y participant.json. Selección adicional por reserva, UUID, campaña, proveedor y confirmación del operador. Las carpetas con identidad controvertida quedan pendientes de revisión.

## Lectura y resultados

El lector inspect_phase0.m procesa un archivo a la vez en MATLAB. Los trabajos y el resultado intermedio de MATLAB están en private/. Cada MAT definitivo se concilia con el manifest; los prefijos y temporales quedan contabilizados en 11_provenance_manifest.csv. El runner jamás invoca recoverMyoSession. El estado administrativo se contrasta con filas válidas únicas y eventos de bloque. Los checks por archivo son independientes del dictamen global de cierre.

Cada ejecución crea un directorio run_YYYYMMDD_HHMMSS distinto con fecha de Guayaquil, bajo matlab_code/results/phase0_audit/. El informe de entrada es 09_PHASE0_REPORT.md. Los CSV usan encabezados UTF-8, punto decimal, y JSON para listas dentro de celdas. figures/manifest.json enlaza cada PNG y PDF con los SHA256 de sus tablas de origen. El área private/ contiene datos identificables y rutas originales; su acceso corresponde exclusivamente al equipo autorizado.

El código de salida 0 representa auditoría cerrada. El código 2 indica auditoría parcial o bloqueada. Una excepción indica interrupción; conservar ese directorio y repetir en uno nuevo. Un cierre con hallazgos FAIL es posible si cada hallazgo está identificado y el alcance se ha cubierto. La preparación para Fase 1 se determina por captura y se informa separadamente.

## Pruebas e inmutabilidad

Las pruebas crean todas sus fuentes en directorios temporales. El fixture MATLAB genera un MAT v7 y uno v7.3, más estados parciales, un MAT con campos ausentes y otro ilegible. Dos ejecuciones sobre el mismo fixture verifican el inventario, los estados, el resumen y la conservación byte a byte. En la campaña se compara listado, tamaño y mtime de toda la raíz y SHA256 de las fuentes elegibles y administrativas leídas. El snapshot detallado es privado. La auditoría reutiliza los validadores del checkout y registra por separado su concordancia con los hashes del código histórico.
