# Calibración de articulaciones

Se evaluaron 90 rotaciones de ±5° en los tres ejes locales de los 15 huesos digitales,
siempre desde la postura importada. El plano anatómico se fijó con la raíz y las
articulaciones proximales. La vista dorsal mostró las uñas y confirmó el signo de
la normal palmar. La muñeca quedó fija.

| Hueso | Punta hacia palma con Z −5°, mm | Punta hacia palma con Z +5°, mm |
| --- | ---: | ---: |
| `thumb_01_r` | +6.030 | -6.427 |
| `thumb_02_r` | +4.629 | -4.876 |
| `thumb_03_r` | +2.011 | -2.125 |
| `index_01_r` | +5.735 | -5.980 |
| `index_02_r` | +3.595 | -3.784 |
| `index_03_r` | +1.843 | -1.948 |
| `middle_01_r` | +6.708 | -6.974 |
| `middle_02_r` | +3.983 | -4.159 |
| `middle_03_r` | +1.890 | -1.974 |
| `ring_01_r` | +6.375 | -6.618 |
| `ring_02_r` | +3.952 | -4.123 |
| `ring_03_r` | +2.018 | -2.110 |
| `pinky_01_r` | +4.274 | -4.473 |
| `pinky_02_r` | +2.592 | -2.730 |
| `pinky_03_r` | +1.459 | -1.535 |

- **Flexión y extensión.** Los cuatro dedos largos flexionan con Z negativa y
  extienden con Z positiva. Los tres huesos de cada cadena corresponden a MCP,
  PIP y DIP. Los pequeños ajustes en X de las articulaciones MCP corrigen su
  orientación lateral en el cierre.
- **Pulgar.** Las tres articulaciones CMC, MCP e IP contribuyen con flexión local
  Z negativa. En el CMC, +5° en X movieron la punta 6,22 mm hacia el lado cubital.
  La oposición combina aducción local X positiva, flexión Z negativa y un pequeño
  ajuste en Y. La apertura invierte esos componentes y deja el pulgar abducido.
- **Aislamiento de las pruebas.** El máximo desplazamiento detectado en los
  marcadores de punta de otros dedos fue de 0.000000 mm. Los vértices cercanos
  a las comisuras sí pueden moverse con un dedo vecino por sus pesos compartidos.

Los resultados completos por eje están en joint_probes.json (archivo generado localmente, `joint_probes.json`).
Renders de diagnóstico (archivo generado localmente, `joint_views`) muestran ambos signos de Z en cada
articulación y ambos signos de X, Y y Z en el pulgar.
Los [límites locales XYZ](../config/joint_limits.json) son el intervalo validado
para este recorrido. Las restricciones se aplican sobre la copia de trabajo.
