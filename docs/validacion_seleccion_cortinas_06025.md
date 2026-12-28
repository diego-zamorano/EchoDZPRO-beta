# Validación adicional: selección de cortinas 3D de la v0.60.25

En Windows se ejecutaron 17 pruebas seleccionadas desde el código fuente de la v0.60.25 con datos reales configurados. El selector de VTK recibió clics programados sobre cortinas reales de sísmica Bubbles, sonar Traditional y ClearVu, GPR terrestre y radar aéreo ReflexW en sus dos interpretaciones de tiempo. La traza obtenida se contrastó con las coordenadas originales transformadas al sistema local de la escena, restringiendo la búsqueda al tramo seleccionado. Los archivos de adquisición conservaron sus hashes.

Para la sísmica, una prueba adicional conectó la selección 3D con una sesión 2D real y comprobó que la traza seleccionada quedara dentro de la ventana visible. La prueba desactivó las solicitudes de teselas. En curvas, otro segmento puede quedar delante del triángulo al que apunta la cámara; la comprobación valida la cara que VTK seleccionó realmente, no supone que la cara de atrás sea visible.

Los ejemplos son una muestra de archivos y no prueban todas las geometrías, velocidades o configuraciones. No se ejecutó este recorrido manualmente en el portable ni en otro equipo; la captura del viewport descrita en `validacion_3d_empaquetado_06022.md` sigue sin explicación concluyente. No se modificó el código de producción ni se generó una versión nueva durante esta validación.
