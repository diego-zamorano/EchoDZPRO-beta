# v0.54 — exportaciones GPR

## Perfil completo

File > Export ofrece PNG de la cuadrícula nativa y matrices NPZ. Ambas salidas cubren el registro completo aunque la pantalla muestre una ventana reducida. La posición horizontal corresponde a la traza en orden de adquisición. El eje vertical representa el tiempo instrumental en ns desde el inicio del registro. Las correcciones de tiempo cero, separación de antenas y velocidad se mantienen en la visualización.

El PNG guarda la paleta, inversión, niveles, tiempos, identificadores, receta, huella de origen y orientación en el campo EchoDZPRO. Los huecos son transparentes. El color está cuantizado y puede saturar.

El NPZ se abre mediante numpy.load con allow_pickle=False. original y valid son matrices en orden muestra por traza. Si hay capas visibles se añaden processed y processed_valid. time_ns y record_id conservan las coordenadas de la cuadrícula. x, y, horizontal_valid, z y trace_axis_N se incluyen según disponibilidad. metadata_json describe la adquisición, ejes, unidades, CRS, referencia vertical si existe, SHA-256 y capas con sus parámetros y visibilidad. El valor z de adquisición es independiente del picking. No se presupone datum. El procesamiento de vecindad requiere memoria para la matriz derivada completa.

## Interpretación

CSV y MAT conservan una fila por registro y horizonte, incluso sin GPS o sin punto. Los productos geográficos requieren CRS verificado. KMZ guarda longitud y latitud en WGS84 y el tiempo como atributo. Shapefile guarda geometría 2D y tiempo como atributo en el CRS de salida. Ambos incluyen metadata.json. Picking > Settings > Export Picking permite elegir un horizonte y entre 0,1 y 100 % de los puntos localizados. En TXT, X e Y usan el CRS indicado y la tercera columna contiene tiempo instrumental en ns, nunca elevación. Para conservar los identificadores individuales y la procedencia use CSV o MAT.

## Pruebas de relectura

Sobre A1 de Cipreses se compararon 1024 por 1002 muestras, las máscaras, identificadores y coordenadas, el reloj y los resultados de Dewow y eliminación de fondo con el cálculo completo. Se verificaron píxeles y transparencia del PNG. Un horizonte artificial de 250 ns se releyó en MAT, TXT, KMZ y Shapefile. Al 0,1 % se conservó un punto localizado en los tres formatos de selección. Se verificó el SHA-256 del original antes y después. La prueba no atribuye significado geológico al horizonte.

Con perfiles sintéticos se verificaron CSV con huecos, NPZ sin CRS, rechazo de KMZ sin CRS, cancelación sin salida parcial y rechazo de sobrescritura. En Windows se accionaron los menús para PNG, NPZ, CSV y XYZ con diálogos automatizados y se comprobó que cambiar la referencia de profundidad conserva el tiempo exportado.

## Entrega Windows x64

Python 3.13.5 y Qt nativo. La suite acumulada pasó 924 pruebas en 263,71 s sin omisiones ni fallos. El aislamiento denegó la creación de un enlace temporal en una comprobación inicial. Con permisos nativos de Windows la escritura y relectura NPZ funcionaron. La publicación atómica requiere soporte de enlaces duros en el destino. PyInstaller 6.12.0, verificación ZIP, demostración extraída e interfaz correctos. A1, Dickson y tres RSD conservaron sus hashes y sus informes de lectura coincidieron entre ejecutable y fuentes. Sin validación en un segundo equipo para esta entrega.
