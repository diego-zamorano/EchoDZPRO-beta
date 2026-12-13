# v0.53 — horizontes de georradar

## Referencias y alcance

Se usa el tiempo instrumental de ida y vuelta en ns. El valor no incluye compensación de tiempo cero, separación de antenas ni velocidad. La vista puede aplicar esas correcciones en los ejes. Todos los horizontes GPR tienen rol de horizonte, incluido P1. La clave conserva la identidad de la fuente, el canal y el registro original. Una traza sin punto se representa mediante NaN. Los proyectos anteriores con catálogo nulo de GPR se abren con un primer horizonte vacío. La exportación de interpretación GPR se reserva para v0.54.

## Seguimiento

Manual interpola entre anclas y comprueba el soporte de las muestras. Smart Picking usa extremos de la señal con polaridad automática o elegida y penaliza saltos respecto de la guía lineal entre anclas. La búsqueda se limita por defecto a ocho muestras a cada lado de la guía. En A1 equivale a 100 ns a cada lado. El radio es configurable y no representa incertidumbre estadística. El suavizado respeta anclas y se interrumpe ante huecos o saltos de identificador. No se extrapolan extremos. Cada segmento admite hasta 4000 trazas y 16 millones de muestras. La primera pulsación de Enter propone el recorrido, la segunda lo acepta y Esc lo descarta. Las propuestas sin soporte no borran interpretaciones anteriores.

## Evidencia

Se ensayó un reflector negativo curvo con un reflector positivo más intenso fuera de la banda, una traza incompleta e intervalos de 2 y 12,5 ns. Se comprobó una tolerancia de 0,55 muestras, la procedencia de anclas y puntos detectados, la previsualización sin mutación, cancelar, deshacer y rehacer. Dos horizontes manuales se guardaron y releyeron en .echo y .epick. Se rechazó una geometría modificada.

En A1 se aplicó Dewow seguido de eliminación de fondo. Se eligieron anclas de prueba con el máximo absoluto entre los índices 40 y 179 en las columnas 50 y 75. La propuesta de la interfaz se comparó con el mismo detector sobre la matriz completa procesada. Se cambiaron tiempo cero, velocidad y separación y se comprobó la curva en tiempo instrumental y su recuperación al reabrir. No hay una interpretación externa de referencia para atribuir precisión geológica al trazado ni se declara equivalencia con MATLAB.

## Entrega Windows x64

Con Python 3.13.5 y Qt nativo se completaron 920 pruebas en 358,97 s sin fallos ni omisiones. Se ejecutaron además los cinco casos del módulo de radar ampliado, incluido el catálogo anterior nulo y el rechazo de ms. PyInstaller 6.12.0 generó el paquete. Se verificaron la integridad ZIP, la demostración extraída, la apertura de la interfaz y el seguimiento sintético en ns. Los resultados de lectura en JSON del ejecutable coincidieron con los de las fuentes para A1, Dickson y tres RSD. Los cinco SHA-256 originales se conservaron. No se probó esta entrega en otro PC.
