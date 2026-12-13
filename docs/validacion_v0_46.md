# Auditoría de interfaz v0.46

Resultado acumulado final en Windows con Qt offscreen, 853 pruebas aprobadas sin omisiones en 131,81 s. Registro local windows-046.log.

La base v0.45 pasó 851 pruebas en Windows con Qt offscreen. En Qt nativo se reprodujo la acumulación de menús del mapa. Cada apertura dejaba un QMenu adicional asociado al mapa. Tras tres cierres había tres objetos. Se añadió liberación diferida al salir del menú, del diálogo de créditos y de la configuración de migración.

En Windows pasaron 102 casos en 55,99 s en test_gui_046, test_qt_main, test_close_job_044, test_multi_txt_map y test_startup_palette_sync. El registro local es qt-046.log. Incluyen deshacer y rehacer, Enter, Escape, navegación, rueda por eje, arrastre, selección de perfiles, mapas y cierre con tareas en curso.

La prueba de ciclo repite tres veces los diálogos y exige que el número de objetos vuelva al inicial al procesar eliminaciones diferidas. La otra prueba solicita tamaños de 900 × 520, 1600 × 900 y 1100 × 650, comprueba el espacio de visualización, cancela Smart Picking, cambia desde edición manual a SideVu y sísmica y comprueba el cierre de temporizadores. Se usan perfiles de demostración y se omiten las solicitudes de teselas en esos dos casos. La cobertura corresponde a esta instalación de Windows. La aceptación científica y el ensayo en equipo limpio siguen pendientes.
