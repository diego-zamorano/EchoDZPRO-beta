# v0.39 ? Auditor?a de interpretaci?n y filtros

## Alcance de la puerta .39

Se evaluaron edici?n, historial, reapertura, preservaci?n de la adquisici?n y comparaci?n num?rica en Windows 11 build 26300, Python 3.13.5, PySide6 6.8.3, PyQtGraph 0.13.7, NumPy 2.3.5, SciPy 1.17.0 y MATLAB R2026a. La conformidad se limita a los flujos y los par?metros ensayados. No certifica la interpretaci?n geol?gica ni todas las variantes hist?ricas. La rama de desarrollo incluye las dos correcciones de v0.37.1 sin cambiar la instalaci?n de uso habitual.

## Pruebas en adquisiciones

- tests/test_audit_039.py abre el TXT Dickson del 21 de noviembre de 2018 y 12MAR24-1523-01.RSD en sesiones separadas con mapas externos desactivados. Se eligieron anclas de prueba, sin atribuirles significado geol?gico. En Traditional, ClearVu y Seismics se probaron segmentos manuales y Smart, deshacer y rehacer anclas, Esc, Enter, historial global, POI y procesamiento. En SideVu se comprobaron bloqueo de picking y correspondencia uno a uno de los registros nativos de ambos canales.
- La primera prueba supon?a que un hueco en la propuesta Smart deb?a borrar un pick manual. Contradec?a la protecci?n de la interpretaci?n existente. Se corrigi? el resultado esperado y se verific? el diccionario completo de picks, incluidos los anteriores sin propuesta nueva.
- La cadena s?smica incluye eliminaci?n de continua, deconvoluci?n spiking y promedio 2D. En sonar se aplic? ganancia escalar. Se compararon la vista tras rehacer, las claves, las capas, las anotaciones y los horizontes tras guardar y reabrir .echo. Se verificaron SHA-256 de cada archivo y de amplitudes, identificadores y m?scaras.
- Las pruebas de cuatro TXT simult?neos usan archivos sint?ticos y cero, una o cuatro confirmaciones WGS 84 previas. No se asigna datum a las adquisiciones. El control de grupo recuerda la elecci?n por archivo. Los 256 colores de Thermal y SonarDZPRO Seismic se contrastaron contra paletteList del original.

## Correcciones y comparaci?n num?rica

- En Horizon filters se incorpora Top Mute con transici?n lineal, cosenoidal o exponencial. La referencia queda congelada. Pegar exige escoger un horizonte local. Si est? vac?o, la capa queda oculta y en espera hasta activarla con picks disponibles. Cambiar una referencia requiere editar la capa. En 512 muestras por 48 trazas de Dickson con tiempos de control y un hueco hubo igualdad exacta con processSeismicChain217.m para los tres perfiles de transici?n.
- En Trace QC, RMS dropout mute (zero) silencia y RMS dropout interpolation repara solo con autorizaci?n expl?cita al elegir el filtro. La versi?n 271 eval?a energ?a local en la primera capa, con umbral relativo, duraci?n m?nima y soporte bilateral. No se cruza una discontinuidad en los identificadores. El silencio se conserva en operaciones posteriores. Se mantiene separada la opci?n de marcar como NoData tramos de ceros. El ensayo sint?tico reprodujo las 348 posiciones detectadas y reparadas. Una diferencia inicial de 2,38 ? 10?? desapareci? al reproducir la conversi?n a precisi?n simple de cada producto.
- Para reproducir la comparaci?n, colocar samples.mat con una matriz samples de al menos 512 ? 48 a 8000 Hz en una carpeta temporal y ejecutar tests/reference_quality.m con SonarDZPRO en la ruta de MATLAB. Apuntar ECHODZPRO_QUALITY_REFERENCE al archivo quality.mat y ejecutar tests/test_quality_039.py. No se incluyen adquisiciones en el ZIP.
- La comparaci?n con la referencia local ref_spatial.mat sobre 3920 ? 48 muestras de Dickson dio igualdad exacta para los once operadores espaciales de v0.35. La m?xima diferencia absoluta en Mute Above, Below, Between y Reflection Band fue 0,000219799 frente a la salida single de MATLAB. Se mantienen los ensayos espec?ficos de deconvoluci?n, migraci?n, separaci?n y m?ltiplos de v0.36 a v0.38.
- Variables adicionales de pytest para reproducir los casos locales ? ECHODZPRO_TEST_TXT, ECHODZPRO_TEST_RSD, ECHODZPRO_MATLAB_REFERENCE, ECHODZPRO_MIGRATION_REFERENCE y ECHODZPRO_MULTIPLE_REFERENCE. Los casos sin datos locales se omiten expl?citamente.

## L?mites

La m?scara reversible de trazas d?biles retiene la identidad original y no elimina f?sicamente las columnas. No se declara equivalencia con los detectores adaptativos 274 y 277 ni con la variante exponencial 279. La comparaci?n de Smart verifica control e integridad, no la equivalencia traza por traza del int?rprete hist?rico. Los diagn?sticos avanzados de v0.37 conservan los l?mites indicados en su informe. El perfil hist?rico de las 12:54 y la orientaci?n de las exportaciones ReflexW no se usaron como verdades de referencia. La matriz sigue distinguiendo implementaci?n parcial de paridad total.

## Resultado

Se cumplen los criterios de flujo, interacci?n, historial, preservaci?n y comparaci?n de la puerta .39 en los escenarios indicados. En Windows se aprobaron las 806 pruebas sin omisiones, el arranque gr?fico y otras 24 pruebas nativas de Qt, incluidas las dos adquisiciones reales. No se encontraron fallos cr?ticos abiertos en estos recorridos. Se habilita el trabajo del hito .40. La aceptaci?n de la RC 2D permanece pendiente.
