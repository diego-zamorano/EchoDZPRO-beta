# A/B de escena 3D compleja

Se ejecutaron dos tandas en orden inverso en procesos limpios de Windows, con diez ciclos como máximo por caso y geometría sintética. Cada ciclo crea el visor, verifica los estados aplicables y lo cierra. Las exportaciones comprueban integridad ZIP, hashes de capas y referencias; las entradas sintéticas se comparan antes y después. La captura de framebuffer respeta la marca de trabajo activo del visor. La GPU local es AMD Radeon Graphics; no se generalizan los resultados a otros equipos.

La tabla indica **ciclos completados / 10** en cada proceso. `AV` significa que, antes de iniciar el siguiente ciclo, se registraron un error de creación de contexto WGL y una violación de acceso nativa; no significa que los ciclos anteriores garanticen estabilidad. Los procesos con 10/10 salieron sin esos errores en su log.

| Caso | Primera tanda | Segunda tanda |
|---|---:|---:|
| Escena completa: DEM, alineación, agua, exportación multicapa y sustitución de DEM | 4/10, AV | 10/10 |
| Sin plano de agua | 10/10 | 3/10, AV |
| Sin sustitución de DEM ni segunda alineación fuera de cobertura | 5/10, AV | 10/10 |
| Exportar solo la cortina alineada, con agua presente | 10/10 | 10/10 |
| Sin exportación, con QThread ficticio | 2/10, AV | 10/10 |
| Solo DEM, sin alineación ni exportación | 10/10 | 10/10 |
| DEM y exportación, sin alineación | 10/10 | 10/10 |
| Sin DEM, con exportación de las capas iniciales | 10/10 | 10/10 |
| Agua presente pero excluida del ZIP | 3/10, AV | 10/10 |
| Exportar solo la capa de agua | 4/10, AV | 7/10, AV |
| Agua opaca desde el primer render | 10/10 | 3/10, AV |
| Agua con opacidad cero desde el primer render y luego oculta | 6/10, AV | 3/10, AV |

La variabilidad entre procesos impide atribuir el fallo a una única operación. Las pasadas con fallo sin agua y sin exportación indican que ninguna de las dos es condición necesaria en estas muestras. Que una variante pase diez ciclos tampoco demuestra que sea estable. `Sin exportación` omite tanto la preparación GUI de snapshots como el escritor, aunque conserva un QThread ficticio; `sin sustitución` también omite la segunda alineación, por lo que no separa esos dos factores. Los casos de exportación de capas seleccionadas preparan primero el snapshot de toda la escena y solo filtran las capas que recibe el escritor.

Los dos controles adicionales de aspecto del agua usan un parche exclusivo del arnés para fijar la opacidad antes del primer render: 100 % en el caso opaco y 0 % antes de ocultarla en el otro. No modifican el visor de producción. Ambos reproducen el fallo al menos una vez; estas pruebas no demuestran que la transparencia lo cause o lo resuelva.

Los arneses y logs están en `diagnostics/opengl_complex_ab_06074/`: `runner.ps1` y `runner_supplement.ps1` crean una carpeta nueva por ejecución; los resultados de esta ejecución son `run_1a88196b0eee4736a0739e7055d5e542/` y `supplement_a76ec5272b3f43b999c359545bed6def/`. Requieren las dependencias locales de pruebas y abren ventanas VTK. No se alteraron adquisiciones ni código de producción. La causa de la inestabilidad WGL continúa sin determinar.
