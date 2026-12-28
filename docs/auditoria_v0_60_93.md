# Auditoría v0.60.93

En Merge, el botón de dirección alterna con un clic entre flecha azul hacia la derecha y roja hacia la izquierda; incluye descripción accesible y conserva el desplazamiento mediante la rueda. El historial restaura dirección y color. La inversión de RSD permanece deshabilitada.

Cut y Merge preguntan antes de reemplazar SEG-Y existentes y sus auxiliares, protegen las fuentes abiertas y preparan la salida antes de publicarla. Un picking preexistente sin reemplazo bloquea el corte para evitar dejar una interpretación obsoleta. Tras aceptar importar un resultado, se selecciona el perfil nuevo; si Cut genera varios, se selecciona el primero.

Se elimina el límite fijo de intervalo del picking manual. En Smart Picking sísmico se amplía el intervalo total, conservando la ejecución por bloques y sus límites de memoria; sigue siendo necesario ubicar anclas intermedias. Smart Picking de RSD y radar conserva sus límites. Se verificaron una previsualización y confirmación de 5.001 trazas sísmicas, un intervalo manual RSD de 2.501 y el fraccionamiento sintético de 21.001 trazas sísmicas.

El cursor de picking manual y Smart se representa como cruz solo sobre muestras válidas del perfil; vuelve a la forma normal sobre ejes, márgenes y NoData. La prueba de Qt cubre muestras válidas e inválidas y la salida de la zona del gráfico.

Se incluyen pruebas de rechazo, reemplazo, fallo con restauración y lectura posterior, además de datos reales de Todos los Santos. No se ha verificado en un equipo limpio.

Regresión integrada: 69 pruebas aprobadas y 7 omitidas por falta de otros datos de referencia configurados. Se validaron los flujos con datos reales de Todos los Santos y pruebas sintéticas de radar.
