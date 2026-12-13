---
title: "Un pipeline reproducible de ingeniería de datos para series temporales del dominio aeroespacial: calidad de datos, trazabilidad y compromisos de procesamiento sobre NASA C-MAPSS"
author: "Fabián Núñez Pinzón — VECTOR SPACE AI LAB (iniciativa de investigación independiente)"
date: "Informe técnico, versión 0.1.0, diciembre de 2026 — sin revisión por pares"
---

# Un pipeline reproducible de ingeniería de datos para series temporales del dominio aeroespacial: calidad de datos, trazabilidad y compromisos de procesamiento sobre NASA C-MAPSS

**Autor.** Fabián Núñez Pinzón, VECTOR SPACE AI LAB (iniciativa de investigación independiente). ORCID: aún no registrado.

**Estado del documento.** Es un informe técnico (versión 0.1.0, diciembre de 2026). No ha pasado revisión por pares ni se ha enviado a ninguna revista o congreso. El autor no tiene afiliación con la NASA, y el trabajo no cuenta con respaldo de la NASA ni de ninguna otra organización. La versión de referencia es el original en inglés (`scientific_paper_en.md`); este documento es su traducción completa.

**Código y resultados.** https://github.com/fabnupi23/vector-space-data-engineering (licencia MIT). Aún no hay DOI.

## Resumen

**Motivación.** Los estudios que usan el benchmark de degradación de turbofanes NASA C-MAPSS suelen informar la exactitud de sus modelos, pero casi nunca cómo prepararon los datos. Eso dificulta comparar resultados entre estudios. Este informe presenta un pipeline abierto y probado de ingeniería de datos para C-MAPSS, junto con su evaluación empírica.

**El pipeline:**

- Descarga el archivo oficial y verifica su SHA-256.
- Valida cada fila contra un contrato declarativo y pone en cuarentena las que fallan.
- Registra en un manifiesto, para cada artefacto, un hash de bytes y una huella lógica independiente del formato.
- Deriva variables con estadísticos de normalización ajustados solo con el split de entrenamiento.

**Los ocho experimentos evalúan:**

- Una auditoría del archivo.
- La detección de siete tipos de fallo inyectados con verdad de referencia.
- Tres motores de procesamiento sobre la misma transformación verificada, hasta 4,2 millones de filas.
- Cinco opciones de almacenamiento.
- La reproducibilidad entre ejecuciones.
- El costo del linaje.
- La conversión de HDF5 fuera de memoria.

**Resultados principales:**

- El archivo está limpio a nivel de fila, pero su readme intercambia el número de motores de FD004.
- Un contrato a nivel de fila, que incluye reglas sobre el orden dentro de cada trayectoria, detecta cuatro tipos de fallo que la limpieza ad hoc típica no detecta en absoluto. Una deriva sutil queda sin detectar, como se diseñó.
- La primera prueba de reproducibilidad mostró que un Parquet no era idéntico byte a byte aunque sus valores sí lo eran. Corregir el escritor hizo idénticos los siete artefactos.

**Alcance.** Los costos de motores, almacenamiento y linaje se midieron en un solo equipo y solo permiten afirmaciones relativas. C-MAPSS son datos simulados; nada de esto es una afirmación sobre telemetría real de vuelo o de naves espaciales.

**Palabras clave:** ingeniería de datos; calidad de datos; contratos de datos; linaje de datos; reproducibilidad; series temporales; pronóstico; C-MAPSS; Parquet; Polars; DuckDB.

## 1. Introducción

Los conjuntos de datos *run-to-failure* (operación hasta la falla) son el banco de pruebas habitual para predecir la vida útil remanente (RUL). C-MAPSS, de la NASA [1], es el más usado. Ramasso y Saxena [3] revisaron más de setenta estudios que lo emplean y advirtieron que muchas comparaciones publicadas no son válidas, porque los estudios usan subconjuntos, particiones y criterios de evaluación distintos.

Parte de esa variación viene del modelo. Otra parte viene de la preparación de los datos, que casi nunca se documenta: cómo se leen los archivos, qué sensores se descartan, cómo se calculan los estadísticos de normalización (y si se filtra información del conjunto de prueba) y cómo se construyen y se acotan las etiquetas de RUL. Cada una de esas decisiones cambia, sin que se note, los datos que recibe el modelo.

La ingeniería de datos ofrece herramientas para este problema: validación declarativa [5, 6], captura de procedencia [11] y almacenamiento columnar [17, 18]. Son herramientas de propósito general. Las series *run-to-failure* añaden restricciones sobre el *orden dentro de una trayectoria* (secuencia de ciclos, sensores congelados), y encontramos poca evidencia de qué tan bien detectan esas restricciones defectos realistas.

Este informe describe un pipeline de referencia para C-MAPSS que hace la preparación de datos explícita, validada, trazable y reproducible, y mide cuánto cuesta. Las contribuciones son de ingeniería y se evalúan empíricamente. No se reclama novedad para ninguna técnica por separado.

1. Un pipeline abierto y probado, con contrato de datos a nivel de fila, cuarentena y manifiestos de ejecución.
2. Un protocolo de inyección de fallos con verdad de referencia, que incluye un fallo de control diseñado para no ser detectable.
3. Una auditoría del archivo oficial frente a su documentación.
4. Compromisos medidos entre tres motores y cinco opciones de almacenamiento para esta carga de trabajo.
5. Un análisis de reproducibilidad que distingue la identidad de bytes de la identidad lógica, con una fuente no obvia de no-determinismo y su corrección.

## 2. Problema de investigación

La preparación de datos para C-MAPSS suele escribirse ad hoc en notebooks, sin validación ni trazabilidad. Pimentel et al. [15] solo lograron reproducir entre el 4,90 % y el 15,04 % de los notebooks de Jupyter que analizaron en GitHub. Gundersen y Kjensmo [13] encontraron que ninguno de 400 artículos de IA documentaba todas las variables necesarias para reproducirlo. En un benchmark tan usado como C-MAPSS, esto significa que dos estudios pueden reportar resultados sobre "los mismos datos" habiendo entrenado con tablas distintas.

El problema que se aborda es el siguiente:

> *¿Cómo puede hacerse verificable y reproducible la ingesta, validación, transformación, almacenamiento y procesamiento de un benchmark de series run-to-failure, y cuánto cuesta en capacidad de detección, tiempo, memoria y almacenamiento?*

## 3. Objetivos de investigación

