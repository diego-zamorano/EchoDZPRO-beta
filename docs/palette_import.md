# Importar paletas RGB

En el botón Palette, selecciona **Import palette...**, elige un archivo JSON o CSV y asigna un nombre. La paleta aparece en el selector y queda guardada para el usuario de Windows, también después de cerrar el programa. No sustituye paletas existentes. Con **Block Palette** activado la importación permanece deshabilitada.

Se usan tablas de **256 colores**, desde la menor intensidad hasta la mayor. Cada color tiene tres enteros RGB entre 0 y 255. La inversión se controla en el programa; no incluyas un canal alfa. Las paletas solo modifican la visualización, no las amplitudes originales.

El JSON puede ser directamente una lista de 256 tripletas, como `[[0,0,4],[1,0,5], ...]`, o un objeto `{"format":"EchoDZPRO RGB palette","version":1,"name":"Mi paleta","colors":[...]}`. Los puntos suspensivos son ilustrativos y no son JSON válido: el archivo real debe incluir las 256 tripletas.

El CSV contiene 256 filas `R,G,B` o `index,R,G,B`; en este último caso los índices deben ir del 0 al 255, en orden. Se admite una primera fila de encabezados. El archivo [ejemplo_paleta_inferno.csv](ejemplo_paleta_inferno.csv) contiene una tabla completa. RGB en CSV es un formato de intercambio sencillo, no se afirma que sea compatible con todas las variantes de programas externos.

Inferno viene incorporada con la tabla RGB de la referencia proporcionada. Su selección no ajusta por sí sola el contraste ni aplica una proyección del lecho; utiliza los controles de contraste habituales. En Windows, las paletas importadas se guardan en `%APPDATA%\EchoDZPRO\Palettes`. Copia esa carpeta para transferirlas a otro equipo.
