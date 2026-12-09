# 🕷 Spider — el mapa de tu negocio para Claude

Cada vez que le preguntas algo a Claude sobre tu negocio, vuelve a leer tus documentos desde cero o, peor, te contesta en genérico porque no los ha mirado. **Spider** hace un mapa de tus carpetas (clientes, llamadas, guiones, números, ofertas) para que Claude encuentre lo que importa sin releerlo todo.

Está pensado para emprendedores que **no programan**: se instala con una línea y se maneja hablando en español.

> Spider funciona encima de [Graphify](https://github.com/Graphify-Labs/graphify), un proyecto de código abierto muy conocido. Graphify hace el mapa; Spider lo adapta a un negocio. Ver [NOTICE](NOTICE).

## Qué añade Spider a Graphify

| Problema de Graphify | Lo que hace Spider |
|---|---|
| Lanza varios lectores en paralelo y cada uno arranca con su propio paquete de instrucciones: caro aunque tengas pocos documentos | **Modo ahorro**: una sola lectura de todo, sin lectores en paralelo |
| Para consultar el mapa hacen falta varios pasos | `spider buscar` da el mapa y los trozos de archivo que importan en un solo paso |
| No lee archivos CSV (las exportaciones de tu CRM, Stripe o Meta) | Los convierte para que entren en el mapa |
| No te dice cuánto vas a gastar antes de empezar | Te da un presupuesto de tokens y espera tu sí |
| El mapa no hace cuentas | `/spider informe-ventas` suma tus Excel y CSV de verdad |
| Construye el mapa aunque no haga falta | Te avisa si tu carpeta es tan pequeña que no compensa |
| Las actualizaciones no siempre detectan bien qué cambió | Guarda una foto de tus archivos y solo actualiza si algo cambió |
| Claude no siempre mira el mapa | Deja escrita la regla de mirarlo antes de responder |
| Instrucciones largas y en inglés | Todo en español llano |

## Instalar (Mac o Linux)

Abre la Terminal, pega esto y pulsa Enter:

```bash
curl -fsSL https://raw.githubusercontent.com/RubenVisol/spider-negocio/main/instalar.sh | bash
```

Necesitas tener [Claude Code](https://claude.com/claude-code) instalado.

## Usar

1. Pon los documentos de tu negocio en una carpeta, por ejemplo con estas subcarpetas: `clientes`, `llamadas`, `guiones`, `numeros`, `ofertas`.
2. Abre Claude Code en esa carpeta y escribe `/spider`.
3. Spider te dirá qué ha encontrado y cuánto costará el mapa. Si dices que sí, lo construye.
4. Después pregunta lo que quieras:
   - `/spider informe-ventas`
   - `/spider cliente-ideal`
   - «¿Qué clientes están a punto de irse y por qué?»
   - «¿Qué guion me ha funcionado mejor?»

¿Quieres probar antes con datos de mentira? Abre Claude Code en la carpeta `ejemplo-negocio` de este repositorio.

## Los cuatro modos

Spider mira tu carpeta y te recomienda uno:

| Modo | Cuándo | Qué hace |
|---|---|---|
| Directo | Menos de 20.000 palabras | No construye mapa: Claude lee tus archivos directamente, que sale más barato |
| Ahorro | Hasta 60.000 palabras | Claude lo lee todo una vez y escribe el mapa él mismo |
| Gemini | Si tienes clave de Gemini | Lo lee Gemini y no gasta tu límite de Claude (experimental, sin probar aún) |
| Completo | Más de 60.000 palabras | El método original de Graphify, con lectores en paralelo |

## Lo que hemos medido de verdad

Probado el 9 de diciembre de 2026 con un negocio inventado (15 archivos, unas 1.400 palabras) en Claude Code:

- **Construir el mapa con el método original de Graphify** costó 133.453 tokens de entrada. Casi todo era coste fijo de los lectores, no de los documentos.
- **Con el modo ahorro** (calculado, aún sin medir en Claude Code), el mismo mapa necesita leer unos 2.300 tokens de documentos y escribir unos 2.500 de mapa, más el coste fijo de abrir tu conversación.
- **Lo que más pesa en cada pregunta es tu propia instalación de Claude Code**: cada conector y cada skill que tienes instalados se cargan siempre. En nuestra prueba, unos 100.000 tokens antes de leer nada.

## Sé honesto contigo: lo que cuesta y lo que no hace

- **Construir el mapa gasta tokens de tu cuenta una vez.** Spider te dice cuántos antes de empezar. Después, cada pregunta es mucho más barata.
- **Con pocos documentos no compensa.** Si tu carpeta tiene menos de unas 20.000 palabras, Claude puede leerla entera. Spider te lo avisa.
- **Claude decide en última instancia.** La regla de mirar el mapa está escrita, pero un asistente de IA no es una máquina exacta.
- **Tus datos no salen de tu ordenador** más allá de lo que ya lee tu propio Claude.

## Licencia

MIT. Hecho por [Rubén Visol](https://instagram.com/rubenvisol) · masdeals.ai