El objetivo general es diseñar, implementar y evaluar un pipeline reproducible de ingeniería de datos para C-MAPSS. Cada objetivo específico corresponde a una pregunta de investigación (RQ) y a un experimento (E):

| ID | Pregunta | Experimento |
|---|---|---|
| RQ1 | ¿Qué defectos e inconsistencias de documentación contiene el archivo oficial? | E1 |
| RQ2 | ¿Cuántos defectos controlados y realistas más detecta un contrato a nivel de fila que la limpieza ad hoc, y con qué costo en falsos positivos? | E2 |
| RQ3 | ¿Cómo se comparan pandas, Polars y DuckDB en tiempo y memoria sobre la misma transformación a medida que crecen los datos? | E3 |
| RQ4 | ¿Cómo se comparan CSV, Parquet (snappy, zstd), DuckDB y PostgreSQL en tamaño, tiempo de escritura y tiempo de consulta? | E4 |
| RQ5 | ¿Son las salidas idénticas en bytes y en contenido entre ejecuciones repetidas? | E5 |
| RQ6 | ¿Cuánto cuesta en tiempo capturar el linaje? | E6 |
| RQ7 | ¿Limita la conversión de HDF5 por bloques la memoria pico, independientemente del tamaño del archivo? | E7 (sintético), E8 (real) |

## 4. Trabajo relacionado

**C-MAPSS como objeto de investigación.** Saxena et al. [1] describen cómo se generó el archivo: con el simulador C-MAPSS se inyectó degradación y se publicaron 21 de sus salidas como "sensores" para el reto PHM'08. Ramasso y Saxena [3] revisaron la literatura que lo usa y señalaron prácticas de evaluación que no permiten comparar resultados. Heimes [4] es un ejemplo de participación en el reto, basado en redes neuronales recurrentes. N-CMAPSS [2] extiende el escenario con condiciones de vuelo registradas en vuelos reales y con archivos HDF5 de varios gigabytes.

**Validación de datos.** Schelter et al. [5] propusieron "pruebas unitarias para datos" declarativas, ejecutadas como consultas de agregación sobre un motor distribuido. Breck et al. [6] describen la validación basada en esquemas y la detección de diferencias entre entrenamiento y servicio en una plataforma de ML en producción. Biessmann et al. [7] revisan la validación automática de datos para ML. Ehrlinger y Wöß [8] analizaron 667 herramientas de calidad de datos, estudiaron 13 en profundidad y encontraron que conceptos de investigación ampliamente aceptados rara vez llegan a las herramientas. Shome et al. [9] catalogaron "data smells" (patrones problemáticos recurrentes) en datasets públicos y los relacionaron con la deuda técnica en sistemas de ML [10].

**Procedencia y reproducibilidad.** Herschel et al. [11] clasifican la procedencia según su uso, su forma y el lugar donde se captura. Los principios FAIR [12] exigen una procedencia rica para que los datos sean reutilizables. Gundersen y Kjensmo [13] y Pimentel et al. [14, 15] documentan cuán poco reproducibles son, en la práctica, la investigación en IA y los notebooks.

**Motores y formatos.** DuckDB [16] es una base de datos analítica embebible. Polars [17] es un motor de DataFrames multihilo. Apache Parquet [18] es un formato de archivo columnar.

**Posición de este trabajo.** Los sistemas de validación citados se centran en restricciones tabulares genéricas a gran escala. Hasta donde sabemos, no evalúan la precisión y la sensibilidad (recall) de la detección frente a fallos inyectados con verdad de referencia en series temporales de pronóstico. Este trabajo es más acotado (un dataset, una máquina) y aporta reglas sensibles al orden, una evaluación con verdad de referencia y una doble identidad para cada artefacto. La búsqueda bibliográfica fue focalizada, no sistemática, por lo que no se afirma prioridad.

## 5. Metodología

El trabajo sigue un enfoque de diseño y evaluación. Cada experimento es una configuración YAML versionada en `configs/experiments/` y se ejecuta con `vsde experiment <EID>`. Cada ejecución escribe un directorio de resultados con:

- el comando, la configuración, el entorno, el hardware, el estado de energía y el commit de git;
- las métricas principales;
- las tablas completas, las figuras y el log.

Nada de ese directorio se escribe a mano, y las tablas de este informe se generan a partir de él con `scripts/summarize_results.py`.

Para las mediciones de tiempo:

- Cada repetición se ejecuta en un proceso nuevo de Python.
- La memoria residente pico se muestrea cada 5 ms y se informa como incremento sobre la línea base del proceso.
- Se informan medianas con rango intercuartílico (IQR), descartando una ejecución de calentamiento.

Solo se reportan ejecuciones hechas desde un árbol de código confirmado (commit) y limpio. Todas las mediciones de tiempo se hicieron con el equipo conectado a la corriente y sin otra carga. Las ejecuciones que no cumplen esas condiciones se conservan en el repositorio, pero no se reportan (sección 9.4). Los elementos aleatorios (posición de los fallos, ruido sintético) usan semillas fijas.

## 6. Descripción del dataset

**Origen.** El archivo de C-MAPSS (`CMAPSSData.zip`, 12 425 978 bytes, SHA-256 `74bef434…a5a34f`) se descargó del portal de datos abiertos de la NASA [19]. El portal no indica una licencia, así que el archivo no se redistribuye: el software lo descarga y verifica su hash.

**Estructura.** Contiene cuatro subconjuntos (FD001–FD004), que combinan una o seis condiciones de operación con uno o dos modos de falla. Cada subconjunto tiene un split de entrenamiento y uno de prueba. Cada fila es un ciclo de un motor, con 26 campos: unidad, ciclo, tres ajustes operacionales y 21 sensores. Las trayectorias de entrenamiento llegan hasta la falla. Las de prueba se cortan antes, y la RUL real de cada motor de prueba viene en un archivo aparte.

**Perfil (E1):**

- 265 256 filas de ciclos y 707 filas de RUL.
- Trayectorias de 128 a 543 ciclos en entrenamiento y de 19 a 486 en prueba.
- Seis condiciones de operación en total.
- Sensores constantes en los subconjuntos de una sola condición: seis en FD001 (s1, s5, s10, s16, s18, s19) y cinco en FD003 (los mismos, sin s10).

C-MAPSS son datos **simulados**: no son telemetría de naves espaciales ni datos operacionales de motores.

