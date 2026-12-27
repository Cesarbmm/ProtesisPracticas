# Validación de los estímulos visuales · Fase 2

**Resultado: ocho estímulos oficiales verificados.** Se conservó Posable
Anatomical Right Hand de Innerscene. Se repitió la regresión de Fase 1 en una
copia temporal y se verificaron por SHA-256 110 archivos de esa fase. El maestro
animado conserva jerarquía, geometría local, pesos y matrices mundiales del rig
y la malla. [Validación de Fase 1](validation.md)

## Temporización y reproducción

- Los ocho MP4 duran 5,000 s y contienen exactamente 300 fotogramas a 60 fps.
  Cada archivo pasa por preparación, movimiento y mantenimiento final. Con la
  configuración de entrega, los anclajes del movimiento están en 1,000 y
  4,000 s. El último fotograma de video está en 299/60 s y el GLB conserva una
  clave terminal en 5,000 s. [Manifiesto](../animations/manifest.json)
- Se verificaron las ocho combinaciones de dirección y amplitud en ambas
  modalidades y con ambos perfiles. La apertura aumenta monotonamente en
  `opening_*` y disminuye en `closing_*`. Los mantenimientos conservaron la
  pose. La apertura y el cierre completos recorrieron las mismas aperturas
  normalizadas muestra a muestra en orden inverso.
- Blender 5.3.0 de escritorio abrió el lanzador y seleccionó las ocho Actions.
  Se probó el cambio de duración y perfil, la detención de la reproducción
  oficial en su último fotograma, un bucle de demostración y el retorno a los
  controles manuales. Resultado del panel (archivo generado localmente, `animation_panel_validation.json`) ·
  Captura del panel (archivo generado localmente, `animation_panel_validation.png`)

## Correspondencia entre controlador, BLEND, GLB y MP4

El horneado inicial con una muestra por fotograma excedió 0,1 mm entre
fotogramas cerca de un punto de control del pulgar. Se pasó a cuatro muestras
por fotograma en las Actions y en el GLB, conservando el reloj del estímulo y
el perfil solicitado. Las curvas son lineales entre las muestras. Se
verificaron 4.924 instantes por formato, incluidos fotogramas enteros, medios
fotogramas y muestras adicionales alrededor de 15 y 45 % de apertura.

| Comprobación espacial | BLEND | GLB reimportado |
| --- | ---: | ---: |
| Error máximo de superficie en fotogramas de video | 0 mm | 0,001067 mm |
| Error máximo de superficie entre fotogramas | 0,029302 mm | 0,029428 mm |
| Error máximo en posiciones articulares | 0,018956 mm | 0,019070 mm |
| Diferencia máxima en la matriz de muñeca durante cada clip | 0 | 0 |

El umbral espacial es 0,1 mm. El GLB conservó los ocho nombres, los 16 huesos,
el material, la jerarquía y el skinning. La diferencia máxima de pesos fue de
1,2 × 10⁻⁷. Los límites editables y el panel están en el BLEND. El exportador
resolvió las restricciones en las muestras, informó bloques de memoria
pendientes al salir y terminó con código 0. Se reimportó y verificó el archivo.

Se renderizaron los MP4 desde las Actions del BLEND. Se compararon siete
fotogramas decodificados por MP4 con sus PNG fuente y con muestras renderizadas
de nuevo tras reabrir el BLEND. El mayor error absoluto medio RGB fue de
0,462 unidades en escala 0–255. FFprobe contó los fotogramas y
confirmó H.264, 1920 × 1080, 60 fps, `yuv420p` y una sola pista de video por
archivo. Las ocho demostraciones pasaron la misma verificación de formato a
480 × 270, 24 fps, 192 fotogramas y 8,000 s.
Resultados numéricos (archivo generado localmente, `animation_validation.json`) · Hojas de contacto de los MP4 (archivo generado localmente, `animation_contacts`) ·
Muestras del retorno de demostración (archivo generado localmente, `animation_pilot/demo_loop.png`)

## Presentación y observaciones

- Se evaluaron las vistas palmar, lateral y de tres cuartos y se revisaron
  los pilotos de apertura y cierre a 480 × 270 y 24 fps antes del lote
  definitivo. Tres cuartos mostró simultáneamente la flexión y la trayectoria
  del pulgar. En el recorrido evaluado, la mano ocupó hasta el 84 % de la altura
  con la misma cámara ortográfica y fondo neutro en las ocho piezas. Los
  renders se ejecutaron con Blender Workbench en la NVIDIA GeForce RTX 5070
  Laptop GPU. [Perspectivas](animation_comparison.png) · Pilotos (archivo generado localmente, `animation_pilot`)
- La BVH revisó 2.612 aperturas distintas del recorrido sincronizado, las
  superficies horneadas cuando diferían del controlador y muestras del GLB
  reimportado. El recuento de cruces en las regiones evaluadas fue cero.
  El alcance excluye las transiciones de las comisuras y las intersecciones
  dentro de un mismo dedo, igual que en Fase 1.
- La escala no uniforme puede variar hasta un 10,47 % las distancias entre
  articulaciones consecutivas en coordenadas mundiales. Se conservan los
  pliegues de la malla en flexión profunda y la posibilidad de cruces fuera del
  recorrido sincronizado si se usa el control manual independiente.
- Los porcentajes, muestras y tiempos son del estímulo programado. Para
  sincronizarlo con Myo habrá que registrar el instante efectivo de presentación
  y la ejecución observada por separado. [Convención temporal y API](../ANIMATIONS.md)
