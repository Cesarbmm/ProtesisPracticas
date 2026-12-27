# Validación del laboratorio

**Funcional en Windows 11.** El laboratorio abre de forma independiente y
ejecutó el recorrido GUI con video de referencia, seis mantenimientos de
calibración, cinco lecturas, cuatro GDL, pérdida y recuperación y guardado.
Python 3.12, MediaPipe 0.10.32, OpenCV 4.13.0.90, NumPy 2.2.6 y Tk 8.6.

## Medido

| Ensayo | Resultado |
| --- | --- |
| VIDEO prolongado con un puño público repetido, 640 × 480, 30 fps | 600,14 s, 18.001 resultados válidos, 29,99/s, 0 descartes, intervalo máximo 41,04 ms |
| Latencia computacional de VIDEO prolongado | P50 17,71 ms, P95 19,55 ms, P99 20,90 ms |
| Recursos de VIDEO prolongado | 65,0 % de un núcleo por tiempo de CPU y 188,8 MiB de RSS máximo muestreado |
| LIVE_STREAM en la cámara de índice 0 | 640 × 480, driver 30 fps, 31,83 fps en la ventana de recepción, P95 21,43 ms, cámara liberada. La escena no contenía mano visible |
| Prueba GUI con clips de referencia y calibración | 811 filas de fotograma, 127 resultados calibrados válidos, 16.191 filas de landmarks, cero desbordamientos del escritor |
| Lateralidad y pérdida | La muestra derecha sin espejo se siguió y con espejo de entrada se clasificó como izquierda. Los 38 resultados de la escena vacía fueron inválidos y los 38 de retorno se recuperaron |
| Oclusión parcial | 35/38 fotogramas conservaron la clasificación derecha y 3/38 se etiquetaron como mano no objetivo |

Datos VIDEO prolongado (archivo generado localmente, `performance_long.json`) · Cámara (archivo generado localmente, `camera_probe.json`) · GUI y registro (archivo generado localmente, `gui_validation.json`)

La acción de exportar copió los cinco CSV y ambos archivos de metadatos a
otra carpeta. Se verificó igualdad byte a byte del contenido.

La cámara también entregó 1.280 × 720, con 192 fotogramas y 31,96 fps
efectivos en una prueba de captura de seis segundos. El delegado GPU se probó
por separado y el paquete de Windows rechazó la inicialización porque fue
compilado con procesamiento GPU desactivado.
Pruebas de resolución y delegado (archivo generado localmente, `optional_probes.json`) · Captura del laboratorio con replay público (archivo generado localmente, `gui.png`)

## Indicadores y sensibilidad

La calibración de repetición seleccionó oposición normalizada para pulgar,
distancia base–punta para índice, anular y meñique, y flexión segmentaria
para medio. La selección se vuelve a evaluar en cada calibración. El
pulgar conserva abducción, flexión y relación con la palma por separado.

La mediana de desviación absoluta en una postura abierta estática fue de
0,06 a 0,78 puntos porcentuales según dedo. Al girar la imagen 22° las
medianas estuvieron entre 99,32 y 106,38 % sin recortar. Tras reducir su
escala a 0,78 estuvieron entre 100,11 y 107,76 %. Dos calibraciones de replay
produjeron una diferencia media de hasta 6,75 puntos al aplicar ambas al
mismo clip girado. Son pruebas de sensibilidad de la reconstrucción, con
fotografías públicas y transformaciones 2D. La prueba matemática del marco
confirmó invariancia ante rotación, traslación y escala uniformes en 3D.

El filtro exponencial de 65 ms cruzó el 50 % del escalón de prueba a 33,3 ms y
el 90 % a 133,3 ms con muestreo a 30 Hz. El ensayo geométrico comprobó
flexión independiente, pulgar y acoplamiento de anular y meñique. Se conservan
las estimaciones sin filtrar para analizar desfases entre dedos. El perfil
configurable puede desactivarse si ese retardo compromete la medición.
En el tramo abierto repetido, el filtro redujo la dispersión MAD de las cinco
salidas entre un 57 % y un 66 % después del calentamiento.
Resultados por indicador y escenario (archivo generado localmente, `replay_validation.json`)

## Alcance pendiente

La adquisición física de cámara se observó con una escena vacía. Las
posturas parciales, la oposición real del pulgar, la orientación y la
repetibilidad entre tomas todavía requieren un participante. Para ensayar
esa sesión conviene observar la palma y el pulgar con una vista de tres
cuartos moderada para reducir oclusiones. Esa orientación es una hipótesis
de prueba y la evidencia de replay solo cubre las vistas documentadas.
La validez de los resultados en video no mide el tiempo físico de exposición.

LocateAnything3D estima cajas, posición, tamaño y pose de objetos a partir de
una imagen RGB y un prompt. Su sitio anuncia la publicación futura del código
y ofrece artículo y benchmarks. Mientras no publique una ruta reproducible,
los requisitos de instalación local quedan sin verificar. Podría ayudar a
clasificar objetos o proponer un agarre en una fase posterior. El seguimiento
de articulaciones depende aquí de Hand Landmarker.
[Proyecto de NVIDIA](https://nvlabs.github.io/LocateAnything3D/)
