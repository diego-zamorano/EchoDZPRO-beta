# v0.60.75 — control de ventana 3D

La ventana principal del visor 3D y el visor de escenas guardadas solicitan el botón nativo de maximizar/restaurar de Windows. La apertura inicial sigue usando la vista maximizada y el cierre del visor conserva la escena durante la sesión como antes. La prueba automatizada de ambas ventanas y navegación de cámara pasó en Windows con VTK.

El error WGL/violación de acceso en secuencias complejas sigue sin una causa confirmada. Las comparaciones de limpieza y destrucción de ventanas también lo reprodujeron; no se ha integrado una solución sin validar. La versión sigue siendo experimental. Véanse `ab_escena_compleja_vtk_06074.md` y `ab_limpieza_ventanas_vtk_06074.md`.
