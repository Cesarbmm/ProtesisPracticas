# Myo V1 · Qué pudimos recuperar y qué aprendimos

[Índice del proyecto](README.md) · Corte v000053 · 26 de diciembre de 2026 · Análisis exploratorio

## Dos poblaciones con funciones diferentes

La revisión de 27 anclas preguntó **dónde hay actividad delimitable** en una selección intencional de casos. Los modelos A–D preguntaron **qué instrucción puede distinguirse** en 1.104 intentos históricos. Ninguno de los 18 recortes de la revisión se añadió a esos modelos. En ambas poblaciones faltó una medida independiente de cuánto se movió la mano.

### R1-H y R2

| Medida | v40 | v53 |
|---|---:|---:|
| Anclas con decisión | 19 | 27 |
| Confirmadas / rechazadas / inciertas | 12 / 4 / 3 | 17 / 7 / 3 |
| Archivos con recorte | 10 | 15 |
| Tramos derivados | 13 | 18 |
| Filas originales únicas | 9.471 | 12.054 |
| Tiempo nominal a 200 Hz | 47,355 s | 60,270 s |
| Etiquetas nuevas verificadas | 0 | 0 |

**Estado de revisión.** En v53 las 27 anclas tenían decisión vigente. Ninguna tenía cierre explícito o adjudicación. El visor mantiene `HUMAN_REVIEW_PARTIAL`. Para el cierre formal el revisor conserva las anotaciones, justifica y cierra cada ancla, consulta las discrepancias calculadas y adjudica las que correspondan. Las relaciones de división y fusión comparan intervalos de diferente escala y no cuentan errores fisiológicos independientes. La exposición a propuestas limita cualquier afirmación de revisión ciega. Para repetibilidad se prevé un revisor independiente o una segunda lectura ciega de seis casos tras al menos siete días, conservada aparte.

**Recuperación instrumental.** Se intersectaron confirmación humana, propuesta positiva congelada y elevación local sostenida, dentro del archivo ancla y durante al menos 60 filas contiguas. En bloques de 20 filas se exigieron tres canales durante tres bloques sucesivos, con desviación al menos doble de su referencia P20 y al menos una cuenta adicional. Los canales elegibles podían cambiar entre bloques. La regla favorece aumentos marcados y puede fragmentar una activación. Las anotaciones respaldan el intervalo padre y los extremos derivados siguen siendo provisionales. El umbral más estricto cubre 10.918 filas. Ocho recortes contienen al menos una muestra en un extremo del conversor.

| Estrato del piloto | Confirmadas | Rechazadas | Inciertas | Archivos exportados |
|---|---:|---:|---:|---:|
| Control | 3 | 4 | 2 | 3 |
| Sin RELEASE | 9 | 0 | 0 | 8 |
| Anteriores al estímulo | 5 | 3 | 1 | 4 |

Se añadieron 2.583 filas desde v40, equivalentes a 12,915 s nominales. El total de 3.028 filas en cuatro archivos ausentes de F3 equivale a 15,14 s. Once de los 15 archivos sí figuraban en F3. La intersección con MOVE completo de F3 es de 2.231 filas. Hay 6.965 filas en la máscara B y 3.483 en C. Las referencias se superponen. El recuento único usa archivo y fila de origen. Los tramos sin correspondencia independiente conservan su orden interno sin concatenarse. Ningún desplazamiento de reloj se estimó buscando aumentar el acuerdo con una instrucción.

**Límite interpretativo.** El piloto no estima la calidad de la campaña completa. Se puede encontrar una descarga sin atribuirle dirección o nivel. Una ausencia de contraste sostenido es compatible con reposo, actividad tónica o señal débil. Atribuirla a mal contacto requeriría observaciones adicionales.

## Experimentos A–D

**Diseño.** Doce personas, 23 capturas completas, 48 intentos por captura y 138 por combinación de dos direcciones y cuatro recorridos instruidos. Cada captura tiene tres bloques y dos repeticiones por combinación y bloque. Regresión logística L2 con C=1 y escalado ajustado al entrenamiento. El estudio reutilizó predicciones congeladas de F3 cuando procedía. No se añadieron predicciones como ensayos. El plan se redactó después de conocer F3, F4 y v40.