**N-CMAPSS.** Era el segundo dataset previsto; según su descriptor de datos tiene licencia CC0 1.0. La descarga oficial devolvió HTTP 403 durante este trabajo (2026-12-11) y no se usó ninguna réplica no oficial. Por eso los experimentos sobre N-CMAPSS se reportan como NO EJECUTADOS AÚN (E8), y el comportamiento fuera de memoria se estudió con un archivo sintético con la misma estructura (E7).

## 7. Arquitectura propuesta

El pipeline sigue una organización *medallion*:

- **bronze:** todas las filas leídas, tipadas, en el orden del archivo, con su archivo y su línea de origen.
- **quarantine:** las filas que fallan alguna regla de severidad *error*, con la lista de reglas que fallaron.
- **silver:** las filas validadas, más un identificador de la condición de operación.
- **gold:** los sensores informativos normalizados, la media y la desviación estándar móviles hacia atrás, y las etiquetas de RUL.

Un manifiesto de ejecución registra las entradas, salidas y parámetros de cada etapa, junto con el hash de la configuración, el commit de git y el entorno. Para cada artefacto guarda dos identidades:

- un **SHA-256 de bytes**, que identifica el archivo exacto;
- una **huella lógica**: un SHA-256 sobre una codificación canónica de los tipos y valores de las columnas, en orden de filas, independiente del formato y de la compresión.

Cada identidad responde a una pregunta distinta. "¿Es el mismo archivo?" importa para el caché y el archivado. "¿Son los mismos datos?" importa para comparar resultados científicos. E5 muestra que ambas pueden diferir.

**Contrato de datos.** Las reglas se declaran en YAML y se evalúan como expresiones vectorizadas de Polars, que producen, para cada fila, la lista de reglas que falló:

| Regla | Severidad | Qué comprueba |
|---|---|---|
| `not_null` | error | Ninguna medición nula. |
| `unique` | error | Ninguna clave (subconjunto, split, unidad, ciclo) duplicada. |
| `sequence` | error | Dentro de una trayectoria, los ciclos van 1, 2, 3, … en el orden del archivo. Un intercambio marca solo las filas fuera de lugar, sin arrastrar el resto de la trayectoria. |
| `range` | error | El valor está dentro de los límites medidos en el split de entrenamiento, ampliados con un margen del 10 %. |
| `flatline` | warning | Un sensor repite exactamente el mismo valor durante 8 o más ciclos seguidos. Se aplica a los 13 sensores que no son constantes en ningún subconjunto ni están cuantizados (se excluyen s6 y s17). El umbral supera la racha natural más larga de esos sensores en los datos reales, que es de 6 ciclos. |

A nivel de tabla hay dos reglas más: la integridad referencial entre las unidades de prueba y las filas de RUL (error) y la conformidad con el número de unidades que documenta el readme (warning).

**Control de fuga de información.** Los estadísticos de normalización se calculan por (subconjunto, condición) usando solo el split de entrenamiento y se aplican a ambos splits. Un sensor se conserva como informativo solo si su coeficiente de variación (desviación / |media|) supera 1e-4 en *todas* las celdas (subconjunto, condición) de entrenamiento; basta una celda casi constante para descartarlo.

## 8. Implementación

**Paquete.** La implementación es el paquete Python 3.12 `vsde`, con licencia MIT. Polars es el motor de referencia, PyArrow escribe los Parquet y Pydantic modela la configuración y los manifiestos. Incluye además una CLI (Typer), una API FastAPI de solo lectura, un dashboard en Streamlit, una imagen Docker y un stack de Compose. Los Parquet se escriben con zstd (nivel 3) y un tamaño de *row group* fijo (sección 10.5).

**Equivalencia entre motores.** La transformación gold está implementada tres veces: en Polars (la referencia), en pandas y en DuckDB SQL. Un test comprueba que las tres salidas coinciden con una tolerancia relativa de 1e-9; sin esa comprobación, los tiempos de E3 no significarían nada.

**Pruebas e integración continua.** La suite de pruebas (pytest, con pruebas basadas en propiedades) se ejecuta sobre un archivo sintético con el mismo formato, etiquetado como sintético. Las pruebas marcadas `real_data` se ejecutan cuando el archivo real está disponible. La integración continua ejecuta ruff, mypy en modo estricto, las pruebas, pip-audit y una prueba de humo de Docker. Además, corre el pipeline dos veces sobre el archivo real, compara los manifiestos e informa si coinciden con las huellas registradas en Windows.

## 9. Diseño experimental

### 9.1 Auditoría del archivo (E1)

Se leen los ocho archivos, se perfilan por subconjunto y split, se comparan con el readme y se ejecuta el contrato completo.

### 9.2 Detección de fallos (E2)

Se inyectan siete tipos de fallo en la tabla bronze real, con verdad de referencia:

| Fallo | Qué se inyecta |
|---|---|
| `null_value` | Medición ausente. |
| `duplicate_row` | Fila copiada. |
| `cycle_swap` | Dos ciclos adyacentes intercambiados. |
| `out_of_range` | Valor desplazado cinco rangos observados por encima del máximo del sensor. |
| `unit_change` | Temperatura convertida de °R a K (×5/9), como en un error de conversión de unidades. |
| `stuck_sensor` | Sensor congelado durante 10 ciclos. |
| `offset_drift` | Desplazamiento de +3 desviaciones estándar, calculadas dentro de (unidad, condición de operación). Es un control: sus valores quedan dentro del rango de entrenamiento, así que no se espera que las reglas de fila lo detecten. |

Cada fallo se inyecta a tres tasas (0,1 %, 1 % y 5 % de las filas) con cinco semillas, para un total de 105 ensayos. Se comparan tres detectores:

- **`adhoc_baseline`:** la limpieza típica de un notebook, `df.isna().any(axis=1) | df.duplicated()` en pandas.
- **`contract_quarantine`:** solo las reglas de severidad error.
- **`contract_all`:** las reglas de error y de warning.

Se informan TP, FP, FN, precisión y recall, agregados sobre todos los ensayos.

### 9.3 Motores, almacenamiento, linaje y procesamiento fuera de memoria (E3, E4, E6, E7)

**E3 (motores).** La transformación gold se ejecuta en cada motor sobre la tabla silver a factores de escala 1, 2, 4, 8 y 16 (de 265 mil a 4,2 millones de filas). Las tablas escaladas son réplicas con identificadores de unidad desplazados y un ruido multiplicativo de 1e-4. Cada caso tiene 1 calentamiento y 5 repeticiones.

