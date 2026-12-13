# v0.52 — procesamiento reversible de georradar

El GPR inicia en Grayscale con Inverse activo. Los valores altos son negros y los bajos blancos. El cero se centra en gris mediante límites simétricos al percentil 99 del valor absoluto de la vista inicial. La polaridad de los datos permanece intacta.

Seleccionar un TXT GPR y abrir Processing. El pasabanda FFT usa MHz para los dos cortes y también para la anchura de transición. En sísmica se conservan los Hz y la transición porcentual. Al pulsar Apply varias veces sin cerrar el diálogo se actualiza la misma capa. El cálculo previo de las capas de radar se ejecuta en un hilo y se puede cancelar. Las capas conservan el original, la máscara, los identificadores, la visibilidad, el candado y el historial de sesión. Guardar el proyecto conserva la receta.

- 1D Filter ofrece eliminación de continua, Dewow, pasabanda FFT, Butterworth de magnitud sin desplazamiento de fase y deconvolución de espiga y predictiva.
- Gain ofrece AGC, ganancia lineal, exponencial y manual.
- 2D Filter contiene eliminación de fondo, mezcla de trazas y mediana separable.
- Trace QC permite enmascarar trazas débiles por RMS o incompletas según la máscara original.

Para A1, el informe de Cipreses describe Dewow de 200 ns, equivalente a 16 muestras a 12,5 ns. El informe indica que en esa campaña se omitió el filtro de frecuencia. El programa no aplica ningún filtro al abrir un perfil. Las ventanas temporales y los filtros espectrales se calculan por tramos válidos. Las operaciones entre trazas respetan discontinuidades de identificador y columnas totalmente enmascaradas. Las muestras sin soporte causal de deconvolución se invalidan. La mediana separable redondea a precisión simple entre pasadas. El original conserva todas las cuentas enteras.

La evaluación de vecindades y del umbral global utiliza la matriz completa en memoria antes de seleccionar muestras de pantalla. La caché de visualización está limitada a 32 MiB. No se acredita aquí el procesamiento de perfiles aéreos ni la migración de radar. El tiempo cero y la velocidad de vista no se aplican al filtro.

## Referencia científica

Se usó SonarDZPRO v3.122 congelado con MATLAB R2026a. En A1 se extrajeron las trazas 1, 326, 631, 963, 980, 1001 y 1002 en precisión simple. En la primera se añadió un hueco de control entre los índices Python 350 y 369. Para probar una discontinuidad espacial se usaron identificadores sintéticos 1 a 4 y 7 a 9, una sola fuente y marcas de parcialidad según NaN. Se ejecutó radarApplyStack309 por separado con cada operación de radarFilterCatalog309 y sus parámetros predeterminados, dt de 12,5 ns. La matriz de entrada y las 15 salidas se verifican con ECHODZPRO_RADAR_REFERENCE apuntando a all.mat y tests/test_radar_052.py. Las 15 salidas y máscaras coincidieron exactamente para esos casos. Esta verificación no generaliza a toda combinación ni acredita equivalencia con ReflexW. Se probaron además señales independientes, ventanas pares, huecos, límites, inversión de cambios, cancelación, persistencia y recálculo con la vista recortada.

## Navegación y mapa

En Windows, la prueba de rueda sobre la demostración sísmica devolvió un píxel negro con una tabla de color blanca en la copia anterior. Se repitió tras el ajuste en RSD y sísmica, con Ctrl y Shift. Cada caso acercó nueve pasos, esperó la vista de detalle y alejó nueve pasos sin esperar entre eventos. Se verificaron cuatro posiciones interiores por paso. Las cuatro combinaciones pasaron. Esta prueba de cobertura no mide FPS y no evalúa la fluidez percibida en otro equipo.

La vista conserva una previsualización de la capa activa hasta disponer del nuevo detalle. El temporizador de 24 ms evita postergar indefinidamente el refresco. No se rellenan huecos de adquisición. El mapa conserva hasta 32 teselas anteriores que se superponen con las pendientes del mismo proveedor. Una región nunca descargada puede permanecer vacía sin conexión. Se simularon respuestas demoradas sin consultar a Esri. Se verificó el cambio entre perfiles georreferenciados, sin CRS y sin coordenadas, además de sesiones TXT mixtas.

## Entrega Windows x64

Python 3.13.5 y Qt nativo. La suite previa al ajuste de navegación pasó 910 pruebas. La acumulada posterior pasó 913 en 296,76 s sin fallos ni omisiones. Por separado se ejecutaron los seis casos del archivo de navegación ampliado a ambos ejes, todos correctos. PyInstaller 6.12.0, arranque y demostración extraída correctos. El JSON del ejecutable coincidió con el de las fuentes en A1, tres RSD y un TXT de Dickson. Se conservaron los cinco SHA-256 originales. A1 presentó 1002 trazas y 1024094 muestras válidas con cinco trazas parciales. No se realizó una prueba en un segundo equipo para esta entrega.
