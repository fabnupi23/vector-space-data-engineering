# vector-space-data-engineering (resumen en español)

**Pipeline reproducible de ingeniería de datos para series temporales del dominio aeroespacial: calidad de datos, trazabilidad y compromisos de procesamiento sobre NASA C-MAPSS.**

Proyecto 1 de [VECTOR SPACE AI LAB](https://github.com/fabnupi23/VECTOR-SPACE-AI-LAB), iniciativa de investigación independiente. *Sin afiliación, respaldo ni patrocinio de la NASA ni de ninguna otra organización.* La documentación completa está en inglés: [README.md](README.md).

> **Sobre los datos.** C-MAPSS son datos **simulados** de degradación de motores turbofán (Saxena et al., 2008). No son telemetría de naves espaciales ni datos operacionales de vuelo. El archivo **no** se redistribuye: el software lo descarga del portal oficial de datos abiertos de la NASA y verifica su SHA-256.

## Qué hace

- Descarga verificada (tamaño + SHA-256) del archivo oficial.
- Capas bronze → validación por contrato → cuarentena / silver → gold.
- Contratos de datos declarativos en YAML (nulos, unicidad, secuencia de ciclos, rangos aprendidos solo del split de entrenamiento, sensores congelados).
- Manifiesto por ejecución con hash de bytes y *huella lógica* de cada artefacto, hash de configuración, commit y entorno.
- Normalización ajustada solo con entrenamiento (sin fuga de información), estadísticos móviles y RUL.
- Misma transformación en pandas, Polars y DuckDB, con prueba de equivalencia antes de medir.
- API FastAPI de solo lectura, dashboard Streamlit, Docker y CI.

## Experimentos

E1 auditoría del archivo · E2 inyección de fallos con verdad de referencia · E3 motores de procesamiento · E4 formatos de almacenamiento (CSV, Parquet, DuckDB, PostgreSQL) · E5 reproducibilidad · E6 costo del linaje · E7 conversión HDF5 fuera de memoria · E8 ingesta de N-CMAPSS real (**NO EJECUTADO AÚN**: la fuente oficial devolvía HTTP 403).

Los resultados medidos están en la sección *Results* del [README](README.md) y en [scientific_publication/05_experimental_results](scientific_publication/05_experimental_results/). El artículo en español: [scientific_paper_es.md](scientific_publication/06_scientific_paper/scientific_paper_es.md).

## Inicio rápido

```bash
pip install -e ".[dev,api,dashboard,figures]"
vsde demo              # datos SINTÉTICOS, sin descarga
vsde download cmapss   # archivo oficial verificado
vsde run
vsde serve             # http://127.0.0.1:8000/docs
```

## Licencia

Código: MIT. Los datos C-MAPSS no forman parte del repositorio ni están cubiertos por esta licencia.