**E4 (almacenamiento).** Se escribe la tabla silver en CSV, Parquet snappy, Parquet zstd, una tabla DuckDB y una tabla PostgreSQL 17 en un cluster local desechable, a escalas 1, 4 y 16. Se ejecutan tres consultas: un agregado con recorrido completo, la búsqueda de una trayectoria y un agregado filtrado sobre una sola columna. Los formatos de archivo se consultan con DuckDB y PostgreSQL se consulta directamente. Cada caso tiene 5 repeticiones, y las consultas, además, 1 calentamiento.

**E6 (linaje).** Se ejecuta el pipeline completo con el linaje apagado y encendido, 7 repeticiones de cada uno.

**E7 (fuera de memoria).** Se convierte a Parquet un HDF5 sintético de 5 000 000 de filas con la estructura de N-CMAPSS (47 columnas float64 de valores aleatorios), con bloques de 50 mil filas hasta el archivo completo, 3 repeticiones de cada tamaño.

### 9.4 Reproducibilidad (E5) y condiciones de ejecución

E5 ejecuta el pipeline completo tres veces, en procesos separados, y compara el hash de bytes y la huella lógica de los siete artefactos de salida.

**Hardware.** Un portátil: Intel Core i7-13700HX, una CPU híbrida con 8 núcleos de rendimiento y 8 de eficiencia (24 núcleos lógicos), 15,7 GB de RAM, Windows 11 y Python 3.12.

**Estado de energía.** Durante el desarrollo, algunas ejecuciones preliminares fueron unas 2,5 veces más lentas en *todas* las etapas, incluidas etapas cuyo código no había cambiado. La causa era que el portátil funcionaba con batería y reducía la frecuencia de la CPU. Desde entonces, el software registra el estado de energía al inicio y al final de cada ejecución. Este informe solo reporta ejecuciones hechas con corriente y desde un árbol limpio; las preliminares se conservan en el repositorio, etiquetadas como tales.

**Carga del equipo.** Un lote posterior, ejecutado con corriente y desde un árbol limpio, siguió mostrando tiempos inestables a escala 16: la mediana de DuckDB casi se duplicó (12,0 s frente a 6,2 s), su IQR se multiplicó por unas cincuenta y su tiempo crecía de una repetición a la siguiente. Había un videojuego abierto en segundo plano, que ocupaba unos 2,5 núcleos y dejaba 4,7 GB de memoria libre, cuando un caso a escala 16 necesita entre 3,5 y 5 GB. Desde entonces, cada ejecución registra también, al inicio y al final, el uso total de CPU, la memoria disponible y los procesos ajenos más activos. Ese lote se conserva en el repositorio, pero no se reporta. Todas las ejecuciones reportadas provienen de un mismo commit (`8e0daa9`) con el árbol limpio. Los experimentos de tiempos (E3, E4, E6, E7) se ejecutaron con corriente, comprobándola antes de cada uno, y sin aplicaciones de usuario abiertas. Los servicios de fondo de Windows seguían activos: el más activo, el servicio de optimización de .NET (`mscorsvw.exe`), llegó a ocupar aproximadamente uno de los 24 núcleos lógicos. La línea de fuente bajo cada tabla indica el proceso ajeno más activo. En un primer lote sobre ese commit se perdió la corriente al empezar E3, por lo que sus experimentos de tiempos se descartaron y se repitieron; de ese lote se reportan E1, E2, E5 y E8. La primera repetición de E3 mostró una ralentización bimodal y transitoria del motor pandas (sección 11.8) y se repitió una vez más. E5 mide identidad, no tiempo, así que no depende del estado de energía, aunque se ejecutó con batería. `experiments/results/README.md` enumera todos los lotes y explica por qué se reportan o no.

## 10. Resultados

Todas las tablas se generan a partir de los directorios de resultados que citan. Los encabezados de las tablas se mantienen en inglés porque provienen directamente de esos archivos.

### 10.1 Auditoría del archivo (E1)

<!-- RESULT:E1:START -->
| measure | value |
|---|---|
| rows parsed | 265,256 |
| parse issues | 0 |
| lines with trailing whitespace | 265,256 |
| null values / duplicate keys | 0 / 0 |
| rows quarantined | 0 |
| RUL rows | 707 |
| operating conditions (all subsets) | 6 |
| unit counts differing from the readme | FD004 train: documented 248, observed 249; FD004 test: documented 249, observed 248 |
| informative sensors kept in gold | s2, s3, s4, s7, s9, s11, s12, s14, s15, s17, s20, s21 |

*Source: `experiments/results/E1/20261212T234109Z` (on AC power; min. available RAM 5.0 GB; busiest other process: claude.exe at 60% of one core)*
<!-- RESULT:E1:END -->

### 10.2 Detección de fallos (E2)

*Tabla: recall / precisión agregados por tipo de fallo y detector. n/a = sin predicciones positivas.*

<!-- RESULT:E2:START -->
Rates [0.001, 0.01, 0.05], seeds [0, 1, 2, 3, 4]. `contract_quarantine` = error rules only; `contract_all` = error + warning rules.

| fault | adhoc_baseline | contract_quarantine | contract_all |
|---|---|---|---|
| cycle_swap | 0.0000 / n/a | 1.0000 / 1.0000 | 1.0000 / 1.0000 |
| duplicate_row | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 0.9999 |
| null_value | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 |
| offset_drift | 0.0000 / n/a | 0.0078 / 1.0000 | 0.0078 / 1.0000 |
| out_of_range | 0.0000 / n/a | 1.0000 / 1.0000 | 1.0000 / 1.0000 |
| stuck_sensor | 0.0000 / n/a | 0.0000 / n/a | 1.0000 / 0.8993 |
| unit_change | 0.0000 / n/a | 1.0000 / 1.0000 | 1.0000 / 1.0000 |

*Source: `experiments/results/E2/20261212T234130Z` (on AC power; min. available RAM 4.8 GB; busiest other process: System at 22% of one core)*
<!-- RESULT:E2:END -->

### 10.3 Motores de procesamiento (E3)

<!-- RESULT:E3:START -->
| scale | duckdb | pandas | polars |
|---|---|---|---|
| x1 | 0.565 s / 481 MB | 0.769 s / 340 MB | 0.090 s / 476 MB |
| x2 | 0.984 s / 741 MB | 1.565 s / 783 MB | 0.173 s / 907 MB |
| x4 | 1.518 s / 1205 MB | 3.120 s / 1482 MB | 0.314 s / 1612 MB |
| x8 | 3.063 s / 1982 MB | 6.549 s / 2892 MB | 0.618 s / 2803 MB |
| x16 | 5.855 s / 3576 MB | 13.179 s / 4825 MB | 1.280 s / 5432 MB |

