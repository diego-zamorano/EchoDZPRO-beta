# Propuesta: formato interno común para EchoDZPRO

## Situación actual

Los lectores convierten cada adquisición al modelo `Profile`, compartido por las modalidades, y algunos utilizan archivos temporales o cachés en disco. El proyecto persistido guarda principalmente referencias a las fuentes y las instrucciones de procesamiento, no una copia general de todas las amplitudes. La caché de un lector no equivale todavía a un formato interno universal y portable.

## Propuesta

Mantener un proyecto de usuario y añadir un almacén interno versionado por adquisición y canal. Al importar, el lector valida el archivo y convierte a bloques de muestras y trazas que 2D, 3D y procesamiento puedan leer sin decodificar de nuevo el formato original. La escritura debe ser temporal y transaccional: solo se publica cuando termina y se verifica. Los originales se conservan y no se sobrescriben.

Cada entrada debe guardar identidad y hash de fuente y acompañantes, versión del lector y parámetros de importación; tipo y unidad de amplitud sin conversión con pérdida no declarada; muestras, trazas, máscaras y huecos; ejes, CRS y estado de incertidumbre, GPS, tiempos, cabeceras y metadatos nativos necesarios. RSD debe conservar canal, emparejamiento, geometría por ping y fondo registrado; radar, tiempos por traza, separaciones, archivos acompañantes y referencias desconocidas; sísmica, muestreo y geometría. `NaN` y NoData no se sustituyen por valores válidos.

El proyecto guarda referencias a sus bloques, pickings y cadenas de procesamiento. `ORIGINAL` se mantiene inmutable. Las capas procesadas son reversibles; su materialización en disco, si se usa, es una caché identificada por fuente y parámetros, y puede reconstruirse. Importar un archivo con el mismo nombre pero contenido distinto no debe reutilizar la caché antigua. Datos corruptos o versiones no compatibles producen diagnóstico y recuperación sin modificar originales.

## Decisiones pendientes de medición

- Comparar un contenedor establecido apto para acceso por bloques con una combinación de manifiesto y archivos binarios indexados. Evaluar compatibilidad de licencia, distribución Windows y mantenimiento antes de escoger una dependencia.
- Medir tiempo de primera importación, reapertura, acceso por ventana, vista 3D, espacio libre requerido y cancelación con RSD, sísmica, GPR y radar aéreo reales. Sin esos resultados no se puede prometer una mejora concreta.
- Definir si la copia interna completa será obligatoria o configurable; guardar originales y copia interna requiere espacio adicional, pero mejora la portabilidad del proyecto.
- Diseñar cómo trasladar proyectos entre equipos y cómo detectar y reparar bloques ausentes, sin confundir caché eliminable con datos únicos del usuario.

## Implantación sugerida

Primero establecer una especificación versionada y pruebas de ida y vuelta por modalidad, luego implementar importación y reapertura en un proyecto de prueba, medir recursos y finalmente conectar 2D, procesamiento y 3D. Mantener lectura de los proyectos actuales de EchoDZPRO y comprobar que filtros, pickings, exportaciones, CRS y máscaras sigan produciendo los mismos resultados. No se requiere compatibilidad con proyectos ni pickings de MATLAB. No sustituir silenciosamente la adquisición por una representación reducida del visor.
