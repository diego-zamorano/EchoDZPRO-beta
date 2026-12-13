# Validación de EchoDZPRO v0.43.3

Ctrl + rueda cambia la escala horizontal y Shift + rueda cambia la vertical en coordenadas de pantalla. El punto de referencia es el cursor y se respetan los límites del perfil. Un paso amplía por 1.25 o reduce por 0.8. Se aceptan eventos de rueda con delta horizontal enviados por Windows al mantener Shift. Las pruebas incluyeron Traditional, SideVu y Seismics y comprobaron que se conserva la extensión del otro eje.

En Windows el selector en negrita midió 373 píxeles para el TXT de Dickson. Otros dos nombres de prueba produjeron 80 y 518 píxeles. La ventana puede restringir la anchura disponible y el texto completo aparece al dejar el cursor sobre el selector.

El eje de profundidad estimada muestra la velocidad de agua, o ambas velocidades y la traza de referencia si se usa un horizonte de fondo. Se comprobó la etiqueta por defecto de 1500 m/s y una conversión con agua a 1467.5 m/s y sedimento a 1725 m/s.

La barra izquierda agrupa paleta, mediciones, anotaciones y captura. La primera herramienta y el perfil comenzaron en la misma coordenada vertical (91 píxeles en la ventana de prueba). La capa seleccionada tiene fondo azul. El candado abierto se muestra en verde y el ojo tachado en naranja.

Pasaron 833 pruebas de regresión, el arranque gráfico y 17 pruebas seleccionadas en Qt nativo. Registros locales windows-0433.log y qt-0433.log.