*Source: `experiments/results/E3/20261213T020227Z` (on AC power; min. available RAM 6.0 GB; busiest other process: mscorsvw.exe at 94% of one core)*
<!-- RESULT:E3:END -->

### 10.4 Formatos de almacenamiento (E4)

<!-- RESULT:E4:START -->
| scale | format | size MiB | write s | Q1 s | Q2 s | Q3 s |
|---|---|---|---|---|---|---|
| x1 | csv | 51.1 | 0.087 | 0.1829 | 0.1789 | 0.1756 |
| x1 | duckdb | 16.5 | 0.490 | 0.0390 | 0.0347 | 0.0347 |
| x1 | parquet_snappy | 18.0 | 0.051 | 0.0416 | 0.0366 | 0.0360 |
| x1 | parquet_zstd | 10.1 | 0.055 | 0.0432 | 0.0367 | 0.0367 |
| x1 | postgres | 69.3 | 1.572 | 0.1564 | 0.1451 | 0.1455 |
| x4 | csv | 393.0 | 0.255 | 0.2681 | 0.2588 | 0.2532 |
| x4 | duckdb | 221.8 | 0.857 | 0.0474 | 0.0347 | 0.0380 |
| x4 | parquet_snappy | 152.8 | 0.163 | 0.0496 | 0.0367 | 0.0383 |
| x4 | parquet_zstd | 127.4 | 0.171 | 0.0511 | 0.0374 | 0.0399 |
| x4 | postgres | 276.8 | 7.075 | 0.2475 | 0.2136 | 0.2308 |
| x16 | csv | 1761.8 | 1.387 | 0.7488 | 0.7480 | 0.6645 |
| x16 | duckdb | 1090.5 | 2.478 | 0.0862 | 0.0360 | 0.0504 |
| x16 | parquet_snappy | 691.9 | 0.757 | 0.0836 | 0.0386 | 0.0485 |
| x16 | parquet_zstd | 596.3 | 0.741 | 0.0861 | 0.0385 | 0.0515 |
| x16 | postgres | 1105.3 | 30.480 | 0.6284 | 0.4056 | 0.4321 |

Q1 = `q1_aggregate`; Q2 = `q2_unit_lookup`; Q3 = `q3_filter_single_column`.

*Source: `experiments/results/E4/20261213T014952Z` (on AC power; min. available RAM 6.2 GB; busiest other process: mscorsvw.exe at 92% of one core)*
<!-- RESULT:E4:END -->

### 10.5 Reproducibilidad (E5)

<!-- RESULT:E5:START -->
7/7 artifacts byte-identical, 7/7 logically identical.

| artifact | rows | identical bytes | identical content |
|---|---|---|---|
| bronze | 265,256 | yes | yes |
| rul | 707 | yes | yes |
| quarantine | 0 | yes | yes |
| silver | 265,256 | yes | yes |
| conditions | 6 | yes | yes |
| gold | 265,256 | yes | yes |
| normalization | 14 | yes | yes |

*Source: `experiments/results/E5/20261213T001139Z` (on battery; this experiment does not measure time; min. available RAM 6.4 GB; busiest other process: svchost.exe at 36% of one core)*
<!-- RESULT:E5:END -->

### 10.6 Costo del linaje (E6)

<!-- RESULT:E6:START -->
| lineage | median s | IQR s | n |
|---|---|---|---|
| false | 1.935 | 0.017 | 7 |
| true | 2.715 | 0.035 | 7 |

Overhead: 0.780 s (40.3 %) of the median full-pipeline time.

*Source: `experiments/results/E6/20261213T015656Z` (on AC power; min. available RAM 6.3 GB; busiest other process: mscorsvw.exe at 99% of one core)*
<!-- RESULT:E6:END -->

### 10.7 Conversión fuera de memoria (E7) y N-CMAPSS (E8)

<!-- RESULT:E7:START -->
| chunk_rows | median wall s | median peak RSS increment MB |
|---|---|---|
| 50,000 | 19.26 | 131 |
| 250,000 | 16.07 | 353 |
| 1,000,000 | 8.36 | 1151 |
| 5,000,000 | 8.52 | 3646 |

*Source: `experiments/results/E7/20261213T015748Z` (on AC power; min. available RAM 6.3 GB; busiest other process: mscorsvw.exe at 92% of one core)*
<!-- RESULT:E7:END -->

<!-- RESULT:E8:START -->
**NOT YET EXECUTED** - UNAVAILABLE - official download returned HTTP 403 on 2026-12-11

*Source: `experiments/results/E8/20261213T001956Z` (on battery; this experiment does not measure time; min. available RAM 6.5 GB; busiest other process: chrome.exe at 22% of one core)*
<!-- RESULT:E8:END -->

## 11. Discusión

La discusión sigue las preguntas de investigación. Cada afirmación remite a las tablas de la sección 10; las cifras son medianas.

### 11.1 El archivo está limpio; su documentación no (RQ1)

E1 no encontró ningún defecto a nivel de fila en el archivo oficial: ningún problema de parseo, ningún nulo, ninguna clave duplicada y ninguna fila en cuarentena. La única peculiaridad de formato es el espacio en blanco al final de todas las líneas, que un parser estricto por espacios debe tolerar. La única inconsistencia está en el readme, que intercambia el número de unidades de FD004 (entrenamiento: 248 documentadas, 249 observadas; prueba: 249 documentadas, 248 observadas).

Esto tiene dos consecuencias. Primero, un pipeline que tratara los conteos documentados como una restricción estricta rechazaría los datos oficiales; por eso esa comprobación es un aviso y se reporta. Segundo, si las filas en bruto están limpias, las diferencias de preparación que dificultan comparar resultados sobre C-MAPSS [3] provienen de *decisiones*: qué sensores se conservan, en qué ámbito se normaliza y cómo se acota el RUL. La limpieza de datos no las explica. Por eso el pipeline registra esas decisiones, con el hash de configuración, en el manifiesto de cada ejecución.

### 11.2 Qué detectan las reglas de fila y qué no pueden detectar (RQ2)

La línea base ad hoc detectó dos de los siete tipos de fallo (valores nulos y filas duplicadas). El contrato detectó cuatro más:

