# Validación Top 15 de Lotto Activo y RD Internacional

Protocolo fijado el 21 de noviembre de 2026 en Caracas. El tramo prospectivo incluye **30 fechas consecutivas, del 22 de noviembre al 21 de diciembre de 2026**, ambos inclusive. La ventana primaria es la primera hora de cada juego, Lotto Activo a las **08:00** y RD Internacional a las **08:30**. Todos los turnos forman una ventana secundaria descriptiva.

## Qué se mide y cuándo

- Un acierto exige que el ganador aparezca entre los primeros quince de un ranking completo y distinto de 38 códigos. `0` y `00` cuentan por separado. Se exige concordancia entre bitácora e historial y se excluyen filas anuladas, suspendidas o tardías. El informe lleva cobertura de resultados y pronósticos sobre todos los turnos previstos.
- Para Lotto Activo se mide el ranking publicado con versión y marca de tiempo anteriores al sorteo. Como comparación matinal se mide ag12 antes de la capa de fecha, en los mismos sorteos en los que el principal fue ag12 con capas. La comparación se construye desde el vector guardado antes del sorteo. Para RD se mide B1 con la última actualización anterior a las 08:30 y con versión del servicio. Su referencia matinal elige los 15 códigos más frecuentes en los 90 resultados de las 08:30 de fechas anteriores, con desempate por orden del tablero.
- Las referencias absolutas son el azar uniforme, **15/38**, y el equilibrio de **50 %** para un Top 15 plano con pago bruto de 30×. A los 30 días, cada prueba binomial matinal unilateral usa 0,025 al mirar las dos loterías. Primero se evalúa la ventaja frente al azar. Para hablar de evidencia de rentabilidad plana se exige además superar el umbral de equilibrio a 0,025 en esa lotería. Con menos de 27 mañanas evaluables por juego, la conclusión confirmatoria de ese juego queda pendiente por cobertura. Se informan los intervalos y recuentos aunque falten sorteos. Las diferencias pareadas entre candidatos se expresan con aciertos recuperados y expulsados e intervalo por bloques de tres jornadas.
- Se hace una lectura formal tras anotarse los resultados del 21 de diciembre. Un cambio de versión se informa con sus denominadores y limita la interpretación como una sola versión. Un faltante conserva su lugar en cobertura. Una tasa simulada o proyectada no mide los boletos reales.

## Línea histórica y proyección

Evaluación del 24 de octubre al 21 de noviembre a las 16:47, hora de Caracas. Usa pronósticos registrados antes del sorteo. Los resultados ya se conocían al redactar este protocolo, por lo que esta lectura constituye una evaluación retrospectiva fuera del tiempo de predicción. La prueba original del proyecto en períodos separados de entrenamiento se conserva como antecedente y corresponde a versiones anteriores. [Prueba ciega histórica original](../../herramientas/resultados/hilo7_prueba_ciega.md)

| Lotería | General | Primera hora | Proyección por 30 mañanas si se repite la tasa |
|---|---:|---:|---:|
| Lotto Activo | 193/345 · 55,9 % | 18/29 · 62,1 % | 18,6 aciertos, intervalo condicional de 13 a 24 |
| RD Internacional | 191/345 · 55,4 % | 20/29 · 69,0 % | 20,7 aciertos, intervalo condicional de 16 a 25 |

Los intervalos de proyección son binomiales con la tasa fija e independencia entre mañanas. La incertidumbre de la tasa amplía los resultados posibles. En Lotto Activo quitar la capa de fecha dio **19/29** frente a **18/29**. En RD la frecuencia de 90 mañanas dio **12/29** frente a **20/29** de B1. A partir del 22, el servidor conserva las listas con su hora y versión durante el flujo normal de cada sorteo.

## Reproducción

La [herramienta de evaluación](../../herramientas/prueba_top15.py) crea una copia de solo lectura con SHA-256 y marca de captura. El modo prospectivo descarta los rankings sin sello y sin versión y omite los contrastes hasta el cierre. Los archivos privados del volumen permanecen en la copia de trabajo.

```powershell
python herramientas/prueba_top15.py capturar RUTA_DE_NUEVA_CAPTURA
python herramientas/prueba_top15.py historica RUTA_DE_NUEVA_CAPTURA
python herramientas/prueba_top15.py prospectiva RUTA_DE_NUEVA_CAPTURA
```
