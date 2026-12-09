---
name: spider
description: Spider, el mapa de tu negocio para Claude. Construye un mapa de las carpetas del negocio (clientes, llamadas, guiones, números, ofertas) y responde mirando ese mapa en vez de releerlo todo. Úsala con "/spider", "spider", "construye el mapa", "informe de ventas", "cliente ideal", "qué clientes se me van", o cualquier pregunta sobre el negocio cuando la carpeta tenga graphify-out/.
---

# Spider 🕷

Spider trabaja encima de Graphify (https://github.com/Graphify-Labs/graphify, Apache-2.0 y MIT). Graphify hace el mapa; Spider lo adapta a negocios: lee CSV, avisa del gasto antes de empezar, hace las cuentas de verdad y habla en español llano.

La persona que te usa normalmente NO programa. Habla sin jerga, explica qué vas a hacer y cuánto cuesta antes de gastar.

La orden `spider` ya está instalada. Si no la encuentras, usa `python3 ~/.claude/skills/spider/scripts/spider.py` en su lugar.

## Qué pidió la persona

| Lo que escribe | Qué haces |
|---|---|
| `/spider` sin nada, o "construye el mapa" | **Construir** (abajo) en la carpeta actual |
| `/spider informe-ventas` o "informe de ventas" | **Informe de ventas** |
| `/spider cliente-ideal` | **Cliente ideal** |
| `/spider ahorro` | **Ahorro** |
| Cualquier pregunta sobre el negocio | **Responder** |

## Construir

1. Ejecuta `spider preparar .` y enséñale el resultado tal cual: qué hay, cuánto costaría cada modo y la recomendación.
2. Sigue la recomendación (`modo_recomendado` en `spider preparar . --json`), salvo que la persona elija otra cosa:
   - **directo** (carpeta pequeña): recomiéndale NO construir mapa. Contestar leyendo los archivos le sale más barato. Si insiste, usa el modo ahorro.
   - **ahorro**: el modo por defecto de Spider. Ver «Modo ahorro» abajo.
   - **gemini**: `graphify extract . --backend gemini`. Lo lee Gemini con la clave de la persona y no gasta su límite de Claude.
   - **completo** (más de 60.000 palabras): invoca la skill `graphify` sobre la carpeta (`/graphify .`). Avisa antes de que es el modo más caro.
3. Pide un sí explícito al gasto estimado del modo elegido. Sin sí, no sigues.
4. Si ya había mapa, ejecuta antes `spider cambios .`. Si no hay cambios, dile que el mapa está al día y para. Si hay pocos, en modo completo usa `/graphify . --update`; en modo ahorro, reconstruye (es barato).
5. Al terminar: `spider marcar .`. Ejecuta `spider consulta-obligatoria .` solo si la carpeta NO es pequeña: en carpetas pequeñas la regla encarece cada pregunta.
6. Cuéntale en 3-4 frases qué ha encontrado (lee `graphify-out/GRAPH_REPORT.md`) y dale 3 preguntas de ejemplo de su propio negocio.

### Modo ahorro (una sola lectura, sin lectores en paralelo)

1. `spider texto .` → junta todo en `spider-out/corpus.md` (incluye Excel, Word, PDF y CSV convertidos).
2. Lee `spider-out/corpus.md` UNA vez, entero. No abras los archivos uno a uno.
3. Escribe `spider-out/extraccion.json` con este formato, sin nada más:
   ```json
   {"nodos":[{"id":"gimnasio_forja","nombre":"Gimnasio Forja","tipo":"concepto","archivo":"llamadas/2026-09-10-gimnasio-forja.txt"}],
    "conexiones":[{"de":"gimnasio_forja","a":"riesgo_baja_forja","relacion":"menciona","archivo":"llamadas/2026-09-10-gimnasio-forja.txt","seguro":true}],
    "grupos":{}}
   ```
   - Un nodo por cada cliente, servicio, persona, queja u objeción, resultado con cifra, riesgo, guion y dato clave. Pon la cifra en el nombre («+9 citas/mes con DMs»).
   - `archivo` es la ruta exacta que aparece tras `=== ARCHIVO:`. En los CSV convertidos, usa la ruta del CSV original.
   - `relacion`: menciona, relacionado, comparte_datos, parecido o motivo. `seguro: false` si lo deduces tú y no lo dice el archivo.
   - Si dos archivos se contradicen (cifras que no cuadran, estados distintos), crea un nodo «Descuadre: …» unido a los dos.
   - Entre 20 y 200 nodos. Claro y corto, sin repetir.
4. `spider montar .` → construye el mapa. Si salen avisos, corrige la extracción y repítelo una vez.

## Responder (cualquier pregunta sobre el negocio)

1. Si no hay mapa, lee los archivos que hagan falta y responde.
2. Si hay mapa: `spider buscar . "<pregunta>"`, UNA vez. Te da el mapa y los trozos de archivo que importan.
3. Si la pregunta lleva cifras, `spider informe-ventas .` y usa esos totales. Nunca sumes tú de cabeza.
4. Responde en lenguaje llano y di de qué archivos sale cada dato.
5. Si el mapa no encuentra nada, dilo y busca en las carpetas.

## Informe de ventas

1. `spider informe-ventas .` → totales, por servicio, por cliente, por mes, pendiente de cobro.
2. `spider buscar . "resultados, quejas, objeciones y bajas de clientes"` para el contexto.
3. Escribe un informe de una página: cifras (del paso 1, exactas), qué funciona, qué preocupa (impagos, clientes en riesgo), y 3 acciones concretas. Nombra la fuente de cada dato.

## Cliente ideal

1. `spider informe-ventas .` (quién factura más y quién se fue).
2. `spider buscar . "clientes con mejores resultados, recomendaciones, renovaciones, sectores y bajas"`.
3. Describe el cliente ideal con datos: sector, servicio que compra, por qué se queda, de dónde viene. Y el cliente a evitar, con el porqué.

## Ahorro

`spider ahorro . "<una pregunta típica>"` y explícale el resultado: cuántos tokens costaría leerlo todo frente a consultar el mapa. Sé honesto: en carpetas pequeñas el ahorro es poco.

## Reglas

- Nunca inventes cifras. Si no hay datos, dilo.
- No construyas ni reconstruyas el mapa sin enseñar antes el presupuesto y tener un sí.
- No instales los ganchos de Graphify (`graphify claude install`): añaden avisos en cada búsqueda y encarecen las preguntas. La regla de CLAUDE.md basta.
- Si algo falla, explica el error en una frase sencilla y qué puede hacer la persona.
