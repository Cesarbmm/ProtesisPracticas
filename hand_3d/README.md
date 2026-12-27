# Mano derecha articulada · Fase 1

Modelo experimental de visualización en Blender 5.3. Los porcentajes son referencias
de un recorrido cinemático programado. La muñeca permanece fija.

## Abrir el panel en Windows

1. Haz doble clic en [open_hand_master.cmd](open_hand_master.cmd). El lanzador abre
   [models/hand_master.blend](models/hand_master.blend) y carga el panel **Mano**.
2. En la Vista 3D, usa **Apertura general** o pulsa **0 %, 25 %, 50 %, 75 % o 100 %**.
   Pulsa `N` sobre la Vista 3D para mostrar la barra lateral si está cerrada.
3. Desmarca **Sincronizar pulgar** para ajustar **Pulgar** de forma independiente.
   Los controles generales respetan la rotación actual del pulgar hasta resincronizarlo.
4. Pulsa **Restablecer** para volver a la postura original de Innerscene. Al mover
   un control o elegir un preset se vuelve al recorrido programado.

En un BLEND abierto desde el explorador, el panel se puede cargar desde
**Scripting → Text Editor → Open**, seleccionando `scripts/blender_panel.py` y pulsando
**Run Script**. El lanzador hace esto en un paso y usa la instalación estándar de
Blender 5.3 o el `blender.exe` disponible en `PATH`.

## Control por Python

Ejemplo desde la consola Python de Blender con el maestro abierto y su armature
seleccionado. Los valores son números finitos de 0 a 100.

```python
import sys
import bpy

sys.path.insert(0, bpy.path.abspath("//../scripts"))
from hand_controller import HandController

hand = HandController(bpy.context.active_object)
hand.set_opening(50)
hand.set_thumb_opening(35)
hand.set_finger_opening("index", 65)
hand.set_finger_openings({"thumb": 30, "index": 50, "middle": 48, "ring": 52, "pinky": 45})
hand.reset_rest_pose()
```

`set_opening` aplica un porcentaje a los cinco dedos. El diccionario admite un
subconjunto y se valida antes de cambiar el rig. Cada instancia opera sobre su
propio armature. Los sliders muestran los últimos valores introducidos desde el
panel. Los nombres, límites y recorridos se guardan en [config/](config) y quedan
incluidos en el maestro al generarlo.

## Reproducir los artefactos

Desde la raíz del repositorio, en PowerShell:

```powershell
$blender = "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
& $blender --background --factory-startup --disable-autoexec --python-exit-code 10 --python hand_3d/scripts/audit_rig.py
& $blender --background --factory-startup --disable-autoexec --python-exit-code 10 --python hand_3d/scripts/test_joints.py
& $blender --background --factory-startup --disable-autoexec --python-exit-code 10 --python hand_3d/scripts/generate_poses.py
& $blender --background --factory-startup --disable-autoexec --python-exit-code 10 --python hand_3d/scripts/render_poses.py
& $blender --background --factory-startup --disable-autoexec --python-exit-code 10 --python hand_3d/scripts/render_poses.py -- --sweep-review
& .\hand_3d\scripts\make_comparison.ps1 -View three_quarter
& $blender --background --factory-startup --disable-autoexec --python-exit-code 10 --python hand_3d/scripts/validate_poses.py
& .\hand_3d\open_hand_master.cmd --verify
```

La verificación de escritorio abre una instancia de Blender, prueba los controles,
guarda el resultado (archivo generado localmente, `reports/panel_validation.json`) y cierra esa instancia.
El [GLB](models/hand_rigged.glb) contiene el clip de prueba `ReferenceOpening_0_to_100`.
La [hoja comparativa](renders/comparison.png) usa tres cuartos. Las vistas palmares y laterales se generan localmente.

## Correspondencia futura con MediaPipe

| Región | Cabezas de los huesos | Landmark de punta |
| --- | --- | ---: |
| Muñeca | `hand_r` → 0 | |
| Pulgar | `thumb_01_r` → 1, `thumb_02_r` → 2, `thumb_03_r` → 3 | 4 |
| Índice | `index_01_r` → 5, `index_02_r` → 6, `index_03_r` → 7 | 8 |
| Medio | `middle_01_r` → 9, `middle_02_r` → 10, `middle_03_r` → 11 | 12 |
| Anular | `ring_01_r` → 13, `ring_02_r` → 14, `ring_03_r` → 15 | 16 |
| Meñique | `pinky_01_r` → 17, `pinky_02_r` → 18, `pinky_03_r` → 19 | 20 |

Las puntas se aproximan mediante marcadores en la piel distal. Para convertir
segmentos de landmarks en ángulos locales habrá que calibrar la mano derecha,
el marco de la palma, los signos y la escala. Los segmentos de dos puntos
determinan la dirección; la torsión requiere geometría adicional o una hipótesis
de control. El vector por dedo permite empezar con porcentajes y ampliar después
el adaptador a ángulos por articulación. La independencia entre dos armatures y
sus mallas se verificó en la escena. [Índices oficiales de Hand Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker#models)

## Evidencia

- [Auditoría del rig y procedencia](reports/rig_audit.md)
- [Ejes, signos y pruebas articulares](reports/joint_calibration.md)
- [Comparación de modelos](reports/model_comparison.md)
- [Validación, contactos aproximados y limitaciones](reports/validation.md)

## Criterios de aceptación

- El modelo fuente conserva su SHA-256 y el maestro conserva jerarquía, proporciones
  de reposo, malla y pesos. La muñeca conserva su matriz durante el recorrido.
- Las cinco poses se distinguen visualmente. La extensión, el cierre y la oposición
  progresan sin cruces sostenidos, hiperextensión aparente ni colapso de la superficie.
  Se admiten contactos superficiales comprobados. El barrido usa pasos de 1 %.
- Las llamadas repetidas producen los mismos canales articulares y el estado de
  una mano no afecta al de otra. Las cinco poses siguen disponibles al reabrir el maestro.
- El GLB reimportado conserva skinning y reproduce las cinco poses con un error
  espacial máximo de 0,1 mm. El panel se comprueba en Blender de escritorio.