- `cycle_swap`, `out_of_range` y `unit_change` con las reglas de error, todos con recall y precisión de 1,0;
- `stuck_sensor` con la regla de aviso `flatline`, con recall de 1,0 y precisión de 0,899.

Dos de esos cuatro fallos (`cycle_swap` y `stuck_sensor`) son invisibles si cada fila se revisa por separado: cada fila de un par intercambiado o de una racha congelada es plausible por sí sola. Solo se detectan con reglas que miran el *orden dentro de la trayectoria*. Ese es el argumento principal a favor de las reglas de orden en datos run-to-failure.

La precisión de `flatline` está acotada por la definición del fallo, no por ruido. La primera fila de una racha congelada conserva el valor real del sensor, así que el inyector no la cuenta como corrupta, pero forma parte de la racha de valores idénticos que la regla marca. Eso explica 8 995 de los 9 065 falsos positivos (uno por racha inyectada); los 70 restantes no se analizaron individualmente. Reportar la racha, en lugar de filas sueltas, sería la corrección natural en una herramienta para usuarios.

El fallo de control se comportó como se esperaba. Una deriva de +3 desviaciones estándar dentro de (unidad, condición de operación) queda dentro del rango aceptado (el de entrenamiento más un 10 % de margen) en el 99,2 % de las filas afectadas, así que las reglas de fila no la ven. Los fallos de este tipo requieren comprobaciones a nivel de distribución, que este contrato no implementa (sección 15).

### 11.3 Motores: velocidad y memoria tiran en direcciones opuestas (RQ3)

Con la misma transformación verificada, Polars fue el motor más rápido en todas las escalas: 1,28 s a escala 16 (4,2 millones de filas), frente a 5,85 s de DuckDB (4,6 veces más lento) y 13,18 s de pandas (10,3 veces más lento). Los tres escalaron de forma casi lineal entre las escalas 1 y 16.

En memoria el orden fue otro. A escalas 8 y 16, DuckDB tuvo el menor incremento de memoria pico (3 576 MB a escala 16), seguido de pandas (4 825 MB) y Polars (5 432 MB). En un equipo de 15,7 GB, el motor más rápido es también el primero que se acerca al límite de memoria cuando crecen los datos. Para esta carga, elegir entre Polars y DuckDB es un compromiso entre tiempo y memoria, y pandas queda superado en tiempo por ambos.

Estos resultados describen nuestras tres implementaciones de una transformación, ejecutadas en memoria (modo eager) en una sola máquina. No deben leerse como una clasificación general de los motores.

### 11.4 Almacenamiento: ganan los formatos columnares, pero no por la misma razón en todos los casos (RQ4)

Parquet con zstd fue el formato más pequeño en todas las escalas: 596 MiB a escala 16, 2,95 veces menos que CSV y un 16 % menos que Parquet con snappy. Las tablas replicadas se comprimen mejor de lo que lo harían datos nuevos (sección 12), así que las proporciones absolutas son optimistas, pero el orden fue el mismo en las tres escalas.

El coste de escritura separó las opciones más que el tamaño. A escala 16, las dos variantes de Parquet se escribieron en unos 0,75 s, CSV en 1,39 s, una tabla DuckDB en 2,48 s y la tabla PostgreSQL en 30,5 s, 41 veces el tiempo de Parquet. La cifra de PostgreSQL incluye serializar el frame a CSV, `COPY` y `ANALYZE`; la tabla no tiene índices y el servidor usó su configuración por defecto.

En las consultas, Parquet y DuckDB respondieron las tres en 0,04–0,09 s en todas las escalas. La búsqueda de una trayectoria tardó casi lo mismo a escala 1 y a escala 16 (0,037 s y 0,039 s con Parquet zstd), lo que es coherente con la poda por estadísticas de row group o de zone map. No instrumentamos los motores para confirmarlo. Los tiempos de CSV y PostgreSQL crecieron con los datos.

Para una carga analítica de escritura única como esta, Parquet con zstd es la mejor opción por defecto entre las probadas. PostgreSQL, tal como se configuró aquí, no es la herramienta adecuada para esta carga; una comparación justa de bases de datos transaccionales necesitaría índices y ajuste, que quedaron fuera del alcance.

### 11.5 La identidad de bytes es una propiedad del escritor, no de los datos (RQ5)

Con la disposición del escritor de Parquet fijada (sección 8), los siete artefactos fueron idénticos en bytes y en contenido lógico en las tres ejecuciones. El resultado más instructivo es el preliminar: antes de la corrección, la tabla gold tenía valores idénticos en cada ejecución pero bytes distintos. Los límites de sus row groups seguían la disposición de bloques en memoria que Polars deja tras las operaciones paralelas, y esa disposición no es fija entre ejecuciones.

Registrar ambas identidades es lo que permitió diagnosticarlo. Un hash de bytes por sí solo habría informado de una salida no reproducible, lo cual era falso para los datos. Una huella lógica por sí sola habría ocultado un problema real para la caché y el archivo, donde la unidad es el fichero. Sacamos dos lecciones prácticas:

- Una comprobación de reproducibilidad debe indicar qué identidad evalúa.
- La identidad de bytes en ficheros columnares exige fijar explícitamente la disposición del escritor. Aquí eso significó reagrupar los bloques (rechunk) y fijar el tamaño de row group.

### 11.6 El linaje tiene un coste real a esta escala (RQ6)

Capturar el linaje añadió 0,78 s a un pipeline de 1,94 s, un 40 % de sobrecarga, sin cambio medible en la memoria pico. El coste lo domina el cálculo de dos hashes por artefacto, uno sobre sus bytes y otro sobre su contenido lógico.

Antes de que las entradas reutilizaran las huellas ya calculadas para las salidas, cada ejecución hacía 11 cálculos de huella en lugar de 8. La medición anterior, de un lote que no se reporta, daba una sobrecarga de 1,16 s (58 %). Como procede de otro lote, tomamos como resultado establecido la reducción a 8 cálculos, que es determinista, y el ahorro de tiempo como indicativo.

En términos absolutos, menos de un segundo por ejecución es asumible para un dataset de este tamaño. La cifra relativa es alta porque el pipeline en sí es rápido, y el coste del hash crece linealmente con el tamaño de los datos. Para datos mayores convendría evaluar huellas por muestreo o incrementales.

### 11.7 La conversión por bloques acota la memoria (RQ7, en parte)

