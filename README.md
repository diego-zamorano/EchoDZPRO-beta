# EchoDZPRO (beta)

**Desarrollado por Diego Zamorano y el Dr. Andrés Rivera, Universidad de Chile.**

EchoDZPRO es una aplicación para visualizar, procesar e interpretar perfiles geofísicos de sonar, sísmica acústica y radar. Está diseñada para trabajar con registros georreferenciados y explorar sus relaciones espaciales en vistas 2D y 3D.

**Versión actual: 0.66.** El programa se encuentra en fase beta y el visor 3D es experimental. Los resultados deben revisarse considerando las características de la adquisición y las limitaciones documentadas.

## Funciones principales

- Visualización de sonar RSD, perfiles de sísmica acústica y radar terrestre y aéreo, según los formatos y metadatos compatibles.
- Procesamiento mediante filtros y ganancias organizados en capas, con herramientas de control y edición de trazas.
- Interpretación de reflectores mediante picking manual y asistido, y gestión de horizontes.
- Consulta de recorridos y coordenadas en mapas, con herramientas de medición y anotación.
- Visor 3D experimental para explorar perfiles y terreno, con opciones de modelo de elevación e imagen satelital.
- Guardado de proyectos y exportación de productos de interpretación en los formatos compatibles con cada tipo de dato.

## Uso en Windows

Si ya dispones de la distribución para Windows, descomprime el ZIP completo y ejecuta **EchoDZPRO_v0.66.exe**. Conserva la carpeta `_internal` junto al ejecutable. No se necesita instalar Python ni MATLAB para usar esa distribución.

El código fuente de este repositorio es independiente de la distribución compilada. Para ejecutarlo o compilarlo desde el código se necesita Python **3.13.5 de 64 bits** y las dependencias indicadas en los archivos `requirements`. En Windows, `Start_EchoDZPRO.bat` prepara el entorno de ejecución y `Build_Windows.bat` genera una distribución con PyInstaller. El visor 3D utiliza las dependencias de `requirements-3d.txt`.

## Datos y resultados

Los archivos originales de adquisición deben conservarse: los proyectos `.echo` hacen referencia a ellos. Cuando se guarda una escena con un modelo de terreno, el recurso asociado debe mantenerse junto al proyecto.

El sistema de coordenadas, las velocidades de propagación y las referencias verticales influyen en los resultados y deben verificarse para cada estudio. La superposición visual de perfiles y terreno no establece por sí sola un datum común. La disponibilidad de formatos, exportaciones y herramientas depende del tipo de perfil y de los metadatos presentes.

Para los alcances y validaciones de la versión actual, consulta [la auditoría técnica](docs/auditoria_v0_66.md). Los avisos y licencias de terceros se encuentran en [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt) y en la carpeta [licenses](licenses/).

---

**English:** EchoDZPRO is a beta application for viewing, processing and interpreting sonar, acoustic seismic and radar profiles. It was developed by Diego Zamorano and Dr. Andrés Rivera, Universidad de Chile. Its 3D viewer is experimental; acquisition metadata, coordinate systems and vertical references must be verified for each survey.
