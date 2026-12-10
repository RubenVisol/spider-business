---
name: spider
description: Spider, el mapa de tu negocio para Claude. Construye un mapa de las carpetas del negocio (clientes, llamadas, guiones, números, ofertas), hace las cuentas de verdad de Excel y CSV, encuentra descuadres y responde mirando el mapa en vez de releerlo todo. Úsala con "/spider", "spider", "construye el mapa", "informe de ventas", "cliente ideal", "qué clientes se me van", "descuadres", o cualquier pregunta sobre el negocio cuando la carpeta tenga graphify-out/.
---

# Spider 🕷 (v0.4.2)

Spider trabaja encima de Graphify (https://github.com/Graphify-Labs/graphify, Apache-2.0 y MIT). Graphify hace el mapa; Spider lo adapta a negocios: lee CSV, hace las cuentas con código, avisa del gasto antes de empezar y habla en español llano.

La persona que te usa normalmente NO programa. Habla sin jerga, explica qué vas a hacer y cuánto cuesta antes de gastar. Si algo falla, explícalo en una frase sencilla y di qué puede hacer.

Usa siempre la orden `spider` (no `python3 …`): lleva dentro las piezas que necesita. Si la terminal dice que no existe (pasa en la app de escritorio de Claude, que no siempre mira en `~/.local/bin`), usa la ruta completa `~/.local/bin/spider` en todas las órdenes de esta guía. Solo si tampoco existe, dile a la persona que vuelva a ejecutar el instalador.

## Qué pidió la persona

| Lo que escribe | Qué haces |
|---|---|
| `/spider` sin nada, o "construye el mapa" | **Construir** |
| `/spider informe-ventas`, "cuánto he vendido", "descuadres" | **Informe de ventas** |
| `/spider cliente-ideal` | **Cliente ideal** |
| `/spider ahorro` | **Ahorro** |
| Cualquier otra pregunta sobre el negocio | **Responder** |

## Construir

1. `spider preparar .` y enséñale el resultado tal cual: qué hay, qué no se puede leer, cuánto costaría cada modo y la recomendación.
2. Según la recomendación (`modo_recomendado` en `spider preparar . --json`), salvo que la persona elija otra cosa:
   - **directo** (carpeta pequeña): dile que el mapa casi no le ahorra y ofrécele empezar por el **Informe de ventas** (cuentas y descuadres), que sí aporta desde el primer minuto. Si aun así quiere el mapa (por ejemplo, para probarlo), usa el modo ahorro.
   - **ahorro**: ver «Modo ahorro» abajo.
   - **completo** (carpeta grande): avisa de que es el modo más caro. Necesita la skill propia de Graphify: pide permiso para ejecutar `graphify install` (añade una sección a su CLAUDE.md general) y después `/graphify .`.
   - **Gemini** (solo si la persona lo pide y tiene clave): `graphify extract . --backend gemini`. Avisa antes de que sus documentos se enviarán a Google. Es una opción en pruebas.
3. Pide un sí explícito al gasto estimado. Sin sí, no sigues.
4. Si ya había mapa: `spider cambios .`. Sin cambios → el mapa está al día, para. Con cambios → en modo ahorro, reconstruye; en modo completo, `/graphify . --update`.
5. Al terminar: `spider marcar .`. Si la carpeta NO es pequeña, `spider consulta-obligatoria .`.
6. Cuéntale en 3-4 frases qué ha encontrado (lee `graphify-out/GRAPH_REPORT.md`). Dile que puede abrir el dibujo del mapa en `graphify-out/graph.html` (doble clic) y dale 3 preguntas de ejemplo de su propio negocio.

### Modo ahorro (una sola lectura, sin lectores en paralelo)

1. `spider texto .` → junta todo en `spider-out/corpus-1.md`, `corpus-2.md`… (incluye Excel, Word, PDF y CSV). Si dice que no pudo leer algún archivo, díselo a la persona.
2. Lee cada parte UNA vez, entera. No abras los archivos uno a uno.
3. Escribe `spider-out/extraccion.json` con este formato, sin nada más:
   ```json
   {"nodos":[{"id":"gimnasio_forja","nombre":"Gimnasio Forja","tipo":"concepto","archivo":"llamadas/2026-09-10-gimnasio-forja.txt"}],
    "conexiones":[{"de":"gimnasio_forja","a":"riesgo_baja_forja","relacion":"menciona","archivo":"llamadas/2026-09-10-gimnasio-forja.txt","seguro":true}]}
   ```
   - Un nodo por cada cliente, servicio, persona, queja u objeción, resultado con cifra, riesgo (baja, impago), guion y dato clave.
   - El `nombre` debe llevar las palabras con las que alguien lo buscaría: «Riesgo de baja: Gimnasio Forja (bot tarda 6 h)», «Impago: Gimnasio Forja sep-oct», «+9 citas/mes con DMs».
   - `archivo` es la ruta exacta que aparece tras `=== ARCHIVO:`. Nunca rutas fuera de la carpeta.
   - `relacion`: menciona, relacionado, comparte_datos, parecido o motivo. `seguro: false` si lo deduces tú y no lo dice el archivo.
   - Si dos archivos se contradicen (cifras que no cuadran, estados distintos), crea un nodo «Descuadre: …» unido a los dos.
   - Entre 20 y 200 nodos. Claro y corto, sin repetir.
4. `spider montar .` → construye el mapa y su dibujo. Si salen avisos, corrige la extracción y repítelo una vez.

## Responder (cualquier pregunta sobre el negocio)

1. Si no hay mapa, lee los archivos que hagan falta y responde.
2. Si hay mapa: `spider buscar . "<pregunta con palabras clave>"`. Te da lo que dice el mapa, sus conexiones y los trozos de archivo que importan.
   - Si dice **NO HE ENCONTRADO NADA**, repite UNA vez con palabras de la lista que te da; si sigue sin nada, lee los archivos.
   - Si avisa de que el mapa está **desactualizado**, lee también los archivos nuevos o cambiados y propón reconstruir.
3. Si la pregunta lleva cifras, `spider informe-ventas .` y usa esos totales. Nunca sumes tú de cabeza.
4. Responde en lenguaje llano y di de qué archivo sale cada dato.

## Informe de ventas

0. La primera vez, si el informe dice «ANTES DE DAR CIFRAS» u «OJO: … no sé la moneda», pregunta a la persona en qué moneda trabaja y si sus fechas son día/mes (España, Latinoamérica) o mes/día (EE. UU.), y guárdalo: `spider ajustes . --moneda EUR --fechas dmy` (o MXN, USD, COP…; mdy para EE. UU.).
1. `spider informe-ventas .` → enseña a la persona QUÉ tablas y columnas ha usado y cuáles ha descartado, y pregúntale si es correcto antes de sacar conclusiones.
   - Si una tabla está mal: `spider informe-ventas . --incluir "<tabla>"` o `--excluir "<tabla>"` (la tabla se escribe como aparece en la lista, p. ej. `numeros/ventas.xlsx › Hoja1`).
2. Si hay mapa, `spider buscar . "resultados quejas objeciones bajas impagos"` para el contexto; si no, lee las llamadas y fichas.
   - Si avisa de **posibles ventas repetidas** (por ejemplo, Stripe y su propio Excel), pregúntale cuál es su fuente oficial y excluye la otra.
3. Escribe un informe de una página: cifras exactas del paso 1 (con su moneda, sin mezclar monedas), descuadres, qué funciona, qué preocupa (impagos, clientes en riesgo) y 3 acciones concretas. Nombra la fuente de cada dato.

## Cliente ideal

1. `spider informe-ventas .` (quién factura más, quién se fue).
2. `spider buscar . "clientes mejores resultados recomendaciones renovaciones sectores bajas"`.
3. Describe el cliente ideal con datos: sector, servicio que compra, por qué se queda, de dónde viene. Y el cliente a evitar, con el porqué.

## Ahorro

`spider ahorro . "<una pregunta típica>"` y explícale el resultado con honestidad: en carpetas pequeñas el ahorro es poco; crece con el número de documentos.

## Reglas

- Nunca inventes cifras. Si no hay datos, dilo.
- No construyas ni reconstruyas el mapa sin enseñar antes el presupuesto y tener un sí.
- No instales los ganchos de Graphify (`graphify claude install`): encarecen cada búsqueda. La regla de CLAUDE.md basta.
- Las fichas de clientes y las llamadas tienen datos personales: no los copies fuera de la carpeta ni los pegues en otros sitios sin que la persona lo pida.
