# Validación de la mano de referencia

**Resultado: apta como referencia visual programada en Blender 5.3.0.**
Se revisaron las cinco poses desde las tres perspectivas, y se tomaron vistas
de 12, 20, 37, 63 y 87 % para revisar los tramos entre presets. La hoja de tres
cuartos muestra la progresión del cierre y la salida del pulgar.
[Comparativa](../renders/comparison.png) · Vistas intermedias (archivo generado localmente, `sweep_views`)

## Mediciones

| Comprobación ejecutada | Resultado |
| --- | --- |
| Geometría y jerarquía originales | Mismas posiciones locales de vértices y huesos, jerarquía y pesos. Diferencia máxima de la superficie al restablecer la pose importada: 0,000410 mm. |
| Recorrido y matriz de muñeca | 101 posiciones del 0 al 100 % y 101 en sentido inverso. Matriz de muñeca idéntica y canales articulares exactamente repetibles. La flexión de cada dedo largo progresa por Z y la punta del pulgar se desplaza hacia el lado radial al abrir. |
| Superficies en el recorrido conjunto | Cero pares de triángulos cruzados entre las regiones de palma y dedos analizadas. |
| Control independiente | 303 combinaciones del pulgar, con los otros dedos fijos en 0, 50 o 100 %. Cero cruces en esas combinaciones. Se verificó el aislamiento entre dedos y entre dos armatures con sus mallas. |
| Contacto aproximado en el puño | Distancias mínimas de la piel intermedia y distal a la región palmar: índice 2,05 mm, medio 3,15 mm, anular 4,31 mm y meñique 0,43 mm. Pulgar a palma 0,20 mm y pulgar a índice 4,72 mm. La configuración conserva un pequeño margen de cierre. |
| Límites articulares | Las 15 restricciones en ejes locales actúan en el maestro. Se verificó el recorte de una entrada fuera de rango en la PIP del índice. Activarlas en las cinco poses programadas cambió la superficie como máximo 0,000544 mm. |
| Persistencia | Las cinco poses se guardaron y reabrieron individualmente en archivos BLEND temporales. Los cuaterniones coincidieron exactamente. |
| Panel de escritorio | El lanzador abrió Blender 5.3.0. Se probaron las propiedades de los dos sliders, los cinco operadores de preset, la sincronización y el restablecimiento. |

Datos de validación (archivo generado localmente, `validation.json`) · Prueba del lanzador (archivo generado localmente, `panel_validation.json`) · Captura del panel (archivo generado localmente, `panel_validation.png`)

## Intercambio GLB

El GLB reimportado conservó los 16 huesos, la jerarquía, el material, el skinning y
la pista horneada. Al pasar de 8.120 a 8.196 vértices de importación se observó una
separación de vértices con coordenadas coincidentes. El error máximo de los pesos
comparados espacialmente fue de 1,2 × 10⁻⁷. El panel, los límites y los puntos de
control editables están en el BLEND y en Python.

| Apertura | Error máximo de articulaciones, mm | Error máximo de vértices, mm |
| --- | ---: | ---: |
| 0 % | 0,000294 | 0,000649 |
| 25 % | 0,000261 | 0,000528 |
| 50 % | 0,000222 | 0,000460 |
| 75 % | 0,000322 | 0,000509 |
| 100 % | 0,000205 | 0,000441 |

Umbral de aceptación: 0,1 mm. Blender informó que horneó las restricciones al
exportar y reportó bloques de memoria pendientes al cerrar ese proceso. El
proceso terminó con código 0 y la reimportación del archivo pasó la prueba.
[GLB de prueba](../models/hand_rigged.glb) · [Especificación glTF 2.0](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.pdf)

## Alcance y límites observados

- El primer recorrido lineal del pulgar cruzaba el índice cerca del 25 %. Se
  ajustaron el cierre de los dedos y los límites, y se adelantó la salida radial
  del pulgar con puntos de control en 15 y 45 %. Al independizarlo fuera del
  recorrido validado sí pueden aparecer cruces. Con la mano al 20 % y el pulgar
  al 5 %, por ejemplo, se detectaron 67 pares de triángulos pulgar–índice.
- La prueba BVH compara triángulos dentro de cada región de peso dominante.
  Excluye las transiciones en las comisuras y los cruces dentro de un mismo dedo.
  Las distancias son aproximaciones geométricas en la piel; la revisión visual
  cubre pliegues, huecos y continuidad que el recuento por sí solo deja abiertos.
- La malla lineal del original conserva pliegues y marcas en nudillos y base de la
  muñeca, más visibles en flexión profunda. La escala no uniforme del armature
  produce una variación máxima del 10,47 % en la distancia mundial entre dos
  articulaciones consecutivas, medida entre el mínimo y el máximo del barrido
  respecto a la distancia abierta. Las longitudes locales de reposo se conservaron.
- Para la siguiente fase, calibrar el marco de la palma y los ejes por participante
  antes de convertir landmarks a aperturas o ángulos. Usar dos armatures con la
  misma configuración y conservar el barrido como prueba de regresión. Si se
  requiere medir longitudes físicas durante el movimiento o garantizar contacto
  en combinaciones independientes, evaluar un rig con escala uniforme y un
  modelo explícito de colisión.
