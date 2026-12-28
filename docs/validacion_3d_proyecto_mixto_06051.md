# Proyecto mixto 3D con adquisiciones reales

La prueba `test_scene3d_real_mixed_project.py` preparó una sola escena con
las primeras 32 trazas de cuatro adquisiciones reales: RSD Traditional,
sísmica Bubbles de Dickson, GPR terrestre y radar aéreo CIPRE de ReflexW. Los
archivos pertenecen a zonas distintas y se combinaron únicamente para probar
la aplicación, no porque representen una misma geología. Para el radar aéreo
se usó la zona UTM 18 Sur indicada durante el proyecto.

La prueba comprobó que las cuatro trayectorias y cortinas estuvieran presentes,
la transformación horizontal inversa respecto de sus coordenadas originales,
la selección de cada cortina con aislamiento de las referencias verticales
incompatibles, y la conservación de visibilidad y advertencias al exportar y
reabrir la escena. Los hashes del RSD, TXT, GPR y pareja 99T/99R no cambiaron.
La prueba final aprobó en Windows con VTK nativo.

También se transfirió esa escena mixta reducida al proceso 3D del ejecutable
portable 0.60.51: respondió READY y cerró normalmente, sin cambio en los cinco
hashes de los archivos fuente. Esta última comprobación cubre transferencia y
ciclo de vida; no prueba visualmente cada capa del ejecutable empaquetado.

Para la geometría de ensayo se usaron 1.500 m/s en sísmica y 0,168 m/ns para
radar; el cero temporal del GPR no se estableció y el radar aéreo conserva su
eje instrumental. El resultado no valida velocidades, profundidad física,
alineación vertical ni interpretación geológica. No se solicitó imagen de red.
La prueba se añadió después de crear el ZIP de la 0.60.51.
