# Selección del modelo

**Seleccionado: Posable Anatomical Right Hand, Innerscene.** El GLB local coincide
con la descarga oficial. Completó los barridos, la inspección de las poses, el
control independiente y la ida y vuelta en GLB. Se conservaron los 16 huesos,
sus pesos y la geometría original en reposo. La licencia CC0 permite conservar la
copia fuente junto a los derivados. [Ficha y descarga oficial](https://www.innerscene.com/tools/library/3d-parts/posable-anatomical-right-hand-f6098b4f)

| Modelo | Anatomía, deformación y pulgar | Automatización, GLB y MediaPipe | Licencia y coste |
| --- | --- | --- | --- |
| **Innerscene** · medido | Mano derecha con 15 articulaciones digitales y raíz. Permite puño, extensión y oposición programada. Conserva pliegues visibles del skinning en flexión profunda. | Dieciséis huesos importados y comprobados en Blender 5.3. La partida desde GLB requirió reconstruir límites. Los 16 orígenes articulares y las cinco puntas marcadas tienen correspondencia potencial con los 21 landmarks. | CC0. 8.120 vértices y 12.728 caras importadas. En el equipo local, el lote de 15 PNG de 720 px terminó en unos 3,5 s con Workbench, incluyendo el arranque. |
| **Emma Lieker** · documentado | La autora publica FK de 21 huesos, límites y presets. El BLEND permitiría evaluar directamente los presets de puño y mano plana. | BLEND publicado para Blender 4.5 o posterior y GLB horneado. La asociación con landmarks requeriría revisar la jerarquía y comprobar los ejes en Blender 5.3. | CC BY-NC 4.0 y atribución a Emma L. D. Lieker. 3.007 vértices y 5.790 triángulos según la autora. Coste de ejecución pendiente de medir. |
| **MakeHuman / MPFB** · documentado | Generador de personajes completos. Sería necesario extraer, cerrar y validar la malla de la mano y elegir el rig. Es la base declarada del candidato que se validó. | Generación y rig en Blender. El antebrazo, las articulaciones digitales y el pulgar dependerían del rig elegido. Exportación y correspondencia con landmarks quedarían por verificar sobre la mano extraída. | Recursos base CC0; código de MPFB GPLv3. Coste adicional de preparar y validar la extracción. |
| **MANO** · documentado | Modelo paramétrico de mano derivado de escaneos. Requiere evaluar pose y deformación y construir una presentación editable para Blender. | La conversión de parámetros y jerarquía a un rig editable y exportación GLB requerirían un adaptador y una nueva prueba de deformación. | Licencia personal para usos no comerciales definidos por Max Planck; la distribución requiere permiso. Coste de integración superior por el paso de conversión. |

Las tres alternativas quedaron como comparación documental. El criterio de
escalamiento era que Innerscene siguiera fallando después de ajustar las posturas
y el recorrido. El primer ajuste lineal produjo cruces; el recorrido calibrado
los evitó en la prueba sincronizada.

- Emma Lieker, [repositorio con BLEND y GLB](https://github.com/emmalieker/anatomical-hand-model) y [ficha en Sketchfab](https://sketchfab.com/3d-models/anatomically-accurate-rigged-hand-model-for-xr-86f37207468b427ead21e2eef820c06c).
- MakeHuman Community, [MPFB2](https://github.com/makehumancommunity/mpfb2) y [licencia de código y recursos](https://github.com/makehumancommunity/mpfb2/blob/master/LICENSE.md).
- Romero, Tzionas y Black, [MANO](https://mano.is.tue.mpg.de/) y [licencia](https://mano.is.tue.mpg.de/license.html).