Con el HDF5 sintético de 1,9 GB, el incremento de memoria pico siguió al tamaño del bloque, no al del archivo: 131 MB con bloques de 50 000 filas, frente a 3 646 MB al convertir el archivo completo de una vez. El tiempo se movió en sentido contrario, porque los bloques pequeños pagan un coste por bloque (19,3 s frente a 8,5 s). Los bloques de un millón de filas igualaron el tiempo del archivo completo (8,4 s) con menos de un tercio de su memoria; un tamaño de bloque moderado da casi todo el ahorro de memoria sin coste de tiempo.

Esto responde RQ7 solo para el archivo sintético. Sus valores son aleatorios, y no fue posible obtener los archivos reales de N-CMAPSS (E8).

### 11.8 Las condiciones de medición en un portátil son un resultado metodológico en sí mismas

Durante el trabajo se descartaron tres lotes de mediciones de tiempo, cada uno por un motivo distinto:

- el portátil funcionando con batería;
- una aplicación en segundo plano que ocupaba unos 2,5 núcleos;
- una ralentización bimodal y transitoria del motor de un solo hilo mientras la batería se recargaba desde el 8 %.

El caso de la batería es el importante, porque las medidas de dispersión no lo revelan. En el lote descartado, pandas a escala 16 tuvo una mediana de 43,8 s con un IQR de 0,57 s: una medición precisa, y 3,3 veces más lenta que en las condiciones reportadas. Una ralentización uniforme deja el IQR pequeño. Solo las condiciones registradas, o la comparación con una ejecución de referencia, la ponen en evidencia.

Por eso registramos el estado de energía y la carga del equipo en cada ejecución, y conservamos en el repositorio los lotes descartados junto con el motivo. Recomendamos lo mismo para benchmarks ejecutados en hardware personal.

## 12. Limitaciones

- **Datos simulados.** C-MAPSS es un conjunto simulado. Los hallazgos describen el pipeline y este archivo, no motores ni naves reales.
- **Una sola máquina y un solo sistema operativo.** Los tiempos y la memoria absolutos dependen del equipo, así que solo se interpretan comparaciones relativas dentro de cada experimento. La identidad de bytes entre plataformas se comprueba en la integración continua, pero no forma parte de los resultados reportados.
- **Fallos sintéticos.** Los modelos de fallo son sintéticos y las tasas se eligieron, no se observaron. Las tasas de detección describen estas definiciones de fallo, no el rendimiento en campo.
- **Escalado sintético.** Las tablas escaladas de E3 y E4 son réplicas con poco ruido, con una distribución de valores más estrecha que la de datos realmente nuevos, lo que puede favorecer la compresión en E4.
- **N-CMAPSS.** No pudo obtenerse (E8, NO EJECUTADO AÚN). E7 usa valores aleatorios, que se comprimen peor que los datos reales de sensores.
- **Búsqueda bibliográfica.** Fue focalizada, no sistemática.

## 13. Amenazas a la validez

**Validez interna.**

- El ruido de medición se reduce aislando cada repetición en un proceso, descartando un calentamiento y usando medianas; se informa el IQR.
- Dos factores de confusión detectados durante el trabajo, el estado de energía y la carga ajena del equipo (sección 9.4), se controlan registrándolos en cada ejecución y reportando solo ejecuciones con corriente y con el equipo sin otra carga.
- La actividad de fondo del sistema operativo no puede eliminarse del todo; queda registrada y su efecto se refleja en los IQR.
- La prueba de equivalencia entre motores evita que E3 compare transformaciones distintas.

**Validez de constructo.**

- La línea base ad hoc de E2 es nuestra representación de la limpieza típica; otra línea base daría diferencias distintas.
- El recall de `stuck_sensor` depende del umbral de `flatline`, que se ajustó sobre los mismos datos reales, aunque con las rachas naturales y no con los fallos inyectados.

**Validez externa.**

- Un dataset de tamaño moderado en un solo nodo.
- El orden de los motores de E3 puede cambiar con otras transformaciones, con datos más grandes que la memoria o en otro hardware.

**Validez de conclusión.**

- Cinco repeticiones por caso bastan para informar medianas e IQR, pero no para contrastar formalmente diferencias pequeñas.
- No se interpretan diferencias menores que aproximadamente un IQR.

## 14. Conclusiones

Este informe presentó un pipeline de ingeniería de datos abierto y probado para el benchmark C-MAPSS de la NASA, y lo evaluó con ocho experimentos, de los cuales se ejecutaron siete. Las respuestas a las preguntas de investigación son:

1. **RQ1.** El archivo oficial está limpio a nivel de fila. Su readme intercambia los conteos de unidades de FD004.
2. **RQ2.** Un contrato a nivel de fila con reglas de orden detectó seis de los siete tipos de fallo inyectados, frente a dos de la limpieza ad hoc típica. Cinco se detectaron con precisión de 1,0 (0,9999 para duplicados con las reglas de aviso) y el sensor congelado con 0,899, un límite fijado por la definición del fallo. La deriva sutil usada como control quedó sin detectar, como se diseñó.
3. **RQ3.** Con la misma transformación verificada, Polars fue unas 10 veces más rápido que pandas y 4,6 veces más rápido que DuckDB con 4,2 millones de filas. DuckDB usó la menor memoria en las dos escalas mayores.
4. **RQ4.** Parquet con zstd fue el formato más pequeño en todas las escalas y de los más rápidos en escritura y consulta. PostgreSQL, con la configuración usada, tardó 41 veces más en cargar a la mayor escala.
5. **RQ5.** Tras fijar la disposición de row groups del escritor de Parquet, los siete artefactos fueron idénticos en bytes y en contenido lógico entre ejecuciones. Antes, los valores eran reproducibles pero los bytes no.
6. **RQ6.** La captura de linaje costó 0,78 s (40 %) de un pipeline de 1,94 s.
7. **RQ7.** Con un archivo sintético, la conversión de HDF5 por bloques acotó la memoria pico según el tamaño del bloque. El experimento con datos reales de N-CMAPSS (E8) está NOT YET EXECUTED (no ejecutado aún), porque la descarga oficial no estaba disponible.

Más allá de cada respuesta, el trabajo muestra que hacer explícita la preparación (contratos, manifiestos y doble identidad) es asumible a esta escala, y que saca a la luz problemas que de otro modo pasarían inadvertidos: un error de documentación en el benchmark, una fuente oculta de no determinismo a nivel de bytes y mediciones de tiempo con factores de confusión.

