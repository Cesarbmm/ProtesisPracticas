# Hand Tracking Lab

Laboratorio independiente para observar los 21 puntos de una mano derecha,
calibrar aperturas por dedo y guardar ensayos exploratorios en CSV. Usa
Tk 8.6 con la identidad LABIA, OpenCV para la fuente y MediaPipe Tasks en CPU.
Trabaja con la cámara en `LIVE_STREAM` y con archivos en `VIDEO`.

## Abrir en Windows

Desde la raíz del repositorio, con Python 3.12 de 64 bits registrado en `py`:

```powershell
powershell -ExecutionPolicy Bypass -File .\hand_tracking_lab\setup_tracking_lab.ps1
.\hand_tracking_lab\open_hand_tracking_lab.cmd
```

El instalador crea `.venv` dentro del laboratorio, comprueba el SHA-256 del
modelo y fija las versiones verificadas. Tras instalar, el funcionamiento es
local. El modelo Hand Landmarker Float16 v1 de Google tiene SHA-256
`fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1`.
La ficha de Hand Tracking identifica la licencia Apache 2.0.
[API de Hand Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker?tab=Python) · [Modelo oficial v1](https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task) · [Ficha del modelo](https://storage.googleapis.com/mediapipe-assets/Model%20Card%20Hand%20Tracking%20%28Lite_Full%29%20with%20Fairness%20Oct%202021.pdf)

1. Seleccione la cámara por nombre y pulse **Probar cámara**. Esta vista
   muestra la fuente real sin MediaPipe. **Espejo** afecta únicamente a la vista.
   Use **Actualizar cámaras** al conectar una USB y **Guardar cámara** para
   recordar el dispositivo, el backend, el perfil, el formato y el espejo.
2. Pulse **Iniciar seguimiento** cuando ya vea imagen. Muestre una mano
   derecha cómoda con muñeca y dedos en cuadro. Siga la
   indicación de postura y pulse **Capturar postura** en cada uno de los seis
   intervalos de dos segundos. **Restablecer** inicia otra calibración.
3. Observe los cinco indicadores y los cuatro GDL virtuales. El suavizado
   exponencial es configurable en segundos. `off` muestra valores instantáneos.
4. Pulse **Iniciar registro**, **Detener registro** y **Exportar resultados**.
   El registro local está en `data/test_session_*` y contiene landmarks y
   números. La cámara se libera al detenerla o al cerrar la ventana.

El perfil **Independiente** solicita 640 × 480 a 30 fps. El perfil **Coexistencia**
solicita 480 × 360 a 20 fps y limita la inferencia a 20 fps. La vista previa
informa la resolución negociada por el driver. **Índice avanzado** está
disponible para pruebas directas y sus índices dependen del backend.

La numeración de dispositivos depende del backend y del equipo. Comprobar la identidad de la cámara antes de cualquier uso autorizado.

Para correr el diagnóstico cierre las vistas previas y ejecute desde la raíz:

```powershell
.\hand_tracking_lab\diagnose_cameras.cmd
```

El lanzador guarda JSON y Markdown en `reports/camera_diagnostics/`. Puede
usar `--defaults-only` para una comprobación breve o `--ffmpeg C:\ruta\ffmpeg.exe`
para consultar los modos anunciados por DirectShow si ya tiene FFmpeg.
El modo explícito `open_hand_tracking_lab.cmd --video ruta.mp4` conserva las
pruebas reproducibles y se identifica como video de referencia.
Diagnóstico y validación de la Fase 4.1 (archivo generado localmente, `reports/camera_phase41.md`)

## Convención de motores

| Orden de salida | Articulación virtual |
| --- | --- |
| M1 | Meñique y anular acoplados |
| M2 | Índice |
| M3 | Pulgar |
| M4 | Medio |

M1 usa por defecto la media de anular y meñique. `ring_weight` permite cambiar
el peso del anular. Se conservan ambos dedos y su diferencia absoluta. El
vector se expresa en referencias calibradas individuales. La representación
es virtual y carece de una calibración de desplazamiento de actuadores.

## Coordenadas y contrato

`palm_frame.py` toma la muñeca como origen, alinea el eje longitudinal hacia
el MCP medio y ortogonaliza el eje radial hacia el índice. La normal resulta
del producto vectorial radial × longitudinal. Las distancias se dividen por
el ancho palmar proyectado. Los world landmarks son estimaciones monoculares.
Se registran ambas coordenadas y la puntuación de **lateralidad** que devuelve
la API. El seguimiento inválido mantiene vacías las variables ausentes.

Cada dedo compara alcance base–punta, flexión inferida y orientación. Para el
pulgar también queda el alcance de oposición al MCP del meñique y la abducción
en el plano palmar. Se elige un indicador por dedo mediante separación, dispersión
robusta y consistencia de las tres repeticiones. Los CSV conservan los descriptores,
la selección, el valor bruto, el porcentaje sin recortar, el limitado y el suavizado.

El resultado reutilizable se publica como el último elemento de `Session.last`.
`finger_openings` conserva las cinco claves por dedo y `virtual_dof` tiene
el orden virtual acordado para el proyecto. Un ejemplo ilustrativo es `virtual_dof=[46,51,42,53]`
para `thumb=42`, `index=51`, `middle=53`, `ring=47`, `pinky=45`.
Al perder el seguimiento, las aperturas y el vector pasan a `null` y el filtro
se reinicia. Los IDs de fotograma ligan recepción, envío, resultado, UI y
persistencia. `source_ms` pertenece al archivo y `task_ms` es el reloj lógico
de entrada a MediaPipe. Los timestamps monotónicos en nanosegundos describen
software local, sin sincronía instrumental con exposición o Myo.

Para un futuro retargeting, el controlador de Blender ofrece
`set_finger_openings(values)` y la interfaz debe recibir los cinco dedos, con
verificación del pulgar independiente. La escala no uniforme del rig puede
variar distancias mundiales hasta 10,47 %. Sus poses son referencias programadas.
La trayectoria independiente del pulgar también puede producir intersecciones
en ciertas combinaciones de posturas.
[Validación del rig](../hand_3d/reports/validation.md)

## Pruebas reproducibles

Desde `hand_tracking_lab`:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p 'test_*.py' -v
$fixtures = Join-Path $env:TEMP 'hand_lab_fixtures'
.\.venv\Scripts\python.exe -B -m tests.make_replay_fixtures $fixtures
.\.venv\Scripts\python.exe -B -m tests.gui_benchmark --video "$fixtures/alternating.mp4" --seconds 27 --out "$fixtures/gui.json" --calibrate
.\.venv\Scripts\python.exe -B -m src.benchmark --video "$fixtures/fist.mp4" --paced --seconds 600 --out "$fixtures/long.json"
```

[Validación cinemática y de interfaz](reports/tracking_validation.md) ·
[Medición de coexistencia](reports/coexistence_validation.md)
