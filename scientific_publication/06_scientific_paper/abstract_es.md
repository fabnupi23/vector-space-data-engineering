# Resumen (español)

> Copiado de la sección *Resumen* de `scientific_paper_es.md`; edite primero el artículo y vuelva a copiar para que ambos coincidan.

**Un pipeline reproducible de ingeniería de datos para series temporales del dominio aeroespacial: calidad de datos, trazabilidad y compromisos de procesamiento sobre NASA C-MAPSS**

Fabián Núñez Pinzón — VECTOR SPACE AI LAB (iniciativa de investigación independiente)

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
