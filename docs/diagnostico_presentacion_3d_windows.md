# Diagnóstico del visor 3D en Windows

- La v0.60.66 mostró un área negra con cuatro perfiles de Dickson y el mapa activados.
- La exportación de la misma escena, desde el proceso del usuario, sí contenía navegación, cortinas sísmicas, imagen Esri e indicador de orientación. Una comprobación del framebuffer por sí sola no valida la presentación en pantalla.
- Una prueba independiente del widget VTK nativo también mostró un área negra. El comando `python diagnostics/check_3d_screen.py`, ejecutado en un escritorio interactivo y sin ventanas superpuestas, comprueba la presentación real de una trayectoria sintética. En este equipo devolvió FAIL el 23 de diciembre de 2026. El resultado puede ser inconcluso si otra ventana tapa el visor.
- Un prototipo que compone en Qt el framebuffer fuera de pantalla mostró y rotó un perfil real a tamaño reducido. A pantalla completa quedó negro y apareció una violación de acceso durante otras pruebas. El prototipo no se integró, no es una solución validada y requiere investigación adicional de contextos gráficos y ciclo de vida.
- No se modificaron archivos de adquisición. No se produjo un ejecutable nuevo ni se considera resuelto el error. La aceptación exige comprobar imagen e interacción visibles en el ejecutable distribuible, con perfiles reales y la ventana maximizada, además de cierre y reapertura.
