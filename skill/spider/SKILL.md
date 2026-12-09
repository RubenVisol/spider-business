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

1. Ejecuta `spider preparar .` y enséñale el resultado tal cual: qué hay, qué se convierte, cuántos tokens costará.
2. Si sale el AVISO de carpeta pequeña, recomiéndale no construir aún y responder leyendo las carpetas directamente. Sigue solo si insiste.
3. Pide un sí explícito al gasto estimado. Sin sí, no sigues.
4. Ejecuta `spider cambios .`:
   - `primera_vez: true` → invoca la skill `graphify` sobre la carpeta actual (`/graphify .`).
   - Si no, y hay cambios → `/graphify . --update` (solo relee lo cambiado). Si no hay cambios, dile que el mapa ya está al día y para.
5. Al terminar: `spider marcar .` y `spider consulta-obligatoria .`, y después `graphify claude install` en la carpeta.
6. Cuéntale en 3-4 frases qué ha encontrado (los temas principales del informe `graphify-out/GRAPH_REPORT.md`) y qué puede preguntarte ahora, con 3 ejemplos de su propio negocio.

## Responder (cualquier pregunta sobre el negocio)

1. `graphify query "<pregunta>" --graph graphify-out/graph.json`.
2. Abre solo los archivos que señale, y solo las partes que hagan falta.
3. Si la pregunta lleva cifras, `spider informe-ventas .` y usa esos totales. Nunca sumes tú de cabeza.
4. Responde en lenguaje llano y di de qué archivos sale cada dato.
5. Si el mapa no encuentra nada, dilo y busca en las carpetas.

## Informe de ventas

1. `spider informe-ventas .` → totales, por servicio, por cliente, por mes, pendiente de cobro.
2. `graphify query "resultados, quejas, objeciones y bajas de clientes" --graph graphify-out/graph.json` para el contexto.
3. Escribe un informe de una página: cifras (del paso 1, exactas), qué funciona, qué preocupa (impagos, clientes en riesgo), y 3 acciones concretas. Nombra la fuente de cada dato.

## Cliente ideal

1. `spider informe-ventas .` (quién factura más y quién se fue).
2. `graphify query "clientes con mejores resultados, recomendaciones, renovaciones, sectores y bajas" --graph graphify-out/graph.json`.
3. Describe el cliente ideal con datos: sector, servicio que compra, por qué se queda, de dónde viene. Y el cliente a evitar, con el porqué.

## Ahorro

`spider ahorro . "<una pregunta típica>"` y explícale el resultado: cuántos tokens costaría leerlo todo frente a consultar el mapa. Sé honesto: en carpetas pequeñas el ahorro es poco.

## Reglas

- Nunca inventes cifras. Si no hay datos, dilo.
- No construyas ni reconstruyas el mapa sin enseñar antes el presupuesto y tener un sí.
- Si algo falla, explica el error en una frase sencilla y qué puede hacer la persona.
