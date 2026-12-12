# Visor 2D y navegación v1.07

- Profile: samples × traces, originales inmutables. Los centros de píxel coinciden con las coordenadas de muestras cuando el eje es uniforme creciente; bordes a medio intervalo.
- Traditional/ClearVu: profundidad u OWT/TWT disponibles; Seismics: TWT; SideVu: rango oblicuo horizontal, trazas ascendentes. Eje longitudinal distancia o tiempo de adquisición uniforme, si existe; de lo contrario posición 0-based.
- No se presupone intervalo de una única muestra, regularidad de GPS o datum. Ejes irregulares/decrecientes o incompletos se muestran como índices con aviso (no rectificación ni interpolación).
- Render por ventana: selecciona muestras representativas de celdas de visualización equiespaciadas; al alcanzar suficiente zoom se muestra cada muestra de la ventana. El rectángulo describe la extensión de la ventana; cada píxel de la vista reducida es aproximado. No sustituye el raster original.
- Límite predeterminado 1024 × 2048, matriz float64 de salida hasta 16 MiB. Máscaras NoData trasladadas a NaN. Contraste fijo basado en overview, no estadística global. Eventos de rango agrupados por temporizador de 35 ms; sin workers, se cancela al cerrar.
- Scroll y arrastre delegados en ViewBox, flechas con foco en gráfico; Stretch +/− magnifica o reduce un eje sin afectar el otro. Zoom/pan acotados, vista por canal en sesión. Reset vuelve a extensión completa.
- Las pruebas de Python validan cálculos y matrices de salida, no apariencia en pantalla. Qt aún pendiente; no se certifica manejo de eventos, transparencia NaN ni renderizado. La prueba Dickson utiliza adaptador de test, no lector de producción. RSD real sigue en preflight; decodificación v1.10–1.11. No se agrega radar ni 3D.
