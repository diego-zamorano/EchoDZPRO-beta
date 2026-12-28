# v0.60.27 — SideVu en proyectos 3D mixtos

En View > 3D viewer with SideVu projection se elige una grabación SideVu cargada sin cambiar el perfil 2D activo. Se conservan ambos canales y, si están disponibles, se ofrece elegir el fondo registrado o un horizonte de la misma grabación. El visor 3D normal conserva su flujo previo. La selección es cancelable y no modifica los datos originales. La proyección se sigue representando en un plano relativo aproximado, no como batimetría medida ni como una cota conocida. Las reglas de exclusión de referencias verticales siguen vigentes.

Se verificó con un RSD real y un TXT sísmico real, con ambos canales SideVu, cortinas sísmica/sonar, cancelación, hashes de los originales y render VTK local. Para un canal SideVu que no está activo se utiliza el contraste por canal de la proyección, no el contraste de un perfil diferente.

Esta entrega es experimental; no sustituye la aceptación visual del usuario ni la comprobación en otro equipo. La versión empaquetada no ha recibido una prueba manual de proyecto mixto.
