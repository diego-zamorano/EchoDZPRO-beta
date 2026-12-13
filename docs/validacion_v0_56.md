# EchoDZPRO v0.56 — validación en curso

## Alcance

Lectura de pares de radar ReflexW con unidades de distancia en metros y tiempo en nanosegundos, formato Float32 y cabeceras de traza de 154 bytes. Se conserva la muestra almacenada en el índice cero, sin atribuirle un significado físico no confirmado. Las cabeceras de traza y el hash de la cabecera complementaria se conservan en el perfil y participan en la huella del proyecto.

Cuando falta un CRS y las coordenadas son compatibles con UTM, el usuario puede comparar WGS84 / UTM 18S y 19S sobre cartografía local de Natural Earth 1:50m. La elección puede aplicarse a los demás perfiles de la importación o dejarse como XY local. Las coordenadas originales no se transforman en el archivo de adquisición.

## Evidencia ejecutada

- Lectura de todos los bloques y validación de cabeceras de 18 pares de Cipreses, incluidos los productos procesados.
- Lectura y comparación independiente de bloques de amplitudes y cabeceras en tres pares reales.
- Lectura íntegra del perfil procesado T08. Se observaron retardos de hasta 1367.5 ns.
- Prueba Qt nativa con el T08 procesado, selección de UTM 18S y visualización del aviso de retardos.
- Pruebas de guardado y recuperación con datos sintéticos. Se detectó la modificación de la cabecera complementaria.
- El ejecutable extraído del ZIP leyó tres pares reales de Cipreses. Los hashes de los datos coincidieron antes y después de la lectura.
- El paquete extraído completó las pruebas de demostración y las comparaciones disponibles para GPR, AD1, AD2, tres archivos RSD y el TXT de Dickson.

## Limitaciones pendientes

Los retardos individuales se conservan pero no se aplican al eje temporal visualizado. El aviso aparece en la vista y en la inspección. La interpretación del relleno de los perfiles procesados requiere validación adicional. El radar aéreo aún no dispone de procesamiento ni picking. No se ha aprobado la paridad científica completa con ReflexW.

Regresión acumulada en Windows con Python 3.13.5 y Qt nativo: 1011 pruebas aprobadas en 254.23 s. Las pruebas del lector añadidas después del inicio de la regresión se ejecutaron por separado: 8 aprobadas.

## Fuentes

- ReflexW Data Format, Sandmeier, https://www.sandmeier-geo.de/Download/dataformat.pdf
- Natural Earth, datos culturales 1:50m, https://naturalearth.s3.amazonaws.com/50m_cultural/ne_50m_admin_0_countries.zip
- Condiciones de uso de Natural Earth, https://www.naturalearthdata.com/about/terms-of-use/
