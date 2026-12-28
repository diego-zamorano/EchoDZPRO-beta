# v0.60.74 — comprobación de eje temporal

La comprobación de uniformidad introducida en la v0.60.73 usaba una tolerancia absoluta excesiva para ejes de magnitud extremadamente pequeña. Ahora se calcula a partir del intervalo y de la precisión representable de la escala real del eje. Un ensayo con un paso de 1e-20 ms y una irregularidad de 0,25e-20 ms comprueba que se omite la textura y se conserva la cortina de malla.

La textura sísmica también oculta de forma conservadora las huellas de texel que abarcan GPS ausente, NoData o límites entre segmentos de navegación. Esto evita que el muestreo cercano tome colores al otro lado de una discontinuidad; puede ocultar algunos texeles adicionales en los bordes de los huecos. El análisis está acotado por presupuestos de memoria y trabajo y admite cancelación. Se informa en la descripción de la escena cuando se ocultan huellas adicionales.

Una preparación numérica de los cuatro TXT Dickson produjo ocho texturas y mantuvo sus SHA-256; en esa ejecución no hubo texeles enmascarados ni saturados, y se midieron 10,12 s de preparación tras 5,36 s de lectura con otras tareas en ejecución. Los casos con discontinuidades se evaluaron mediante pruebas sintéticas y una comparación independiente de la máscara, no mediante esos cuatro archivos.

La regresión dirigida con VTK, cuatro archivos Dickson, actualización de procesamiento, máscara, recorte y exportación aprobó 34 casos; dos pruebas de recorte con datos reales quedaron omitidas por no configurar sus variables en esa ejecución. La batería aislada de ocho casos mínimos OpenGL completó 160 ciclos, pero no reproduce la escena compleja que falla, por lo que el problema de estabilidad permanece abierto; véase `ab_hilos_vtk_06073.md`.

Esta corrección no valida texturas de dos velocidades, tiempo irregular o radar aéreo con retardos no afines; esos casos siguen excluidos. El fallo intermitente de OpenGL durante secuencias de exportación/alineación sigue bajo investigación y la versión continúa siendo experimental.
