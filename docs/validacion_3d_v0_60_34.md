# Validación adicional v0.60.34

La batería inicial ejecutada por grupos tuvo una prueba fallida: la selección VTK apuntaba exactamente al punto medio entre dos trazas, que el resolver puede rechazar por ambigüedad. La prueba se corrigió para apuntar cerca de una traza; no se modificó el criterio de selección ni se eliminó la protección frente a empates.

Se reforzó además la prueba de actualización con pickings reales: comprueba que un horizonte nuevo de la sísmica aparezca en la escena reconstruida junto con los dos lados SideVu del RSD. La repetición de las pruebas de selección y actualización terminó con 14 aprobadas, con datos reales y conservación de hashes. La batería original tuvo 279 pruebas aprobadas y una omitida, además de la prueba inicialmente fallida indicada arriba.

## Repetición acumulada posterior

La batería de siete grupos se repitió con VTK y datos reales RSD, sísmicos, GPR y de radar aéreo: 278 pruebas aprobaron, una se omitió (conexión real a Esri) y dos fallaron porque se configuró un TXT que no corresponde a la huella del picking manual. El rechazo de identidad funcionó como está previsto. Al repetir por separado ambas pruebas con el perfil de 6.497 trazas identificado en `validacion_picking_manual_06028.md`, las dos aprobaron y verificaron la conservación de los archivos originales. La ejecución completa original no se debe describir como libre de fallos: las dos repeticiones utilizaron la configuración corregida. La segunda línea empleada para la prueba de superficie sigue siendo sintética y no valida una interpretación geológica multiperfil.
