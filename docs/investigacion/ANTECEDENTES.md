# Qué puede aportar un estudio de la EPN

[Índice](README.md) · Lectura dirigida de antecedentes · Diciembre de 2026

**Pregunta de investigación propuesta.** ¿Qué error adicional introduce una recolocación física del Myo en la estimación de apertura y cuánto se recupera con una calibración breve cuando la postura inicial ya no revela la dirección?

Esta pregunta es una hipótesis para un estudio prospectivo. La revisión siguiente establece antecedentes cercanos y criterios de contraste. La originalidad debe comprobarse con una búsqueda bibliográfica sistemática antes de presentar una publicación.

## Qué comparar con la literatura

| Trabajo | Qué evaluó | Cómo utilizarlo |
|---|---|---|
| [Barona López et al., Sensors, 2020](https://doi.org/10.3390/s20216327) | Clasificación y reconocimiento de gestos con Myo, conjunto de 612 usuarios, giros simulados por permutación. Usaron el gesto waveOut para localizar el canal de mayor energía. | Replicar una corrección energética como comparador y estudiar su efecto tras recolocación física documentada. Medir error de trayectoria, además de acierto de gestos. |
| [Vásconez et al., Sensors, 2022](https://doi.org/10.3390/s22249613) | Reconocimiento de gestos estáticos y dinámicos mediante EMG, IMU y redes Q. | Separar la contribución de postura de la actividad muscular. Usar IMU como control o señal auxiliar en un experimento identificado. |
| [Ayala-Tipan et al., DATA, 2026, pp. 86–97](https://doi.org/10.5220/0015061200004091) | TD3 para una mano impresa en 3D. Emplearon datos de 12 personas y una referencia de guante en simulación. También probaron actuación física. Describieron problemas de ruido y variación de electrodos. | Es el antecedente más directo para el controlador. Mantener por separado el error al estimar la referencia, el error de seguimiento y los eventos indeseados. No equiparar su ensayo físico al estado de Agent7250 en este repositorio. |
| [Salter et al., emg2pose, NeurIPS 2024](https://proceedings.neurips.cc/paper_files/paper/2024/hash/64f8884f6ba3d9ace5bb647c4f917896-Abstract-Datasets_and_Benchmarks_Track.html) | Datos sincronizados de 193 personas con EMG de muñeca de 16 canales y captura multicámara. Separan participantes, colocaciones y tareas. | Justifica reservar sesiones y colocaciones. El contexto local permite estudiar qué puede medirse con ocho canales y una cámara de bajo coste. Los errores y sensores no son intercambiables. |
| [Estimación continua con Kalman, 2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC11093877/) | Estimación multidimensional de ángulos a partir de sEMG sobre NinaPro DB8. | Considerar un comparador temporal ligero una vez validada la referencia, además de una regresión causal. |

## Continuidad institucional

En el repositorio institucional de la EPN constan trabajos de titulación que conviene diferenciar de artículos de revista o congreso.

- [Araque Guasgua, 2024](https://bibdigital.epn.edu.ec/handle/15000/25882). Agente basado en Deep Q-Learning para operar un prototipo de mano.
- [Saavedra García, 2025](https://bibdigital.epn.edu.ec/handle/15000/26803). Simulador dinámico con MATLAB y Autodesk Inventor. Proporciona un antecedente para definir qué pruebas debe superar una nueva mano virtual.
- [Guaman Cacuango, 2026](https://bibdigital.epn.edu.ec/handle/15000/27852). DDPG aplicado a una prótesis mioeléctrica de cuatro grados de libertad.

## Decisiones para una publicación

1. **Resultado retrospectivo defendible.** Informar el acierto de dirección durante PREPARE y el incremento al añadir MOVE. Identificar las limitaciones por postura inicial y duración. Preservar los nueve contrastes planificados y los resultados negativos.
2. **Validación prospectiva.** Definir el indicador de apertura y demostrar su repetibilidad frente a referencias conocidas. Verificar la sincronización antes de recoger una cohorte. Comparar con y sin retirada del brazalete, en una sesión reservada y con la misma postura inicial para ambas direcciones.
3. **Una pregunta primaria por estudio.** Si el objetivo principal es validar el valor añadido del EMG, la recolocación será un análisis secundario. Para convertir la recolocación en resultado primario, fijar después del piloto y antes de nuevas mediciones la diferencia de error que se desea detectar y la potencia necesaria. Separar toda selección de la evaluación final.
4. **Criterio de comparación.** Una BA de gestos, un MAE de movimiento y un MSE de seguimiento de motor se calculan sobre variables diferentes. Las comparaciones entre métodos deben usar las mismas señales, referencias, exclusiones y particiones. Una prueba con mano intacta no demuestra eficacia en usuarios de prótesis.
5. **Material para reproducibilidad.** Publicar código autorizado, esquema de adquisición, generador sintético, configuración, métricas agregadas y reglas de análisis. Registrar versiones, fallos y faltantes. Gestionar por separado acceso y consentimiento para vídeo, señales y datos humanos.

La [documentación oficial de Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker/python) describe 21 puntos y el tratamiento de marcas temporales. Una detección no certifica precisión métrica. El ensayo debe cuantificar oclusiones, pérdidas y latencia.

**Título de trabajo.** Estimación de apertura de mano con ocho canales EMG ante recolocación del brazalete y calibración breve. Usar esta formulación solo cuando exista un experimento físico que la respalde.
