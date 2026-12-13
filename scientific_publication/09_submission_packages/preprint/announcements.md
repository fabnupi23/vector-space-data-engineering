# Announcement drafts (to be posted by the owner, if and when they decide)

Post only after the repository is public. Add the preprint link only after the preprint exists. Do not describe the work as peer reviewed or as NASA work.

## LinkedIn - English

I have published the first project of VECTOR SPACE AI LAB, my independent research initiative: an open, tested data engineering pipeline for NASA's C-MAPSS turbofan degradation benchmark (simulated data).

The question was not "which model predicts remaining useful life best", but what happens *before* the model: is the data validated, traceable and reproducible, and what does that cost?

Some findings from the experiments:
- The official archive is clean at row level, but its readme swaps the unit counts of subset FD004.
- Order-aware data contracts caught 4 injected fault types that typical notebook cleaning missed completely - and a deliberately subtle drift went undetected, as designed. Validation has limits; measuring them matters.
- My first reproducibility check failed: a Parquet file had identical values but different bytes across runs. The cause was row-group boundaries following in-memory chunking. Fixed, and now every output is byte-identical.

Code, results and technical report (not peer reviewed): <GitHub link>

#DataEngineering #DataQuality #Reproducibility #MLOps #Prognostics

## LinkedIn - Español

Publiqué el primer proyecto de VECTOR SPACE AI LAB, mi iniciativa independiente de investigación: un pipeline abierto y probado de ingeniería de datos para C-MAPSS, el benchmark de degradación de turbofanes de la NASA (datos simulados).

La pregunta no fue "qué modelo predice mejor la vida útil remanente", sino qué pasa *antes* del modelo: ¿los datos están validados, son trazables y reproducibles? ¿Cuánto cuesta lograrlo?

Algunos hallazgos:
- El archivo oficial está limpio a nivel de fila, pero su readme intercambia el número de motores del subconjunto FD004.
- Los contratos de datos sensibles al orden detectaron 4 tipos de fallo inyectados que la limpieza típica de un notebook no detectó en absoluto; una deriva sutil quedó sin detectar, tal como se diseñó. La validación tiene límites, y medirlos importa.
- Mi primera prueba de reproducibilidad falló: un Parquet tenía los mismos valores pero distintos bytes entre ejecuciones. La causa: los límites de los row groups seguían la fragmentación en memoria. Corregido; hoy todas las salidas son idénticas byte a byte.

Código, resultados e informe técnico (sin revisión por pares): <enlace a GitHub>

#IngenieríaDeDatos #CalidadDeDatos #Reproducibilidad #MLOps
