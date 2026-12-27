# Piloto propuesto · Myo, cámara y mano virtual

[Índice](README.md) · Propuesta prospectiva · Sin ejecución ni autorización de motores

**Pregunta primaria.** Partiendo de la misma posición, ¿el historial reciente de los ocho canales EMG mejora la predicción del cambio de apertura observado en una sesión posterior frente a conocer únicamente la posición de partida y el tiempo?

El primer hito es una reproducción local con un eje de apertura y una escala de tiempo verificable. Se propone una línea multimodal separada. El [protocolo histórico](https://github.com/Cesarbmm/ProtesisPracticas/blob/b80ba2aec60d93168785c342d1134c0e9b1751bc/docs/data_acquisition/RESEARCH_RATIONALE.md) excluía cámara y medida de apertura. Este diseño requiere un alcance nuevo y registros propios. No se modifican sesiones históricas, su consentimiento, la interfaz V2 ni los resultados v53.

## 1. Antes de recoger datos de una cohorte

**Prueba sin participantes.** Localizar el laboratorio de seguimiento, los recursos originales de la mano y su versión. Leer una trayectoria sintética que incluya reposo, apertura, parada intermedia, cierre y dato ausente. Comprobar que el visor reproduce los extremos correctos, declara las unidades, conserva los huecos y no envía comandos a hardware. Una prueba sintética verifica el software y se archiva aparte de cualquier evidencia experimental.

**Referencia óptica.** Para un primer gesto definido de apertura entre pulgar e índice, proponer como indicador la distancia entre puntas 4 y 8 dividida por el ancho palmar entre 5 y 17, en un mismo sistema de coordenadas. Validar el indicador con separaciones conocidas, usando posiciones y repeticiones distintas para calibrar y verificar. Si se usan coordenadas de imagen, compensar la relación de aspecto y estudiar el efecto de la perspectiva. Registrar sesgo, error mediano, percentil 95 del error absoluto, repetibilidad y cobertura por postura. No convertirlo a milímetros sin una calibración métrica comprobada. Si falla con oclusión, señalar dato ausente. El indicador representa pinza pulgar–índice. Para el cierre global, estudiar aparte la flexión agregada de los dedos largos y validar esa definición con referencias independientes.

**Tiempo.** Registrar el instante de captura o su mejor estimador, llegada al proceso, inferencia y presentación. Conservar el tiempo de origen reconstruido del Myo y la llegada de cada lote. Usar un reloj monotónico común cuando sea posible. Introducir eventos externos repetidos al principio, en medio y al final. Una posibilidad es un marcador visible unido al brazalete y un movimiento breve del antebrazo observado por vídeo e IMU fuera de los ensayos. Esta referencia contrasta vídeo e IMU. Solo sirve para el EMG si se comprueba por separado la relación temporal IMU–EMG. Si no se demuestra, declarar la incertidumbre pendiente y usar una referencia instrumental con registro común. Evitar sincronizar por el máximo de correlación de músculo y movimiento, que también contiene latencia fisiológica.

Estimar desplazamiento y deriva con una parte de los eventos y evaluar residuos en eventos reservados. Informar pérdidas de cuadros, saltos, latencia mediana y P95. Guardar índices originales además del tiempo alineado. Si el desfase no está acotado, detener la interpretación temporal y continuar con la depuración de instrumentación.

**Criterio de avance.** Antes de abrir el conjunto de evaluación, especificar el recorrido mínimo relevante, el horizonte de predicción y el máximo error tolerable para esa tarea. Como criterio técnico inicial propuesto, exigir error óptico P95 menor que la mitad del menor recorrido relevante, residuo temporal P95 inferior a un cuarto del horizonte y al menos 95 % de cuadros válidos por condición. Para un horizonte de 200 ms, el segundo límite sería 50 ms. Estos valores son propuestas de ingeniería que requieren justificación previa. No equivalen a límites clínicos ni de seguridad. Publicar también los fallos y la cobertura de cada etapa.

## 2. Desacoplar postura, dirección y recorrido

Ejemplo de diseño para decidir con el laboratorio antes de captar participantes. Todos los porcentajes de esta tabla son objetivos del protocolo relativos al rango individual calibrado. El movimiento observado se almacena por separado.

| Inicio | Recorrido solicitado | Objetivo al cerrar | Objetivo al abrir |
|---:|---:|---:|---:|
| 40 % | 15 puntos | 25 % | 55 % |
| 40 % | 30 puntos | 10 % | 70 % |
| 60 % | 15 puntos | 45 % | 75 % |
| 60 % | 30 puntos | 30 % | 90 % |

- Cruzar cada fila con ambas direcciones y dos duraciones, por ejemplo 1 y 2 s. Se obtienen 16 condiciones activas. Repetir dos veces da 32 intentos activos para una prueba de factibilidad. Añadir por separado dos mantenimientos por postura inicial y cuatro ensayos de preparación sin ejecución. Ajustar descansos y factibilidad con el laboratorio antes de fijar el protocolo.
- Seleccionar aleatoriamente la dirección y revelarla después de PREPARE. Equilibrar orden y condiciones. Registrar solicitud, ejecución y motivo de excepción. Si la persona se desvía, conservar la trayectoria observada y la consigna original.
- Recorrido y duración se asignan independientemente. La velocidad media resulta de dividir recorrido por duración. No se tratan las tres magnitudes como factores independientes.
- Reservar una sesión completa posterior para evaluar transferencia. Las 32 acciones ilustran un piloto técnico. La cantidad de personas del estudio debe decidirse usando variabilidad entre personas y el efecto mínimo relevante.
- Mantener aprobación y consentimiento de la nueva campaña según el procedimiento del laboratorio. Separar identidades, claves y registros de vídeo. Usar solo la mano y los datos necesarios. Establecer conservación, acceso y borrado autorizado antes de reclutar.

## 3. Experimento primario y comparaciones

Definir una referencia validada `a(t)` con rango individual de 0 a 1 y sentido creciente al abrir. Fijar por adelantado un horizonte `h`. El resultado principal propuesto es `Δa = a(t+h) − a(t)`. La ventana predictora se cierra en `t`. Usar solo muestras disponibles entonces. Evitar filtros centrados que incorporen el futuro. Documentar latencia de adquisición y procesamiento.

| Modelo | Entradas permitidas | Qué comprueba |
|---|---|---|
| Persistencia | Predice cambio cero | Si la inmovilidad explica gran parte del desempeño |
| Postura y tiempo | Apertura inicial observada y tiempo transcurrido | Cuánto permite predecir el protocolo |
| Postura, tiempo y EMG | Las mismas entradas más ocho canales causales | Valor incremental de EMG frente al control principal |
| Solo EMG | Ventanas causales de los ocho canales | Funcionamiento sin cámara en inferencia |
| Variante personalizada | Solo calibración anterior permitida | Coste y estabilidad al cambiar de sesión |

Empezar con una regresión Ridge de coste bajo. Separar sesiones, personas e intentos antes de crear ventanas o estimar escalas y filtros. Ninguna ventana del intento de prueba entra en entrenamiento. El modelo con postura observada depende de una señal auxiliar. No se presenta como un controlador autónomo basado exclusivamente en EMG.

Medir MAE de Δa como fracción del rango, diferencia emparejada de MAE por persona frente a postura y tiempo, y su incertidumbre por remuestreo de personas. Añadir MAE en movimiento y mantenimiento por separado, falsas activaciones en reposo, cobertura, retraso y error por sentido. Reservar posturas intermedias con ambas direcciones. Usar PREPARE como control negativo para la dirección futura. Si predice por encima de lo esperado de forma persistente, investigar anticipación, orden y fugas antes de interpretar intención.

Fijar antes de la evaluación el margen de mejora relevante teniendo en cuenta el error de la cámara. Si el intervalo de la mejora incluye cero o la mejora queda dentro del error instrumental relevante, conservar la conclusión como inconclusa. No elegir la mejor ventana del conjunto reservado. Comparar 0, 2 y 4 repeticiones por condición en una fase de calibración separada solo cuando haya datos suficientes.

## 4. Recolocación y mano 3D

Después de verificar la referencia, comparar bloques emparejados con pausa equivalente. Incluir repetición sin retirar el Myo, retirada y recolocación en la misma marca y cambio angular documentado. Contrabalancear el orden, registrar lado, brazo, altura axial, orientación del pod de referencia, ajuste, contacto, postura y tiempo. Comparar índices originales y una corrección fijada en calibración. Medir el cambio en MAE de apertura en la prueba reservada. La permutación informática de V1 permanece como control de sensibilidad.

El visor debe poder alternar entre trayectoria observada, predicción EMG y estado de planta. Un único escalar puede animar una sinergia definida para demostración. Los cuatro objetivos independientes requieren indicadores y calibraciones por dedo, incluidos el acoplamiento anular–meñique y la oposición del pulgar. El control de la nueva prótesis requiere además identificar su mecanismo. Separar en todos los ensayos el error del estimador del error del controlador.

**Salida de esta fase.** Reproducción determinista, informe de calidad de reloj y referencia, diagrama de exclusiones y decisión motivada de continuar o corregir la medición. Las pruebas con participantes y la actuación física pertenecen a etapas posteriores.