**Lectura de las cifras.** La exactitud equilibrada (BA) promedia las tasas de acierto por clase y después da el mismo peso a cada persona. Una predicción constante obtiene 50 % en dirección y 25 % en cuatro niveles. LOSO deja fuera a una persona completa. BLOCK reserva un bloque de la misma captura. Este último diseño puede usar bloques posteriores en entrenamiento. No representa necesariamente un estreno en otro día.

### A · ¿Cuánto ayuda conocer a la persona?

| Primer medio segundo · 1.104 intentos | LOSO | BLOCK | Diferencia en puntos [IC 95 %] | p ajustada |
|---|---:|---:|---:|---:|
| Dirección | 54,6 % | 68,2 % | +13,6 [7,1 a 20,0] | 0,0342 |
| Nivel de apertura | 30,2 % | 27,7 % | −2,5 [−6,8 a 1,7] | 1,0000 |
| Nivel de cierre | 26,3 % | 30,3 % | +4,1 [−1,7 a 10,7] | 1,0000 |

Diez de doce personas mejoraron en dirección en ese contraste. Al combinar los dos medios segundos en la población completa, el cambio se redujo a +2,5 puntos [−5,2 a 10,6], de 69,6 % a 72,1 %. La ventaja depende de la ventana y del diseño.

| Dirección · bloque 3 reservado | Sin ejemplos personales | 1 repetición por condición | 2 | 3 | 4 |
|---|---:|---:|---:|---:|---:|
| BA | 48,9 % | 43,2 % | 49,8 % | 58,5 % | 67,1 % |

En los nueve pares principales de capturas, entrenar con la captura anterior completa alcanzó 69,9 % frente a 57,2 % entre personas en la misma prueba posterior. Mejoraron siete de nueve. La ventaja descriptiva fue de 12,7 puntos [1,4 a 22,7]. La curva de 1 a 6 repeticiones fue irregular. No se fijó una dosis universal de calibración.

### B · ¿Qué sabemos antes de la fase de movimiento?

Para abrir se empezaba con la mano cerrada y para cerrar se empezaba con la mano abierta. Esta dependencia hace posible acertar la dirección a partir de la preparación. Otros factores de la preparación también pueden influir. M0 y M1 son 0–500 y 500–1.000 ms de MOVE. P es el **primer** medio segundo de PREPARE. Cuatro intentos carecían de C1 utilizable en P y se excluyeron de todos los modelos emparejados. Los 1.100 restantes incluyen 548 aperturas y 552 cierres.

| Ventana · LOSO emparejado | Dirección | Nivel al abrir | Nivel al cerrar |
|---|---:|---:|---:|
| P | 78,3 % | 24,9 % | 26,9 % |
| M0 | 54,9 % | 29,6 % | 26,3 % |
| M1 | 63,2 % | 29,4 % | 30,4 % |
| M0 + M1 | 69,3 % | 30,3 % | 31,5 % |
| P + M0 + M1 | 84,8 % | 32,5 % | 32,6 % |
| Cambios de log RMS respecto a P | 86,0 % | 35,2 % | 28,9 % |

Añadir MOVE a P mejoró la BA en 6,4 puntos para dirección, 7,6 para nivel al abrir y 5,8 para nivel al cerrar. Las p ajustadas fueron 0,0078, 0,0044 y 0,0439. Se calculan las diferencias antes del redondeo. Los cambios desde P conservan información del estado inicial. El resultado secundario personal de M1 fue 38,1 % al abrir y 33,2 % al cerrar. Un 38,1 % de clasificación tampoco equivale a un porcentaje de error físico.

La duración programada variaba de 1 a 4 s junto con el recorrido instruido. Las ventanas fijas evitan dar al clasificador el largo total, pero el protocolo aún relaciona duración y recorrido. Al excluir el nivel más corto, la sensibilidad de cierre dejó de ser concluyente según el informe. Este análisis fue posterior al plan.

