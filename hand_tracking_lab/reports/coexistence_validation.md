# Coexistencia con MATLAB

Se midió Myo V2 en práctica simulada con el visor GLB en demostración, Hand
Tracking Lab solo con replay y ambas aplicaciones en el mismo equipo. Myo
V2 utilizó una copia temporal con participantes ficticios. El laboratorio
mostró y registró landmarks en CSV. Cada ventana de Myo duró unos 20 s y el
laboratorio mantuvo la fuente activa hasta que terminó esa ventana. Se
comparó el mismo clip público en los ensayos independientes y simultáneos.

## Carga de 640 × 480 a 30 fps

| Métrica | Myo V2 solo | En coexistencia |
| --- | ---: | ---: |
| Frecuencia de recepción EMG observada | 200,91 Hz | 201,29 Hz |
| Muestras recibidas/persistidas en la ventana | 4.034/4.034 | 4.017/4.017 |
| Intervalo máximo entre recepciones | 32,95 ms | 121,80 ms |
| P95/P99 de intervalos | 31,30/31,89 ms | 30,99/31,59 ms |
| Muestras con código de error de reloj | 0 | 1 |
| CPU MATLAB durante la ventana | 10,61 s | 11,23 s |
| Memoria MATLAB | 2,25 GB | 2,39 GB |
| Utilización instantánea NVIDIA | 35 % | 59 % |

El visor GLB respondió en ambos ensayos y usó la RTX 5070 Laptop. La muestra
NVIDIA es del sistema y CPU/memoria de MATLAB corresponden a su proceso.
La frecuencia promedio no refleja el intervalo excepcional observado.

| Métrica del laboratorio | Solo | En coexistencia |
| --- | ---: | ---: |
| FPS de captura / inferencia / UI | 30,01 / 30,02 / 21,46 | 29,98 / 29,98 / 22,79 |
| P50 / P95 / P99 de inferencia | 18,84 / 20,36 / 21,51 ms | 20,79 / 23,64 / 32,30 ms |
| Fotogramas descartados | 5 | 4 |
| Pérdidas de seguimiento después de la primera detección | 0 | 0 |
| CPU del proceso, escala de un núcleo | 172 % | 197 % |
| Memoria del proceso | 219 MB | 219 MB |

El contador de descartes incluye el arranque del lector y el cierre, cuando
el mecanismo conserva solo el fotograma más reciente. Los intervalos EMG
se calcularon sobre los timestamps persistidos de cada ventana, usando las
marcas de recepción que pueden coincidir dentro de un mismo lote.

Datos brutos de coexistencia (archivo generado localmente, `coexistence.json`)

## Carga reducida de 480 × 360 a 20 fps

Se repitió la ventana simultánea usando el mismo contenido remuestreado.
Myo V2 registró 200,88 Hz y persistió las 4.011 muestras recibidas. El
intervalo máximo bajó a 32,90 ms y se observaron cero códigos de error de
reloj. El visor seguía respondiendo. En el laboratorio, la inferencia pasó
de 20,01 fps en solitario a 20,02 fps en paralelo, y el P95 fue 20,64 ms
y 20,07 ms, respectivamente. La cadencia de 20 fps reduce carga a costa de
la resolución temporal. La primera inicialización GLB del ensayo reducido
agotó el plazo de arranque. La ventana publicada corresponde al reintento
con GLB confirmado antes de comenzar a medir.

El modo reducido es un perfil para repetir pruebas de coexistencia. Se
requieren ventanas más largas con ambos procesos y una sesión física antes
de usar estas cifras para decidir una integración.
