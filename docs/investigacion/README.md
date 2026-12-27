# Prótesis de mano · Continuidad de la investigación

**Corte del 26 de diciembre de 2026 · Myo V1 · Revisión v000053**

El objetivo es que una persona pueda modular la apertura de una prótesis de cuatro motores con EMG, con movimientos suaves y reposo estable. La primera pregunta que queda por resolver es cuánto cambia la apertura de la mano cuando cambia la actividad muscular. Hasta ahora se registró la consigna visual y se desconoce el recorrido real de cada intento.

## Para reanudar el proyecto

1. Leer el [balance de V1](MYO_V1.md) para conocer la población, los resultados A–D y los límites de la recuperación.
2. Consultar el [piloto propuesto](PILOTO_VISION.md) antes de modificar la adquisición. El primer entregable es una reproducción en la mano 3D con relojes verificables y motores desconectados.
3. Usar los [antecedentes y las referencias](ANTECEDENTES.md) para justificar el diseño experimental y separar las contribuciones del laboratorio de los resultados propios.
4. Para comprobar este corte sin entrenar, seguir la [guía de reproducción y custodia](REPRODUCCION.md). El piloto de visión sigue siendo una propuesta.

| Línea | Estado de este corte | Siguiente decisión |
|---|---|---|
| Control de cuatro motores | Agent7250 es el comparador de simulación. La campaña PPO E4 cerró sin superar el test reservado. | Conservar modelos y evaluación sellada. Medir por separado seguimiento, reposo, suavidad y saturación. |
| Señales Myo | 27 decisiones humanas. Falta el cierre formal. R2 recuperó 18 tramos sin etiqueta verificada. | Mantener aparte el archivo instrumental y la población de 1.104 intentos de F3. |
| Estimación de apertura | Los datos distinguen parte de la consigna. La postura inicial y la duración dificultan interpretar ese acierto. | Medir el recorrido real en una campaña independiente. |
| Mano 3D | Se recuperaron el [rig de Blender y el laboratorio de seguimiento](https://github.com/Cesarbmm/ProtesisPracticas/blob/4e13a12bb18c9465c0813be5163a60a886b1fa84/docs/MANO_3D.md). El CAD mecánico local S7 se conserva aparte. | Reproducir referencia visual, predicción y estado de planta como señales distintas. |
| Prótesis nueva | Propuesta de ingeniería. | Verificar en banco la relación entre encoder, tendón, articulación y apertura antes de atribuirle fidelidad física al modelo. |

## Cómo llegamos hasta aquí

**De gestos discretos a referencias continuas.** Los antecedentes de la EPN incluyen Deep Q-Learning para una prótesis de mano. Las consignas abrir/cerrar describen el conjunto de tareas y no determinan la naturaleza de la acción del agente. La base continua descrita en el [README de main](https://github.com/Cesarbmm/ProtesisPracticas/blob/6b213ba5c624fffb3f1094585c67d9c8ac43b737/README.md) ya admitía cuatro acciones. Agent7250 añadió una observación de 52 componentes, evaluación de la recompensa, auditoría temporal y métricas por motor. El guante histórico se usó para construir la referencia de entrenamiento. El agente recibía características de EMG y estado mecánico.

**TD3.** En las 50 simulaciones de referencia, Agent7250 obtuvo MAE 0,160336, MSE 0,043045, fracción de saturación 0,392086 y cambio de acción L2 0,321385. Las campañas de 12k, 20k y 50k episodios no mejoraron simultáneamente los criterios. La prueba con Myo real mostró comandos elevados en reposo con la mano desconectada. La evaluación en simulación y la autorización para mover motores son decisiones independientes.

**Control sin guante y referencia emparejada.** Las [etapas de control sin guante](https://github.com/Cesarbmm/ProtesisPracticas/blob/fce32bf1854438814d103cfed298a572bb1ff0d6/EMG_Prosthesis_TD3/matlab_code/workflows/published/README.md) estudiaron calibración, estado, recompensa, planta, reposo y soporte temporal. En la [línea de referencia emparejada](https://github.com/Cesarbmm/ProtesisPracticas/blob/c8e4d3132ea7299d0fadf2f8f19d29c3433539fa/EMG_Prosthesis_TD3/docs/paired_reference/DECISIONES.md), E0 y E0P documentaron la planta y su reproducción. E1–E1D descartaron las variantes evaluadas de guante virtual y calibración bajo sus criterios. E1C ya evaluó desplazamientos de canales en otro conjunto. Un desplazamiento informático favorable no identifica una rotación física.

**Del TD3 exploratorio al PPO.** E2 investigó inversiones y la relación entre referencia y planta. E3A-X conservó saturaciones y retrocesos del pulgar. Limitar la acción en CAP192 eliminó retrocesos M3 en su evaluación, pero el 70,68 % de las acciones quedó en el nuevo límite. E3B introdujo PPO categórico con cuatro cabezas de 15 opciones. E3C–F investigaron contexto temporal, dependencia del participante y adaptación. El [cierre de campaña](https://github.com/Cesarbmm/ProtesisPracticas/blob/c8e4d3132ea7299d0fadf2f8f19d29c3433539fa/docs/paired_reference/FINAL_CAMPAIGN_CLOSURE.md) fijó E4 en 500.000 pasos.

| Test reservado común · 40 episodios y dos personas | MSE |
|---|---:|
| Acción cero | 0,089539 |
| TD3 Agent7250 | 0,038495 |
| PPO E4 | 0,071575 |

E4 eliminó los ciclos y retrocesos M3 medidos, pero su error cuadrático aumentó un 85,93 % frente a TD3. No se vuelve a usar esa prueba para seleccionar modelos. El MSE del cuadro se calculó en una población diferente de las 50 simulaciones iniciales. La [corrida de documentación de un millón de pasos](https://github.com/Cesarbmm/ProtesisPracticas/blob/c8e4d3132ea7299d0fadf2f8f19d29c3433539fa/docs/paired_reference/E4_DOCUMENTATION_1M.md) no sustituye el veredicto.

**Myo.** Se pasó a consignas de recorrido parcial y a un protocolo de adquisición con ocho canales. Según la bitácora del operador, se simplificó la postura hacia pronación con apoyo del antebrazo. Se debe consultar la versión asociada a cada sesión antes de atribuir esa postura a un registro. El [protocolo oficial](https://github.com/Cesarbmm/ProtesisPracticas/blob/b80ba2aec60d93168785c342d1134c0e9b1751bc/docs/data_acquisition/OFFICIAL_MYO_ACQUISITION_PROTOCOL.md) reserva `P0_SEATED_ARMREST` para sesiones nuevas. La [guía de la interfaz](https://github.com/Cesarbmm/ProtesisPracticas/blob/b80ba2aec60d93168785c342d1134c0e9b1751bc/docs/data_acquisition/MYO_GUI_USER_GUIDE.md) describe pausa, conservación del prefijo y reinicio con otro ID. No se presume que esa implementación haya intervenido en la campaña histórica. El [esquema V1](https://github.com/Cesarbmm/ProtesisPracticas/blob/b80ba2aec60d93168785c342d1134c0e9b1751bc/docs/data_acquisition/MYO_CONTINUOUS_DATA_SCHEMA.md) mantiene vacía la apertura medida. La propuesta con cámara tendrá su propio protocolo y datos separados.

**Mano y planta.** El [sandbox](https://github.com/Cesarbmm/ProtesisPracticas/blob/47e3925fb16e462659781117f18a7b88f16f2b81/EMG_Prosthesis_TD3/matlab_code/sandbox_physics/README_SANDBOX.md) separa la visualización de la planta y distingue unidades de encoder y normalizadas. [S4](https://github.com/Cesarbmm/ProtesisPracticas/blob/47e3925fb16e462659781117f18a7b88f16f2b81/EMG_Prosthesis_TD3/matlab_code/sandbox_physics/identification/S4_RESULTADOS.md) no justificó añadir memoria de velocidad. La mediana de mejora fue −0,016 % y el principal error apareció al final del recorrido. Esto apunta a medir esos extremos en cualquier diseño nuevo. Una animación convincente no acredita la geometría real de las transmisiones.

## Mapa de versiones públicas examinadas

Estos identificadores fijan las referencias consultadas antes del respaldo de diciembre. No describen el estado de las copias locales. Un nuevo respaldo se identifica mediante el SHA remoto que devuelva Git después de publicar cada rama.

| Rama | Commit observado | Contenido |
|---|---|---|
| `main` | [`6b213ba5c`](https://github.com/Cesarbmm/ProtesisPracticas/commit/6b213ba5c624fffb3f1094585c67d9c8ac43b737) | Referencia publicada de TD3. |
| `benchmark-motor2-diagnostic` | [`bedc3e2bb`](https://github.com/Cesarbmm/ProtesisPracticas/commit/bedc3e2bb343e3350bb02ca90d6c6e247d706930) | Diagnóstico del motor 2. |
| `experimentacion/myo` | [`009f134a2`](https://github.com/Cesarbmm/ProtesisPracticas/commit/009f134a24b12997a1398a1c73c8bfbabcbfceb6) | Experimentación histórica de Myo. |
| `experiment/no-glove-intent-control` | [`fce32bf18`](https://github.com/Cesarbmm/ProtesisPracticas/commit/fce32bf1854438814d103cfed298a572bb1ff0d6) | Control sin guante y auditoría de intención. |
| `experiment/no-glove-paired-reference-td3` | [`c08b784bf`](https://github.com/Cesarbmm/ProtesisPracticas/commit/c08b784bf4759c70a9bc2d10f0b44f638a61526a) | Fuente reproducible de la planta de simulación. |
| `experiment/no-glove-paired-reference-e3f` | [`6998cf6fe`](https://github.com/Cesarbmm/ProtesisPracticas/commit/6998cf6fe145c0b9f35f52355d3d9eae4478643a) | Auditoría de referencias y viabilidad de control. |
| `experiment/no-glove-paired-reference-final` | [`c8e4d3132`](https://github.com/Cesarbmm/ProtesisPracticas/commit/c8e4d3132ea7299d0fadf2f8f19d29c3433539fa) | Campaña PPO y cierre del test reservado. |
| `experiment/physical-plant-sandbox` | [`47e3925fb`](https://github.com/Cesarbmm/ProtesisPracticas/commit/47e3925fb16e462659781117f18a7b88f16f2b81) | Visor cinemático y estudio S4. |
| `experiment/myo-continuous-calibration-dataset` | [`b80ba2aec`](https://github.com/Cesarbmm/ProtesisPracticas/commit/b80ba2aec60d93168785c342d1134c0e9b1751bc) | Adquisición Myo y documentación del protocolo. |

### Ramas de continuidad

* [Myo V1](https://github.com/Cesarbmm/ProtesisPracticas/tree/experiment/myo-continuous-calibration-dataset) conserva el código, planes y resultados agregados. El enlace permanente de cualquier corte se obtiene en GitHub pulsando la tecla `y` al visualizar el documento o consultando el SHA con `git ls-remote --heads origin refs/heads/experiment/myo-continuous-calibration-dataset`.
* [Mano 3D](https://github.com/Cesarbmm/ProtesisPracticas/tree/experiment/hand-3d) se creó desde `b80ba2ae` con las adiciones gráficas y ópticas en [4e13a12b](https://github.com/Cesarbmm/ProtesisPracticas/commit/4e13a12bb18c9465c0813be5163a60a886b1fa84). Se mantiene independiente del sandbox y de los cambios científicos de esta rama.

## Reglas para futuras actualizaciones

Añadir una fila de bitácora por campaña. Conservar los resultados negativos, el compromiso de prueba y las causas de exclusión. Vincular el programa, el resultado agregado y las instrucciones de reproducción. Reservar las claves de participantes, señales, vídeos, trazas y anotaciones para el almacenamiento privado del proyecto.

| Corte | Datos y código | Evidencia | Decisión |
|---|---|---|---|
| 2026-12-26 | F3/F4 congelados, revisión v53, `run_20261226_201937` | [Agregados y contrastes](MYO_V1.md) | Probar una referencia visual validada y la sincronización antes de ampliar la adquisición. |
