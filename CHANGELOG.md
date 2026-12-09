# Cambios

## v0.3 (9 dic 2026) — arreglos tras dos auditorías independientes
- Cuentas: formato español (1.490 · 1.234,56 · 15/09/2026), varias monedas sin mezclar, cobros fallidos y reembolsos aparte, devoluciones aparte, celda vacía = «sin dato» (no «pendiente»), cabecera aunque haya un título encima, filas TOTAL ignoradas.
- El informe enseña qué tablas y columnas ha usado y cuáles ha descartado; opciones --incluir y --excluir.
- Las hojas se clasifican por su propio nombre (una hoja «Ventas» dentro de «ventas-y-gastos.xlsx» ya cuenta).
- Detección automática de descuadres entre resúmenes y ventas.
- Búsqueda por ideas (sinónimos: irse/baja/riesgo, impago/sin cobrar…), con conexiones del mapa, aviso claro cuando no encuentra nada y aviso de mapa desactualizado.
- Ningún fallo silencioso: errores de Graphify visibles, «ahorro» no mide búsquedas vacías.
- Seguridad: nunca lee rutas fuera de la carpeta; se niega a trabajar en la carpeta personal o en la raíz.
- Modo ahorro en trozos de 7.000 palabras (tope de lectura de Claude Code) y lista de archivos que no pudo leer.
- .graphifyignore protege los archivos internos de Spider (no se lee todo dos veces).
- Informe del mapa en español y dibujo del mapa (graph.html).
- Gemini ya no se recomienda solo; aviso de que los documentos van a Google.
- Instalador sin git, con Graphify fijado (0.9.129), errores explicados, ejemplo en ~/Spider-ejemplo y comprobación final.
- Pruebas automáticas (tests/test_spider.py).

## v0.2 (9 dic 2026)
- Modo ahorro: el mapa se construye con una sola lectura, sin lectores en paralelo.
- `spider buscar`: consulta el mapa y devuelve los trozos de archivo relevantes en un paso.
- Recomendación de modo (directo, ahorro, Gemini, completo) según el tamaño de la carpeta.
- En carpetas pequeñas ya no se instala la regla de consulta obligatoria.
- Ya no se instalan los ganchos de Graphify, que encarecían cada búsqueda.
- Presupuesto recalibrado con una prueba real (133.453 tokens en modo completo).
- Lee Word y PDF en modo ahorro.

## v0.1 (9 dic 2026)
- Primera versión: CSV, presupuesto, control de cambios, informe de ventas, regla de consulta y manual en español.
