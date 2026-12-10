# 🕷 Spider — el mapa de tu negocio para Claude

Cada vez que le preguntas algo a Claude sobre tu negocio, vuelve a leer tus documentos desde cero, o te contesta en genérico porque no los ha mirado. Cuantos más documentos tienes, más tokens quema releyéndolos.

**Spider** hace un mapa de tus carpetas (clientes, llamadas, guiones, números, ofertas) para que Claude vaya directo a lo que importa. Además hace las **cuentas de verdad** de tus Excel y CSV y te avisa de los **descuadres**.

Pensado para emprendedores que no programan: se instala con una línea y se maneja hablando en español.

> Spider funciona encima de [Graphify](https://github.com/Graphify-Labs/graphify), un proyecto de código abierto muy conocido. Graphify hace el mapa; Spider lo adapta a un negocio. Ver [NOTICE](NOTICE).

## Qué añade Spider a Graphify

| Graphify | Spider |
|---|---|
| No lee archivos CSV (las exportaciones de tu CRM, Stripe o Meta) | Los lee y los mete en el mapa |
| El mapa no hace cuentas | `informe-ventas` suma Excel y CSV con código: formato español (1.490 €, 15/09/2026), varias monedas sin mezclarlas, cobros fallidos y devoluciones aparte, y te enseña qué tablas ha usado antes de sumar |
| — | Detecta descuadres entre tus resúmenes y tus ventas |
| Construye el mapa con varios lectores en paralelo: caro aunque tengas pocos documentos | **Modo ahorro**: una sola lectura, sin lectores en paralelo |
| Consultar el mapa lleva varios pasos | `spider buscar`: mapa, conexiones y trozos de archivo en un paso, buscando por ideas («¿qué clientes se me van?») y no solo por palabras exactas |
| Presupuesto en inglés y sin cifras de coste | Presupuesto en español de cada modo, antes de gastar nada |
| Instrucciones en inglés | Todo en español llano |

## Instalar (Mac o Linux)

Necesitas [Claude Code](https://claude.com/claude-code) (requiere un plan de pago de Claude). Abre la Terminal, pega esto y pulsa Enter:

```bash
curl -fsSL https://raw.githubusercontent.com/RubenVisol/spider-business/main/instalar.sh | bash
```

No hace falta git. Si algo falla, el instalador te dice qué ha pasado. En Windows, de momento, solo funciona dentro de WSL.

## Usar

0. Puedes usarlo desde la Terminal (`claude`) o desde la **app de escritorio de Claude, pestaña Code**, abriendo la carpeta de tu negocio.
1. Pruébalo primero con el negocio inventado que se instala en tu carpeta personal: `cd ~/Spider-ejemplo && claude "/spider"`.
2. Para tu negocio, abre Claude Code en la carpeta de tu negocio y escribe `/spider`. Te dirá qué ha encontrado, cuánto costaría el mapa y qué te recomienda.
3. Pregunta lo que quieras:
   - `/spider informe-ventas`
   - `/spider cliente-ideal`
   - «¿Qué clientes están a punto de irse y por qué?»
   - «¿Quién no me ha pagado?»
   - «¿Qué guion me ha funcionado mejor?»

## Los modos

| Modo | Cuándo | Qué hace |
|---|---|---|
| Directo | Menos de 20.000 palabras | No construye mapa: Claude lee tus archivos directamente, que sale más barato. Empieza por el informe de ventas |
| Ahorro | Hasta 60.000 palabras | Claude lo lee todo una vez y escribe el mapa él mismo |
| Completo | Más de 60.000 palabras | El método original de Graphify, con lectores en paralelo |
| Gemini (beta) | Solo si lo pides y tienes clave | Lo lee Gemini y no gasta tu límite de Claude, pero tus documentos van a Google |

## Lo que hemos medido de verdad

Prueba del 9 de diciembre de 2026, con un negocio inventado (15 archivos, unas 1.400 palabras) en Claude Code:

- Construir el mapa con el método original de Graphify costó **133.453 tokens**, casi todo de coste fijo. Por eso existe el modo ahorro.
- Lo que más pesa en cada pregunta suele ser tu propia instalación de Claude Code: cada conector y cada skill instalados se cargan siempre. En nuestra prueba, unos 100.000 tokens antes de leer nada. Limpiarlo ahorra más que cualquier mapa.
- El ahorro del mapa crece con el número de documentos. Con pocos documentos es pequeño, y Spider te lo dice.

## Cuándo NO usar Spider

- Si tus documentos caben en un **Proyecto de Claude** o en **NotebookLM** y te basta con preguntar, súbelos allí: no hay que instalar nada.
- Si no usas Claude Code ni quieres abrir la Terminal.

## Tus datos

Spider no envía tus datos a ningún sitio por su cuenta: todo se guarda en tu carpeta (`spider-out/` y `graphify-out/`). Pero lo que Claude lee lo procesa Anthropic, como en cualquier conversación con Claude, y en el modo Gemini, Google. Las fichas de clientes y las llamadas suelen tener datos personales: trátalas como lo harías con cualquier otro programa.

## Para quien programa

- Pruebas: `python3 tests/test_spider.py`
- Graphify fijado en la versión 0.9.129 (Spider usa piezas internas suyas).
- Orden `spider diagnostico .` para comprobar la instalación.

## Licencia

MIT. Hecho por [Rubén Visol](https://instagram.com/rubenvisol) · masdeals.ai
