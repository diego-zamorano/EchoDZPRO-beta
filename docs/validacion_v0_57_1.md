# EchoDZPRO v0.57.1 — vista relativa a la superficie

## Comportamiento implementado

La vista de radar aéreo permite adjuntar una referencia superficial por traza desde un CSV UTF-8 con encabezado exacto `trace,surface_ns`. `trace` es el identificador de registro original, numerado desde 1 en los archivos AD1; las filas pueden venir en cualquier orden. Cada fila no vacía debe identificar una traza existente una sola vez. Un `surface_ns` vacío representa un hueco y se conserva como NaN. Los tiempos no vacíos deben ser finitos. Se guarda la huella SHA-256 del CSV.

Los tiempos del CSV son tiempos instrumentales en ns. Para cada traza, el eje mostrado se obtiene restando su tiempo de superficie al eje instrumental. No se cambian amplitudes, muestras nativas, orden de trazas ni máscara de validez; las muestras visibles se representan por vecino más próximo. La selección de muestra acepta centros dentro de media muestra del centro de la celda (`[-0.5, n-0.5)` en coordenadas de muestra); los empates exactos se resuelven hacia el índice nativo mayor. Fuera de cobertura, en trazas sin pick o donde la muestra nativa no es válida, el píxel queda vacío/NaN. La rejilla nativa `dt` se conserva; la vista no interpola amplitudes.

La referencia queda asociada a claves de fuente, canal y registro original. El archivo `.echo` usa schema 7 cuando contiene referencias superficiales: persiste picks por registro, unidad `ns`, referencia `instrument` y, si se conoce, el SHA-256 del CSV. El cargador valida identidad del stream, integridad estructural y un pick (numérico finito o null) por traza original. La lectura puede cancelarse y detecta cambios del CSV durante la importación.

Los delays individuales de ReflexW no se aplican a los picks ni a la imagen. La interfaz identifica explícitamente esta condición; los valores permanecen en coordenadas instrumentales. Al activar la vista se ocultan temporalmente las anotaciones y se deshabilitan sus herramientas de edición; al salir se restauran las anotaciones existentes. El cambio de vista conserva el rango instrumental para restaurarlo al volver.

## Cobertura de pruebas definida

Los casos pertinentes están en `tests/test_airborne_surface_057.py`, `tests/test_airborne_surface_csv.py`, `tests/test_airborne_surface_ui.py` y `tests/test_airborne_surface_storage.py`. Cubren transformaciones con signo y NaN, claves originales, CSV desordenado, duplicados/IDs desconocidos/tiempos inválidos, cancelación, integridad, persistencia schema 7 y rechazo de manifiestos inválidos, activación de vista, rollback ante fallo de refresco, ocultamiento/restauración de anotaciones y protección de amplitudes y geometría de muestreo en los casos sintéticos implementados.

La prueba integrada focalizada en Windows con Qt nativo aprobó 120 casos. El paquete candidato extraído pasó las pruebas automáticas de la demostración. Un perfil real T08 se representó con tiempos superficiales sintéticos, conservando el hash de origen; esta prueba no valida una superficie real. La regresión acumulada en una copia fija, con Python 3.13.5 y Qt nativo en Windows, aprobó 1081 pruebas en 270.67 segundos.

## Límites de validación

Los casos descritos son principalmente sintéticos y no validan picks superficiales contra una verdad de campo ni prueban la correspondencia física de cada número de traza de un CSV real. El vecino más próximo es una regla de presentación, no una corrección ni interpolación científica. La vista requiere un eje TWT instrumental uniforme y creciente en ns. No se valida aquí la posición física del retorno superficial, el tratamiento de geometría oblicua, una corrección de antena, retardos ReflexW aplicados, ni la exactitud geodésica/vertical de navegación o elevación. La apertura de un proyecto con schema 7 tampoco equivale a validar un paquete Windows limpio.
