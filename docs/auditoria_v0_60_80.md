# v0.60.80 — identificación de modos RSD en 3D

La comprobación visual de la v0.60.79 en Windows, con `12MAR24-1523-01.RSD` completo, confirmó que se abre Traditional y que SideVu puede mostrarse junto a la cortina con el aviso de superposición aproximada. También mostró que las entradas Traditional y ClearVu se veían con el mismo nombre de archivo en el árbol. Esta versión antepone el modo al nombre original, tanto en las cortinas como en navegación, para que puedan distinguirse incluso con el panel estrecho.

Se conservan las pruebas y límites de la v0.60.79: los modos de una grabación comparten una identidad de origen, no una referencia vertical demostrada; SideVu es un plano aproximado. El comportamiento con dos RSD y sísmica se ensayó con 256 trazas por perfil, y la proyección de SideVu de `12MAR24-1523-01.RSD` se ensayó además con el archivo completo. El visor y la decodificación acústica legacy siguen siendo experimentales.

El menú contextual aún no reproduce todas las opciones de SonarDZPRO: faltan, entre otras, el control de tracks y etiquetas, posición vertical individual y retirada de una entrada de la escena. No se han modificado los archivos originales.
