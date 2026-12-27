# Mano derecha · Estímulos visuales de Fase 2

Los MP4 oficiales (archivo generado localmente, `animations/mp4`) representan el estímulo programado. Cada
archivo mantiene la postura inicial, realiza el movimiento y mantiene la postura
final. Las demostraciones (archivo generado localmente, `animations/preview`) incluyen un retorno y están
identificadas con el sufijo `_demo_loop`.

## Seleccionar y reproducir en Blender

1. Haz doble clic en [open_hand_animated.cmd](open_hand_animated.cmd) desde el
   Explorador de Windows. Se abre [hand_animated.blend](models/hand_animated.blend)
   con **Animaciones de mano** en la barra lateral de la Vista 3D. Pulsa `N` si
   necesitas mostrar la barra.
2. Selecciona el movimiento. El panel indica las aperturas absolutas de partida
   y llegada. Selecciona **Duración fija** o **Velocidad normalizada**, ajusta los
   tiempos, los FPS y el perfil, y pulsa **Generar animación**. La línea temporal
   muestra el inicio y el fin del movimiento. En **Dope Sheet → Action Editor**
   puedes inspeccionar las curvas, seleccionar las Actions oficiales y ver sus
   fotogramas clave.
3. **Reproducir** comienza desde la postura inicial y se detiene en el último
   fotograma. **Demostración en bucle** añade el retorno inverso. Pulsa
   **Detener** o `Esc` para terminar la reproducción desde el panel.
4. **Restablecer / control manual** desvincula la Action y recupera la postura
   original. En ese estado vuelve a mostrarse el control manual de Fase 1.

El panel utiliza las ocho Actions guardadas cuando los ajustes coinciden con
su configuración. Los cambios de duración, perfil o variante generan una Action
de previsualización. Las Actions oficiales permanecen disponibles en el
archivo. El [GLB animado](models/hand_animated.glb) contiene las ocho Actions
experimentales horneadas para reutilización.

## Movimientos y reloj nominal

| ID | Dirección | Amplitud | Apertura inicial | Apertura final |
| --- | --- | ---: | ---: | ---: |
| `opening_025` | Apertura | 25 % | 0 % | 25 % |
| `opening_050` | Apertura | 50 % | 0 % | 50 % |
| `opening_075` | Apertura | 75 % | 0 % | 75 % |
| `opening_100` | Apertura | 100 % | 0 % | 100 % |
| `closing_025` | Cierre | 25 % | 100 % | 75 % |
| `closing_050` | Cierre | 50 % | 100 % | 50 % |
| `closing_075` | Cierre | 75 % | 100 % | 25 % |
| `closing_100` | Cierre | 100 % | 100 % | 0 % |

La versión entregada utiliza `smoothstep` y duración fija de 1 s de preparación,
3 s de movimiento y 1 s de mantenimiento final. La alternativa
`normalized_speed` calcula la duración del movimiento como
`full_range_duration_s × amplitud / 100`. Eso hace comparable la velocidad
media en porcentaje de apertura por segundo. La velocidad cartesiana de la
mano y la velocidad de cada articulación dependen de la pose. Ambas modalidades
se pueden evaluar desde el panel o la configuración.

Los tiempos se cuantizan por fase al entero de fotogramas más cercano, con
empates hacia arriba. Para 60 fps y 5,000 s se codifican 300 imágenes con índices
0–299. El movimiento empieza en el fotograma 60 (1,000 s) y llega al objetivo en
el 240 (4,000 s). Los índices 240–299 mantienen la postura final. El GLB incluye
una clave terminal en 5,000 s para conservar la duración total. Si el
mantenimiento final se ajusta a cero, el último fotograma codificado contiene
el extremo programado y el manifiesto indica su instante nominal.

Los [manifiestos JSON](animations/manifest.json) y [CSV](animations/manifest.csv)
describen ese reloj. Las [trayectorias por fotograma](animations/trajectories)
registran fase, apertura absoluta, ángulos locales solicitados por dedo y
cuaterniones locales efectivos después de restricciones en orden WXYZ.
El reloj nominal corresponde al video programado. Los tiempos efectivos de
pantalla y los movimientos del participante se medirán en la adquisición.

## Reproducir la generación

Desde la raíz del repositorio en PowerShell, usa Blender 5.3 y una carpeta con
`ffmpeg.exe` y `ffprobe.exe`. El generador admite `--timing` y `--render` después
del separador `--` para cargar otras configuraciones. Edita
[animation_timing.json](config/animation_timing.json) para los tiempos y
[animation_render.json](config/animation_render.json) para resolución,
perspectiva, motor y codificación. Con los valores incluidos se reproduce
la versión oficial. [Distribuciones Windows de FFmpeg](https://ffmpeg.org/download.html#build-windows)

```powershell
$blender = "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
$env:HAND_FFMPEG_DIR = "C:\ruta\a\ffmpeg\bin"
$options = @("--background", "--factory-startup", "--disable-autoexec", "--python-exit-code", "10")
& $blender @options --python hand_3d/scripts/generate_animations.py
& $blender @options --python hand_3d/scripts/validate_animations.py -- --stage rig
& $blender @options --python hand_3d/scripts/render_animations.py -- --job views
& .\hand_3d\scripts\make_animation_comparison.ps1
& $blender @options --python hand_3d/scripts/render_animations.py -- --job pilot
& $blender @options --python hand_3d/scripts/render_animations.py -- --job official
& $blender @options --python hand_3d/scripts/render_animations.py -- --job demos
& $blender @options --python hand_3d/scripts/validate_animations.py -- --stage media
& .\hand_3d\open_hand_animated.cmd --verify
```

El último comando abre una instancia de prueba de Blender, comprueba el panel y
cierra esa instancia. Los pilotes y las hojas de contacto quedan en `reports/`.

## Motor procedural

`Timeline.sample_time(seconds)` devuelve el tiempo, la fase y la apertura
programada. `Timeline.apply_at(hand, seconds)` aplica esa muestra a un
`HandController` explícito. La misma Timeline puede consultarse mientras otra
instancia del rig recibe órdenes independientes.

```python
from animation_controller import MOVEMENTS, Timeline, Timing
from hand_controller import HandController

stimulus = Timeline(MOVEMENTS["closing_025"], Timing())
sample = stimulus.sample_time(2.5)
stimulus.apply_at(HandController(reference_armature), sample.time_s)
```

El motor conserva la trayectoria sincronizada del pulgar de Fase 1. El
horneado usa claves lineales a un cuarto de fotograma para limitar los errores
de interpolación sin cambiar los FPS del video. El informe documenta las
pruebas de equivalencia y el alcance de la detección geométrica.
[Comparativa de perspectivas](reports/animation_comparison.png) ·
[Validación](reports/animation_validation.md)
