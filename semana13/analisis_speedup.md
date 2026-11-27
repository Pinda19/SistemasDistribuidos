# Análisis de speedup — RepoSync

## 1. Resultados

Se contaron 348.513 primos en [2, 5.000.000), con 40 trozos y una corrida por configuración. Las cuatro pruebas devolvieron `ok=True`. Se calculó S(p)=T(1)/T(p), E(p)=S(p)/p y la fracción efectiva Karp-Flatt.

| Workers | T(p) s | S(p) | E(p) | Karp-Flatt |
|---:|---:|---:|---:|---:|
| 1 | 75,975 | 1,00 | 1,00 | — |
| 2 | 40,209 | 1,89 | 0,94 | 0,058 |
| 3 | 41,844 | 1,82 | 0,61 | 0,326 |
| 4 | 30,814 | 2,47 | 0,62 | 0,207 |

[Gráfico medido](mediciones/speedup.svg). Cuatro workers redujeron el tiempo un 59,44 % respecto a uno; dos tuvieron la mejor eficiencia entre las configuraciones paralelas.

## 2. ¿Por qué el speedup no es lineal?

- **Coordinación y comunicación:** el master publica 40 tareas JSON con confirmaciones y reúne 40 resultados mediante RabbitMQ. Es trabajo adicional al cálculo. Con un worker, el tiempo total fue 75,975 s frente a 75,73 s de cómputo acumulado. La diferencia evidencia tiempo fuera del cálculo, aunque no aísla el costo de red. Karp-Flatt aumenta de 0,058 a 0,326 entre dos y tres workers; la fracción efectiva no representa exclusivamente código serial.
- **Recursos compartidos:** con tres workers el total subió de 40,209 a 41,844 s (4,07 %), y con cuatro bajó a 30,814 s. El tiempo ocupado acumulado fue 78,62 s con dos, 122,63 s con tres y 118,26 s con cuatro. Esto es compatible con contención de CPU u otros recursos y variabilidad de carga; no demuestra una causa concreta. No se registró aquí el número de CPU de Docker.
- **Desbalance de carga:** con tres workers se repartieron 13, 14 y 13 trozos; con cuatro, 10 cada uno, pero sus tiempos ocupados oscilaron entre 28,49 y 30,68 s. La división por prueba de divisores hace que los intervalos tengan costos distintos. Prefetch=1 permite repartir dinámicamente según disponibilidad, sin garantizar igualdad exacta de tiempos.

## 3. Experimento propio — pendiente de medición

Cambiar únicamente TROZOS de 40 a 10, mantener N=5.000.000 y medir de 1 a 4 workers. Hipótesis: habrá menos mensajes y confirmaciones, pero mayor granularidad de tarea (trozos más grandes) y menor flexibilidad para equilibrar carga. Con cuatro workers, 10 trozos no se reparten exactamente por igual. Comparar tiempos, speedup y eficiencia de ambas configuraciones. No se dispone todavía de resultados de 10 trozos; no es posible confirmar la hipótesis. Idealmente repetir cada configuración bajo condiciones similares y comparar medianas.

## 4. Conclusión para RepoSync

Para un cálculo intensivo equivalente, cuatro workers minimizaron el tiempo y dos ofrecieron mayor eficiencia por worker. Para RepoSync empezaría con dos procesadores sin estado y ACK manual, midiendo latencia y throughput del servidor real antes de escalar. El experimento de primos no determina directamente el rendimiento de Pyro5, donde el estado y el lock del servidor pueden limitar el paralelismo.