### C · ¿Conviene eliminar los canales de menor amplitud?

| LOSO | Dirección | Nivel al abrir | Nivel al cerrar |
|---|---:|---:|---:|
| RMS global M0 | 53,6 % | 29,1 % | 24,7 % |
| RMS de ocho canales M0 | 54,0 % | 31,9 % | 29,2 % |
| Log RMS centrado M0 | 56,3 % | 29,0 % | 25,7 % |
| Log RMS de ocho canales M0 y M1 | 69,0 % | 34,6 % | 31,4 % |
| Solo C2–C4 en ambas ventanas | 66,6 % | 35,3 % | 33,2 % |
| C1 y C5–C8 en ambas ventanas | 62,8 % | 31,5 % | 32,1 % |

Ninguna de las tres comparaciones principales de perfil centrado frente a RMS global superó Holm. Tampoco lo hizo ninguna de las 30 pruebas de retirar canales o grupos (p ajustada mínima 0,2783). Las diferencias observadas admiten incertidumbre. Conservar los ocho canales para el siguiente estudio.

### D · ¿Qué sabemos de la colocación?

En las 23 capturas completas el máximo mediano de RMS inicial correspondió a C3 en 12, a C4 en ocho y a C2 en tres. Solo cuatro de nueve pares conservaron el mismo máximo. La similitud coseno media fue 0,970 entre bloques, 0,963 entre capturas propias y 0,914 entre personas. El informe sitúa las 31 capturas inventariadas en P1. No consta una segunda colocación controlada.

Permutar el orden de canales en la prueba posterior llevó la BA de dirección de 69,9 % al rango 44,0–55,3 %. Esta prueba de sensibilidad altera los índices por software. Medir una recolocación real requiere registrar el brazalete, el brazo y el contacto y comparar con una repetición sin retirarlo.

## Reproducción y alcance de las comprobaciones

- El directorio de trabajo dentro del repositorio es `EMG_Prosthesis_TD3/matlab_code`. La ejecución de referencia es `results/myo_v1_recovery/run_20261226_201937`. El visor corresponde a `run_20261217_231101` y el corte v40 a `run_20261226_001654`. Son rutas locales, no enlaces de descarga.
- En `analysis/retrospective_segmentation`, el punto de entrada `run_myo_r2.py` requiere las dependencias locales de recuperación, análisis espacial y gráficos, además de las entradas históricas y del estado congelado v53. Ejecutar únicamente con los insumos privados disponibles y sin `-O`. Leer primero las validaciones conservadas.
- Según el informe de ejecución local, se verificaron 80 MAT, 774 particiones y 1.392 métricas individuales desde las predicciones. La comprobación de continuidad se limitó a los tres CSV y la inspección del programa. Se recompusieron 550 diferencias medias y las 39 pruebas por cambios de signo con ajuste de Holm. No se reconstruyeron los datos crudos ni se validó de nuevo cada partición.
- Los intervalos del informe son descriptivos, obtenidos con 5.000 remuestreos por persona y semilla 7250. Las pruebas bilaterales por cambio de signo suponen simetría de las diferencias. Se ajustaron familias de nueve y 30 pruebas. El solapamiento del entrenamiento LOSO limita la inferencia. Se conservaron los resultados nulos.
- [BA agregada por diseño](v53/ba_agregada.csv) y [contrastes de las dos familias](v53/contrastes.csv) permiten revisar las cifras. El [verificador](v53/verificar_v53.py) lee únicamente los tres CSV locales y contrasta sus agregados con estas tablas. No reemplaza la auditoría original.

```powershell
# Desde la raíz del repositorio, con Python 3.9 o posterior
python -B docs/investigacion/v53/verificar_v53.py "EMG_Prosthesis_TD3/matlab_code/results/myo_v1_recovery/run_20261226_201937"
```

**Decisión.** Conservar la población histórica congelada. Plantear una medición sincronizada en una campaña separada antes de decidir cambios de controlador.
