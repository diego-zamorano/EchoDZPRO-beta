# v0.60.78 — recorte 3D por picking experimental

La acción contextual `Hide above by picking…` permite elegir el horizonte para una cortina o para las cortinas compatibles de una categoría. Se conserva la fuente, se mantienen sin recortar los intervalos sin picking completo y se informa de ellos. La derivada ofrece `Restore full curtain`. Las derivadas dependen de los datos y de la interpretación de la sesión y se invalidan al cambiar sus referencias.

Se comprobó en la interfaz de Windows con un perfil sísmico Dickson completo y su picking manual. Las conversiones de RSD tradicional/ClearVu, sísmica, GPR y radar aéreo se han ensayado con pruebas numéricas; también se ha verificado la preparación de un picking GPR real. Esto no acredita una validación integral con todos los archivos ni todos los modos de exportación.

El radar aéreo exige una referencia temporal coherente; no se supone que su delay sea corrección topográfica. SideVu es una vista en planta sin horizonte vertical validado y no admite esta operación. Las cortinas simplificadas aproximan la navegación; sigue abierto un fallo intermitente de OpenGL/WGL en pruebas de escenas complejas. El visor y el recorte son experimentales.
