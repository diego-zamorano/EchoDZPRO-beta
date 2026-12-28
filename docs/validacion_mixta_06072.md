# Escena mixta 3D: comprobación local

En Windows se ejecutó la prueba `test_real_mixed_curtains_keep_incompatible_vertical_frames_isolated` con archivos reales RSD Traditional, sísmica Bubbles TXT, GPR de Cipreses y radar aéreo ReflexW 99T/99R. Se utilizaron hasta 32 trazas por perfil. La escena se generó sin mapa base, cada modalidad mantuvo su referencia vertical, y se comprobó la conmutación de visibilidad, el encuadre, la exportación y lectura de la escena y los hashes de los archivos de adquisición. Resultado: **1 prueba aprobada**.

Esta prueba automatizada se ejecutó desde Python con VTK y no demuestra la visualización simultánea de referencias incompatibles en un mismo datum, ni valida todos los perfiles completos o una escena mixta en el ejecutable distribuible. El comportamiento de aislamiento es deliberado hasta que se establezcan referencias físicas compatibles.
