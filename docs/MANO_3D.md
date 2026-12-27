# Mano 3D · Alcance e integración con señales

**Punto de partida.** La rama pública [physical-plant-sandbox](https://github.com/Cesarbmm/ProtesisPracticas/blob/47e3925fb16e462659781117f18a7b88f16f2b81/EMG_Prosthesis_TD3/matlab_code/sandbox_physics/README_SANDBOX.md) registra reproducción de una trayectoria y visualización de la mano. El [modelo cinemático](https://github.com/Cesarbmm/ProtesisPracticas/blob/47e3925fb16e462659781117f18a7b88f16f2b81/EMG_Prosthesis_TD3/matlab_code/sandbox_physics/visualization/handKinematicModel.m) distingue los límites de encoder, el rango de la planta y los parámetros de dibujo. Esta nota describe la interfaz propuesta para una mano propia. No certifica la ejecución de una versión local ni identifica su rama por inferencia.

## Inventario verificado el 26 de diciembre de 2026

La rama [experiment/hand-3d](https://github.com/Cesarbmm/ProtesisPracticas/tree/experiment/hand-3d) parte de [b80ba2ae](https://github.com/Cesarbmm/ProtesisPracticas/commit/b80ba2aec60d93168785c342d1134c0e9b1751bc). Se recuperaron dos directorios de trabajo sin historial propio. El CAD mecánico S7 de la rama local `experiment/physical-plant-cad-viewer` se conserva aparte. La [historia experimental Myo](https://github.com/Cesarbmm/ProtesisPracticas/tree/experiment/myo-continuous-calibration-dataset/docs/investigacion) tiene su propia rama.

* **Modelo y permisos.** [GLB fuente](../hand_3d/sources/hand-posable.glb) de Innerscene, derivado de MakeHuman/MPFB, con dedicación CC0 1.0 documentada en la [auditoría](../hand_3d/reports/rig_audit.md). SHA256 `4e9a6219f4147f80fbd29cd4c349e1ae1d59d436d81822a0da8247984cb2d4e9`. El trabajo propio incorpora controles, calibración articular, poses, animación y verificación. Se retiraron rutas de equipo de las copias BLEND y se actualizaron las huellas del maestro en las trayectorias y manifiestos. Los originales quedan en respaldo privado.
* **Visor.** En Windows con Blender 5.3, ejecutar desde la raíz `.\hand_3d\open_hand_master.cmd` o `.\hand_3d\open_hand_animated.cmd`. El [panel](../hand_3d/README.md) permite mover los dedos y separar el pulgar. Las [ocho acciones](../hand_3d/ANIMATIONS.md) representan recorridos programados a 60 fps. La [validación histórica](../hand_3d/reports/validation.md) conserva limitaciones geométricas, incluidos contactos del pulgar. Los GLB están en [models](../hand_3d/models). El vídeo se puede regenerar localmente con FFmpeg.
* **Laboratorio óptico independiente.** El [procedimiento de instalación](../hand_tracking_lab/README.md) usa Python 3.12 x64, Tk 8.6, MediaPipe Tasks 0.10.32, NumPy 2.2.6 y OpenCV contrib 4.13.0.90. El instalador obtiene el modelo externo, verificado localmente con SHA256 `fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1`. Se estiman aperturas relativas desde 21 puntos y calibración individual. [virtual_dof.py](../hand_tracking_lab/src/virtual_dof.py) promedia anular y meñique para M1. La [prueba previa de coexistencia](../hand_tracking_lab/reports/coexistence_validation.md) documenta también incidencias de reloj. Sus utilidades específicas de V2, vídeos y registros quedan fuera de este paquete. Faltan sincronización verificada y validación contra apertura física.

### Comprobación sin cámara, hardware ni adquisición

Desde la raíz, con Blender en PATH y el entorno del laboratorio preparado, se puede comprobar el paquete así en PowerShell.

```powershell
blender --background --factory-startup --disable-autoexec --python-exit-code 10 --python hand_3d/scripts/check_package.py
Push-Location hand_tracking_lab
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p 'test_*.py'
Pop-Location
```

En este respaldo se abrieron ambos BLEND en segundo plano y se comprobaron las huellas del maestro y controladores, 16 huesos, muñeca fija en cinco poses y extremos sintéticos de los ocho movimientos. Pasaron 11 pruebas del laboratorio con el entorno local existente. Las comprobaciones se limitan a archivos, control gráfico y funciones sintéticas. Las mediciones de informes anteriores conservan su carácter histórico. La secuencia de integración descrita más abajo está pendiente.

## Qué representa cada señal

| Señal | Origen | Uso |
|---|---|---|
| Consigna | Protocolo visual | Instrucción dada a la persona |
| Apertura observada | Indicador óptico validado, con calidad y tiempo | Supervisión y evaluación del estimador |
| Apertura estimada | Historial causal de EMG | Predicción a contrastar con la referencia |
| Objetivo virtual por motor | Transformación explícita de la referencia o predicción | Entrada de un controlador de seguimiento por diseñar |
| Posición de planta | Simulador o encoder de un banco identificado | Movimiento ejecutado y error de seguimiento |
| Pose gráfica | Rig y transformación cinemática versionados | Inspección y comunicación |

## Convenciones de los cuatro motores

| Motor | Grupo mecánico histórico | Qué falta validar en una mano nueva |
|---|---|---|
| M1 | Meñique y anular | Acoplamiento y reparto de recorrido. Conservar las dos medidas antes de combinarlas. |
| M2 | Índice | Sentido de flexión y recorrido útil. |
| M3 | Pulgar | Oposición y flexión. Una sola distancia no separa ambos movimientos. |
| M4 | Medio | Recorrido y límites individuales. |

El orden histórico es `little, idx, thumb, mid`. Declarar unidades y sentido. Para apertura humana, 0 significa cerrada y 1 abierta. Si el visor representa flexión creciente al cerrar, probar la inversión con poses de referencia y evitar invertir dos veces. Una interpolación visual común de cuatro dedos ilustra un movimiento coordinado. No equivale a estimar cuatro grados independientes.

## Secuencia propuesta

1. Reproducir cuatro movimientos aislados con entradas sintéticas. Validar el orden, los signos, el acoplamiento M1, límites, determinismo y ausencia de conexiones físicas. Registrar archivos del modelo, versión, licencias y comando de arranque.
2. Reproducir una trayectoria óptica y mostrar en paralelo la predicción causal EMG. Usar el mismo tiempo y la misma escala. Mostrar huecos como pérdida de observación, sin rellenarlos con la consigna. Medir error en las señales originales antes del suavizado de dibujo.
3. Obtener el estado del simulador y calcular seguimiento, saturación, inversiones, desplazamientos en reposo y retraso. Evaluar el controlador con una referencia conocida primero y con la estimación EMG después. Agent7250 consume `markov52`. No admite directamente un escalar de apertura como entrada equivalente. Compararlo bajo su contrato original.
4. Para diseñar la nueva prótesis, establecer carrera útil, holgura, histéresis, gesto terminal y correspondencia de cada actuador con el recorrido de tendón y los ángulos articulares. El [estudio S4](https://github.com/Cesarbmm/ProtesisPracticas/blob/47e3925fb16e462659781117f18a7b88f16f2b81/EMG_Prosthesis_TD3/matlab_code/sandbox_physics/identification/S4_RESULTADOS.md) situó el mayor error del modelo histórico en el final de carrera. Reservar ensayos separados para ajuste y verificación de la mecánica nueva.

## Registro mínimo de integración

Por cada muestra conservar identificador de intento, reloj de origen, tiempo alineado, origen de señal, calidad, unidad, sentido y versión de transformación. Cuando exista, conservar el vector de cuatro posiciones y la diferencia entre objetivo y ejecución. Distinguir cámara, EMG, simulación y pruebas sintéticas en los nombres y en la leyenda. No fabricar posiciones de encoder desde puntos visuales.

La primera demostración termina en pantalla. El diseño, la comprobación en banco y la operación física tienen requisitos independientes. No transferir al mecanismo nuevo los límites del firmware antiguo sin caracterización.
