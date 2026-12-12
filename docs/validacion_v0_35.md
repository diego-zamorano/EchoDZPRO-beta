# v0.35 - Control de trazas y procesamiento espacial

Control sobre ORIGINAL por RMS bajo/alto, recorte según umbral de amplitud, correlación con ejemplo y posición individual. La máscara excluye la traza como NaN. Las operaciones de dropout cubren solo corridas de ceros con dos vecinos válidos y no nulos. Se permite interpolar si se solicita ese modo y se supera la correlación mínima. Se exige que sea la primera capa. Quedan pendientes el detector completo de baja energía, la calibración y las variantes de la referencia. Los datos adquiridos no se modifican.

Los once operadores espaciales de SonarDZPRO coincidieron con MATLAB en las primeras 48 trazas de 3920 muestras del TXT de Dickson. Ventanas de seis trazas y 0,5 ms, ganancia máxima 3 y taper de 1 ms y cuatro trazas. La mediana es separable. Los cálculos locales incluyen vecinos fuera del bloque de visualización. El fondo requiere una pasada completa. Se probaron cortes, bordes y máscaras. El perfil debe caber en RAM y procesar grandes perfiles puede bloquear la interfaz. No se ha validado la fase de rendimiento.

Windows con TXT, RSD y referencia MATLAB. 745 pruebas aprobadas en 68,79 s, arranque y 19 casos Qt nativos aprobados.