Todos los resultados provienen de datos simulados y de un solo equipo. Respaldan afirmaciones relativas sobre este pipeline y este archivo, no sobre motores en operación ni sobre naves espaciales.

## 15. Trabajo futuro

- Ejecutar E8 cuando la distribución oficial de N-CMAPSS vuelva a estar disponible.
- Repetir E3–E6 en Linux y macOS, y en un segundo equipo.
- Comparar el motor de contratos con una biblioteca de validación establecida, usando el mismo protocolo de fallos.
- Estudiar comprobaciones a nivel de distribución (detección de deriva) para fallos como `offset_drift`, que las reglas de fila no pueden detectar.
- Medir el efecto de las decisiones de preparación (selección de sensores, ámbito de la normalización, tope de RUL) sobre un modelo fijo, para cuantificar cuánto aporta la preparación a la falta de comparabilidad entre estudios.

## Disponibilidad de datos y código

El código, las configuraciones, los directorios de resultados y este informe están en https://github.com/fabnupi23/vector-space-data-engineering, con licencia MIT. El archivo de C-MAPSS no se redistribuye: está disponible en el portal de datos abiertos de la NASA [19], y el software verifica su SHA-256.

## Agradecimientos

El autor agradece al NASA Prognostics Center of Excellence por publicar los datos de C-MAPSS, y a quienes mantienen los proyectos de código abierto en los que se basa este trabajo (Python, Polars, DuckDB, Apache Arrow y Parquet, pandas, PostgreSQL, FastAPI, Streamlit, pytest).

El desarrollo del software, la ejecución de los experimentos y la redacción contaron con la asistencia de un asistente de programación con IA (Claude, de Anthropic), bajo la dirección del autor. El autor es responsable del contenido.

Este trabajo no recibió financiación externa. El autor declara no tener conflictos de intereses. Este agradecimiento no implica respaldo de ninguna de las organizaciones mencionadas.

## Referencias

La versión BibTeX de estas referencias está en `02_literature_review/references.bib`.

[1] A. Saxena, K. Goebel, D. Simon and N. Eklund, "Damage propagation modeling for aircraft engine run-to-failure simulation," in *2008 International Conference on Prognostics and Health Management*, IEEE, 2008. doi:10.1109/PHM.2008.4711414

[2] M. Arias Chao, C. Kulkarni, K. Goebel and O. Fink, "Aircraft Engine Run-to-Failure Dataset under Real Flight Conditions for Prognostics and Diagnostics," *Data*, 6(1):5, 2021. doi:10.3390/data6010005

[3] E. Ramasso and A. Saxena, "Performance Benchmarking and Analysis of Prognostic Methods for CMAPSS Datasets," *International Journal of Prognostics and Health Management*, 5(2), 2014. doi:10.36001/ijphm.2014.v5i2.2236

[4] F. O. Heimes, "Recurrent neural networks for remaining useful life estimation," in *2008 International Conference on Prognostics and Health Management*, IEEE, 2008, pp. 1–6. doi:10.1109/PHM.2008.4711422

[5] S. Schelter, D. Lange, P. Schmidt, M. Celikel, F. Biessmann and A. Grafberger, "Automating Large-Scale Data Quality Verification," *Proceedings of the VLDB Endowment*, 11(12):1781–1794, 2018. doi:10.14778/3229863.3229867

[6] E. Breck, N. Polyzotis, S. Roy, S. E. Whang and M. Zinkevich, "Data Validation for Machine Learning," in *Proceedings of Machine Learning and Systems (MLSys / SysML 2019)*, 2019. https://proceedings.mlsys.org/paper_files/paper/2019

[7] F. Biessmann, J. Golebiowski, T. Rukat, D. Lange and P. Schmidt, "Automated Data Validation in Machine Learning Systems," *Bulletin of the IEEE Computer Society Technical Committee on Data Engineering*, 44(1):51–65, 2021.

[8] L. Ehrlinger and W. Wöß, "A Survey of Data Quality Measurement and Monitoring Tools," *Frontiers in Big Data*, 5:850611, 2022. doi:10.3389/fdata.2022.850611

[9] A. Shome, L. Cruz and A. van Deursen, "Data Smells in Public Datasets," in *Proceedings of the 1st International Conference on AI Engineering (CAIN '22)*, pp. 205–216, ACM, 2022. doi:10.1145/3522664.3528621

[10] D. Sculley et al., "Hidden Technical Debt in Machine Learning Systems," in *Advances in Neural Information Processing Systems 28*, pp. 2503–2511, 2015.

[11] M. Herschel, R. Diestelkämper and H. Ben Lahmar, "A survey on provenance: What for? What form? What from?," *The VLDB Journal*, 26(6):881–906, 2017. doi:10.1007/s00778-017-0486-1

[12] M. D. Wilkinson et al., "The FAIR Guiding Principles for scientific data management and stewardship," *Scientific Data*, 3:160018, 2016. doi:10.1038/sdata.2016.18

[13] O. E. Gundersen and S. Kjensmo, "State of the Art: Reproducibility in Artificial Intelligence," in *Proceedings of the AAAI Conference on Artificial Intelligence*, 32(1):1644–1651, 2018. doi:10.1609/aaai.v32i1.11503

[14] J. F. Pimentel, L. Murta, V. Braganholo and J. Freire, "A Large-Scale Study About Quality and Reproducibility of Jupyter Notebooks," in *Proceedings of the 16th International Conference on Mining Software Repositories (MSR)*, 2019. https://leomurta.github.io/papers/pimentel2019a.pdf

[15] J. F. Pimentel, L. Murta, V. Braganholo and J. Freire, "Understanding and improving the quality and reproducibility of Jupyter notebooks," *Empirical Software Engineering*, 2021. doi:10.1007/s10664-021-09961-9

[16] M. Raasveldt and H. Mühleisen, "DuckDB: an Embeddable Analytical Database," in *Proceedings of the 2019 International Conference on Management of Data (SIGMOD)*, ACM, 2019. doi:10.1145/3299869.3320212

[17] R. Vink et al., "Polars: DataFrames powered by a multithreaded, vectorized query engine," software, version 2.2.0 used in this work. https://pola.rs

[18] Apache Software Foundation, "Apache Parquet Format Specification." https://parquet.apache.org/docs/file-format/

[19] NASA Prognostics Center of Excellence, "CMAPSS Jet Engine Simulated Data," NASA Open Data Portal. https://data.nasa.gov/dataset/cmapss-jet-engine-simulated-data (accessed 2026-12-11).
