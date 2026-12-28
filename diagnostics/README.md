# Diagnóstico independiente de Qt y faulthandler en Windows

Este caso mínimo no importa EchoDZPRO ni archivos de adquisición. Requiere
pytest, pytest-qt, NumPy y PySide6. Ejecútese en procesos separados con el
backend Qt Windows y conservando el código de salida y stderr:

```powershell
python -m pytest -q diagnostics/qt_faulthandler_repro.py
```

Como control experimental, `diagnostic_singlethread_plugin.py` deja activo
faulthandler pero configura el volcado del hilo actual. Para cargarlo, incluir
`diagnostics` en `PYTHONPATH` y añadir `-p diagnostic_singlethread_plugin`.
Este plugin usa una API privada de pytest y es solo un instrumento diagnóstico;
no se instala ni altera la configuración normal de EchoDZPRO o sus pruebas.
La salida de un proceso no demuestra por sí sola la frecuencia o causa de un
fallo intermitente. No deben ocultarse registros de excepciones ni confundirse
con pruebas de estabilidad aprobadas.

## Sensibilidad de Smart Picking

`picking_gpr_sensitivity.py` usa `ECHODZPRO_GPR_TXT` y busca el picking
manual homónimo `_P1.epick`. `picking_seismic_sensitivity.py` usa
`ECHODZPRO_SMART_MANUAL_TXT` y `ECHODZPRO_SMART_MANUAL_EPICK`. Son diagnósticos
para los perfiles de referencia actualmente disponibles; calculan diferencias
frente a un picking manual, cobertura y máximos de saltos, y comprueban hashes.
No modifican las fuentes. Sus anclas se obtienen de la misma referencia, por lo
que sus resultados no son una validación independiente ni se generalizan a
otros datos. Los límites y supuestos se documentan en la auditoría.
`picking_manual_holdout.py` utiliza las mismas variables y calcula también el
error sobre puntos marcados como manuales que no son anclas. La referencia
sigue procediendo de los mismos perfiles y no constituye verdad independiente.

`gpr_synthetic_corpus.py` genera reflectores con posición conocida, usando una
semilla fija. Imprime métricas sin declarar umbrales de aprobación. Incluye un
cruce ambiguo por construcción y una inversión de fase extrema: no representan
una validación de campo ni explican por sí solos los resultados de Cipreses.

`gpr_curvature_challenge.py` reproduce un contraejemplo sintético para una
penalización de continuidad experimental. Las dos curvas se calculan con el
código local sin modificarlo y se informa cobertura y error frente a la curva
generada. El escenario es artificial y no fija un valor universal de filtro.
