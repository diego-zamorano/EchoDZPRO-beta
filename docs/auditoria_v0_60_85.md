# EchoDZPRO 0.60.85

- Los mapas pequeño y grande muestran los waypoints de los perfiles compatibles con el sistema de coordenadas de la vista. Los del perfil activo conservan su color y los secundarios usan otro color contrastante.
- La exportación permite elegir el último waypoint añadido durante la sesión, todos los del archivo actual o todos los del proyecto. El nombre del archivo de origen se incluye en los datos exportados. Se avisa si hay waypoints sin georreferencia válida; no se inventan posiciones.
- El orden de creación entre perfiles no se almacena en los proyectos anteriores: tras abrirlos, la opción del último waypoint solo está disponible después de añadir uno durante la sesión actual.
- Pruebas de GUI y lectura de KMZ, GPX y Shapefile; prueba con canales SideVu combinados del RSD real 12MAR24-1523-01. Se respetan los datos originales. Alcance y limitaciones 3D: auditoría 0.60.83.
