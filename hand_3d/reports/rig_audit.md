# Auditoría del GLB local

Medido en Blender 5.3.0, importación `TEMPERANCE`. El original y su
copia tienen SHA-256 `4e9a6219f4147f80fbd29cd4c349e1ae1d59d436d81822a0da8247984cb2d4e9`. La descarga oficial se verificó byte a byte
por SHA-256 durante la inspección.

| Región | Huesos |
| --- | --- |
| Muñeca y palma | hand_r |
| thumb | thumb_01_r → thumb_02_r → thumb_03_r |
| index | index_01_r → index_02_r → index_03_r |
| middle | middle_01_r → middle_02_r → middle_03_r |
| ring | ring_01_r → ring_02_r → ring_03_r |
| pinky | pinky_01_r → pinky_02_r → pinky_03_r |

- Malla principal de 8,120 vértices y 12,728 caras,
  un material y un modificador Armature. Todos sus vértices tienen peso.
- 16 huesos, con cadenas de tres segmentos por dedo. La raíz
  común representa muñeca y palma. La pose importada es la postura de enlace del GLB.
- Escala del armature redondeada a (-0.95999, -1.09996, -0.93194).
  Se conservan su transformación y las matrices de enlace. La escena de presentación
  usa un marco fijo derivado de las articulaciones.
- El GLB y la escena importada carecen de acciones, constraints y drivers.
  Las rotaciones locales reproducen un control FK; el rig importado carece de IK.
- Con la heurística predeterminada `BLENDER`, el importador asigna la forma
  personalizada `Icosphere` a los 16 huesos. La esfera auxiliar aparece en la
  colección oculta `glTF_not_exported` y carece de pesos. Con `TEMPERANCE`, usado
  para el maestro, los huesos apuntan hacia el siguiente centro articular y la
  esfera no se genera. Se inventariaron ambas importaciones. Las capturas de
  esqueleto muestran los centros articulares y los enlaces entre ellos.
- rig_audit.json (archivo generado localmente, `rig_audit.json`) registra matrices, ejes, coordenadas, escalas, colecciones, objetos
  y estadísticas de pesos. Los resultados por eje se generan en [joint_calibration.md](joint_calibration.md).

Fuente [Innerscene, Posable anatomical right hand](https://www.innerscene.com/tools/library/3d-parts/posable-anatomical-right-hand-f6098b4f).
Visor [hand-posable.glb](https://www.innerscene.com/v/5mxEMJSd7j13yI1az2Ijo3).
La ficha atribuye la malla, el rig y los pesos a MakeHuman/MPFB bajo CC0. Los
metadatos del GLB dedican la obra derivada a [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).
