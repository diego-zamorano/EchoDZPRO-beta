# v0.51 — visualización y navegación del GPR

Abrir el TXT y elegir View > GPR display settings. El eje inicial muestra tiempo instrumental en ns. El cursor indica la traza original, la muestra y la amplitud. Cada perfil mantiene su configuración durante la sesión. No se guarda en el proyecto. Reset restablece la vista instrumental al confirmar el diálogo.

El tiempo corregido es el tiempo instrumental menos el retardo del sistema indicado por el usuario. La estimación de profundidad requiere además una velocidad explícita en m/ns. Se calcula la mitad de la raíz cuadrada de la diferencia entre el cuadrado del recorrido total (velocidad por tiempo corregido) y el cuadrado de la separación entre centros de antena. Es una aproximación de reflector horizontal y medio homogéneo. Con separación cero se obtiene velocidad por tiempo dividido por dos. Las lecturas anteriores al tiempo cero o físicamente imposibles quedan sin profundidad. La vista no aplica una corrección estática a los datos, una migración ni una conversión de cota.

Controles de test_gpr_051.py: recorrido de 10 m con antenas separadas 6 m y profundidad esperada de 4 m. El intervalo de 348 ns del informe de Cipreses, página 13, representa 29,232 m con 0,168 m/ns y 10,44 m con 0,06 m/ns bajo la aproximación de separación cero. Ninguna velocidad se asigna automáticamente.

La distancia horizontal acumulada de A1 con el GPS geográfico del TXT es 692,665 m. Con el CSV proyectado de 1000 filas, la suma de segmentos horizontales da 722,301 m, coherente con el informe. El visor indica la referencia interna y mantiene 1002 trazas sin reasignar las filas del CSV. Las etiquetas de distancia conservan el espaciado visual por traza. Cuando faltan coordenadas o su referencia se muestra la posición de traza. La prueba de navegación usa la geometría del mapa sin solicitar teselas externas.

La guía de importación y el tratamiento de registros parciales se mantienen en validacion_v0_50.md.

## Regresión de Windows

894 pruebas aprobadas sin fallos ni omisiones en 210,33 s con Qt nativo. La prueba de A1 verifica los ejes, el cursor, la posición seleccionada desde el mapa, la conservación del zoom, los cambios de perfil y la huella del perfil. El kit sintético pasó tras extraer el ZIP. Los resúmenes de tres RSD, Dickson TXT y Cipreses TXT coincidieron entre el ejecutable y Python. Los archivos originales conservaron sus SHA-256. El control de A1 sobre el ejecutable es de lectura, no una prueba manual de aceptación del visor en otro PC.

ZIP Windows de 1028 archivos y 151379096 bytes. SHA-256 4d62bc87ef4b95f6f2a5c77afb7b7d9301629e3753b4bb24a1f558381e422724. Este apartado se adjunta en el ZIP de fuentes tras la compilación.
