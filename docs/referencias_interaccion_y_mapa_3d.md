# Referencias para el desarrollo 3D

El usuario indicó que SonarDZPRO incorporaba funciones inspiradas en OpendTect
para facilitar la interpretación, junto con un mapa base 3D. Esta preferencia
debe orientar los siguientes incrementos del visor, sin presentar como
implementadas funciones que todavía no existen en EchoDZPRO.

## Referencia SonarDZPRO v3.122

En `Modules/private/profileScene3D.m` se identificaron:

- Árbol Scene Layers con grupos, visibilidad y ajustes por elemento.
- Capas de perfiles, horizontes, trayectorias y marcadores, con opciones de
  opacidad y nombres.
- Exageración vertical, referencias espaciales, marcadores de cámara,
  mediciones y extracción de secciones.
- Controles descritos en la interfaz: arrastre central para orbitar, arrastre
  derecho para desplazar y rueda para zoom. La v0.60.0 de EchoDZPRO usa controles
  diferentes de VTK; aún no se ha validado su equivalencia de interacción.

No se encontró una mención literal a OpendTect en los archivos revisados, por
lo que la atribución de cada función específica queda pendiente de confirmación.
La documentación de OpendTect describe escenas con árbol propio y líneas
sísmicas 2D como elementos de visualización:
https://doc.opendtect.org/7.0.0/doc/od_userdoc/content/getting_started/system_overview.htm

## Mapa base

La referencia incluye un DEM Copernicus GLO-30/GLO-90, alternativa GeoTIFF
local, huecos NoData y textura con opacidad y calidad adaptativa. Los archivos
principales son `sceneDownloadDEM295.m`, `sceneLoadDEM294.m`,
`sceneTextureRender297.m` y `sceneBasemapQuality373.m`. El cargador
Copernicus registra EGM2008 como referencia vertical; no se debe extender esa
referencia a un DEM local sin evidencia.

`sceneBasemapRefs395.m` distingue referencias de adquisición y nivel de agua;
la opción de hacer seguir a la sísmica la superficie DEM es explícita. El
desarrollo deberá respetar esas distinciones, la procedencia, las licencias,
los huecos y el funcionamiento sin conexión. La preferencia previa del usuario
es utilizar Esri por defecto cuando haya CRS; no implica inventar alturas.

## Estado de EchoDZPRO

La v0.60.0 solo contiene navegación sobre un plano relativo, sin DEM, imagen
satelital, árbol de interpretación, cortinas ni superficies. Los próximos
incrementos deben añadir el mapa base y los controles de escena de forma
verificable, mantener 2D operativo y validar posiciones, referencias
verticales y geometría con datos reales antes de afirmar paridad.

## Repositorio público de OpendTect

El usuario aportó https://github.com/OpendTect/OpendTect como referencia.
El proyecto abierto declara GPLv3 o posterior y describe una aplicación C++
que utiliza Qt y OpenSceneGraph. Sus condiciones deben revisarse antes de
incorporar código o enlazar componentes. Documentación útil: árbol de escenas
https://doc.opendtect.org/7.0.0/doc/od_userdoc/content/getting_started/system_overview.htm
y navegación https://doc.opendtect.org/6.6.0/doc/od_userdoc/content/getting_started/mouse_controls.htm.
Se utilizan como referencias funcionales; no se ha integrado su código.
