# v0.33 ? Filtros por horizontes

Las capas guardan IDs de registro, calibraci?n, fuente y valores TWT congelados. No se pegan en otra fuente. Mute Between conserva el interior. Las trazas sin referencia o con cruce no se modifican. El taper utiliza medio coseno en el lado silenciado. Flatten es una previsualizaci?n reversible de ORIGINAL en tiempo relativo, seg?n pickingFilter3103. Los datos originales no cambian. El visor de previsualizaci?n muestrea hasta 1500 por 1024 posiciones.

Se ejecutaron las cuatro operaciones y Flatten con MATLAB sobre las primeras 48 trazas TXT de Dickson a 8000 Hz, con dos referencias controladas, un hueco y un cruce. Semiancho 5 ms y taper 1,5 ms. Diferencia m?xima absoluta 0,000220 entre las salidas de doble precisi?n y la referencia single. Flatten coincidi? en el ensayo. Se comprob? la reapertura .echo. Falta generalizar a otras adquisiciones y evaluar la herramienta top_mute separada.

Incluye alineaci?n de la versi?n estable 0.29.4. El visor conserva registros sin pareja, usa primero las coincidencias exactas y admite desfases de 1 a 4 ms solo con orden y separaci?n inequ?vocos. En 1523, 1452 y LV06 se verificaron respectivamente 18605, 17666 y 2445 filas completas. Las exportaciones no se modificaron.

Windows con TXT, RSD 1523 y referencia SonarDZPRO. 722 pruebas aprobadas en 73,79 s. Arranque y 18 casos Qt nativos aprobados.
