# v0.60.34 — Actualización de escena 3D desde 2D

El botón ↻ del visor conectado solicita una reconstrucción a partir del proyecto 2D actual. La preparación es cancelable y conserva el visor anterior hasta que el nuevo proceso comunica que está listo. Si la preparación, el inicio del proceso o la selección de parámetros fallan o se cancelan, el visor anterior permanece abierto. La selección explícita SideVu se solicita de nuevo para elegir la grabación y su fondo.

Antes de actualizar, un diálogo advierte que cámara, terreno, mediciones, superficies y demás trabajo creado solo en el visor 3D no se transfieren; es posible exportar la escena previamente. La reconstrucción emplea temporalmente dos procesos y puede requerir más memoria y GPU. El mensaje de listo confirma el arranque del proceso y su render inicial, no una validación visual del compositor o de la interpretación científica.

Las pruebas cubren confirmación, espera, sustitución al estar listo, cancelación, error de preparación, error al iniciar, cierre durante preparación y flujo mixto con RSD y sísmica reales y ambos lados SideVu. Se comprobó la conservación de los hashes de los originales. El visor y las superficies continúan siendo experimentales.
