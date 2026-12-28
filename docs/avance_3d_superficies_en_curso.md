# Superficies 3D: control adicional en desarrollo

La triangulación con varias líneas excluye los triángulos cuyos tres vértices no compartidos proceden de una misma línea. Esto evita algunos rellenos dentro de curvas de un único perfil. Los puntos idénticos en XY y cota se consideran compartidos para conservar triángulos alrededor de cruces. No se promedian cotas contradictorias.

En desarrollo se añadió además un filtro que elimina las caras con una arista
entre dos vértices no compartidos y no consecutivos de la misma línea. Con
ello se evitan algunos atajos a través de curvas; los vértices compartidos en
intersecciones quedan exceptuados. Es una restricción conservadora y puede
dejar huecos adicionales. No sustituye una delimitación geológica ni evita
todos los triángulos no sustentados.

El control no identifica todos los huecos, no impide todos los triángulos no sustentados y no demuestra que dos interpretaciones correspondan al mismo reflector. La selección y la confirmación científica siguen siendo responsabilidad del usuario; la superficie es una interpolación visual. Tanto la API como la interfaz requieren al menos dos líneas de horizonte.

Se encontraron un picking sísmico manual y un picking GPR de otro perfil y medio. No constituyen evidencia de un mismo horizonte en perfiles independientes. Se ejecutaron 16 pruebas de superficies y horizontes, incluidas dos con navegación sísmica y un picking manual reales; la segunda línea en estas últimas es sintética. Otras 4 pruebas de horizontes multimodales pasaron con un RSD y un GPR reales. Las pruebas incluyen conservación de los originales. Se ejecutaron 11 pruebas unitarias y de interfaz adicionales durante el desarrollo. No se ha validado una superficie geológica real con varios perfiles.
