#!/usr/bin/env python3
"""Spider 🕷 — el mapa de tu negocio para Claude, encima de Graphify.

Órdenes (en la carpeta del negocio usa "."):
  preparar <carpeta>               qué hay, cuánto costaría el mapa en cada modo y cuál te recomiendo
  informe-ventas <carpeta>         cuentas exactas de tus Excel y CSV (+ descuadres). Opciones:
                                     --incluir "<tabla>"  --excluir "<tabla>"  --json
  texto <carpeta>                  (modo ahorro) junta los documentos en spider-out/corpus-N.md
  montar <carpeta>                 (modo ahorro) construye el mapa desde spider-out/extraccion.json
  buscar <carpeta> "pregunta"      consulta el mapa y saca los trozos de archivo que importan, en un paso
  cambios <carpeta>                qué archivos han cambiado desde el último mapa
  marcar <carpeta>                 guarda la foto de los archivos (al terminar de construir)
  ahorro <carpeta> "pregunta"      compara leerlo todo frente a consultar el mapa
  consulta-obligatoria <carpeta>   escribe en CLAUDE.md la regla de empezar por el mapa
  ajustes <carpeta> --moneda MXN --fechas mdy   moneda por defecto y orden de las fechas (dmy o mdy)
  diagnostico <carpeta>            comprueba que todo está bien instalado

Basado en Graphify (https://github.com/Graphify-Labs/graphify), licencias Apache-2.0 y MIT.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tablas  # noqa: E402

VERSION = "0.4.1"
SALIDA = "spider-out"
TEXTO = {".md", ".mdx", ".txt", ".rst", ".html", ".vtt", ".srt"}
OFFICE = {".docx", ".xlsx", ".pdf"}
TABLAS = tablas.TABLAS
MEDIOS = {".mp3", ".wav", ".m4a", ".mp4", ".mov", ".png", ".jpg", ".jpeg", ".webp", ".heic", ".gif"}
IGNORAR = {SALIDA, "graphify-out", ".git", "node_modules", "__pycache__", ".venv"}
NO_NEGOCIO = {"CLAUDE.md", "AGENTS.md", ".graphifyignore"}

# Coste fijo de una construcción en Claude Code, calibrado con una prueba real (9 dic 2026):
# 15 archivos y ~1.400 palabras gastaron 133.453 tokens de entrada en el modo completo de Graphify.
TOKENS_MANUAL = 60000
TOKENS_POR_TANDA = 40000
ARCHIVOS_POR_TANDA = 15
TOKENS_ABRIR_CONVERSACION = 20000  # lo que cuesta abrir Claude Code "limpio"; con muchos conectores, más
PALABRAS_MINIMAS = 20000
PALABRAS_AHORRO = 60000
PALABRAS_POR_TROZO = 5000  # la herramienta de lectura de Claude Code tiene un tope por archivo
GRANDE = 20 * 1024 * 1024  # para archivos de más de 20 MB, la foto usa tamaño y fecha

# Sinónimos para buscar por ideas y no solo por palabras exactas
SINONIMOS = {
    "baja": ["baja", "irse", "cancelar", "dejar", "riesgo", "queja", "descontento", "ultimatum", "perder"],
    "irse": ["baja", "riesgo", "queja", "cancelar"],
    "riesgo": ["riesgo", "baja", "queja", "impago", "problema"],
    "impago": ["impago", "sin cobrar", "pendiente", "deuda", "cobro", "no ha pagado"],
    "deuda": ["impago", "pendiente", "cobro"],
    "pagar": ["impago", "cobro", "pendiente"],
    "queja": ["queja", "problema", "objecion", "descontento", "reseña", "baja"],
    "descontento": ["queja", "problema", "baja", "riesgo"],
    "objecion": ["objecion", "precio", "caro", "queja"],
    "caro": ["precio", "objecion", "caro"],
    "mejor": ["mejor", "top", "resultado", "renovo", "recomendado"],
    "funciona": ["mejor", "resultado", "visualizaciones", "citas", "consultas"],
    "guion": ["guion", "visualizaciones", "resultado"],
    "venta": ["venta", "ventas", "factura", "ingreso", "excel"],
    "cliente": ["cliente", "clientes"],
    "ideal": ["mejor", "renovo", "recomendado", "resultado", "top"],
    "descuadre": ["descuadre", "resumen", "diferencia"],
    "resena": ["queja", "problema", "resultado", "reseña"],
    "negativo": ["queja", "problema", "baja", "peor"],
    "pagado": ["impago", "sin cobrar", "pendiente", "cobro"],
    "cobrar": ["impago", "sin cobrar", "pendiente", "cobro"],
    "marchar": ["baja", "riesgo", "queja", "cancelar"],
    "perder": ["baja", "riesgo", "queja"],
    "fuga": ["baja", "riesgo", "queja"],
    "contento": ["contento", "mejor", "renovo", "recomendado", "resultado", "top"],
    "recomienda": ["recomendado", "mejor", "contento"],
    "renueva": ["renovo", "mejor", "top"],
}
CORTAS = {"van": "irse", "vaya": "irse", "vayan": "irse", "ir": "irse", "va": "irse", "pago": "impago"}

TRADUCCION_INFORME = {
    "Graph Report": "Informe del mapa", "God Nodes": "Elementos más conectados",
    "Surprising Connections": "Conexiones sorprendentes", "Knowledge Gaps": "Huecos de información",
    "Suggested Questions": "Preguntas sugeridas", "Community Hubs (Navigation)": "Grupos principales",
    "Community Hubs (Navigation)": "Grupos principales", "Communities": "Grupos", "Community": "Grupo",
    "Grupo Hubs (Navigation)": "Grupos principales", "Corpus Check": "Revisión de los documentos",
    "Summary": "Resumen", "nodes": "elementos", "edges": "conexiones", "communities": "grupos",
    "You may not need a graph.": "", " - fits in a single context window.": "", "Token cost": "Coste en tokens",
}


def mil(n) -> str:
    return f"{int(n):,}".replace(",", ".")


def sin_acentos(s: str) -> str:
    return tablas.norm(s)


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def comprobar_carpeta(raiz: Path):
    """Nunca trabajar en la carpeta personal entera ni en la raíz del disco."""
    casa = Path.home().resolve()
    if raiz in (Path("/"), casa) or raiz == casa.parent or len(raiz.parts) <= 2 or str(raiz) in ("/tmp", "/private/tmp"):
        sys.exit(f"Por seguridad, Spider no trabaja en {raiz}. Abre Claude Code dentro de la carpeta de tu negocio.")
    if raiz.parent == casa and raiz.name in ("Documents", "Documentos", "Desktop", "Escritorio", "Downloads", "Descargas"):
        sys.exit(f"{raiz.name} entero es demasiado: crea una carpeta solo para tu negocio dentro y abre Claude Code ahí.")


def archivos(raiz: Path):
    for p in sorted(raiz.rglob("*")):
        if not p.is_file() or p.name in NO_NEGOCIO:
            continue
        partes = p.relative_to(raiz).parts
        if any(parte in IGNORAR or parte.startswith(".") for parte in partes):
            continue
        try:
            p.resolve().relative_to(raiz)
        except ValueError:
            continue  # enlace que apunta fuera de la carpeta del negocio
        yield p


def dentro(raiz: Path, rel: str) -> Path | None:
    """Devuelve la ruta solo si está dentro de la carpeta del negocio (sin ../ ni rutas absolutas)."""
    if not rel or os.path.isabs(rel):
        return None
    p = (raiz / nfc(rel)).resolve()
    try:
        p.relative_to(raiz)
    except ValueError:
        return None
    if p.exists():
        return p
    alt = (raiz / unicodedata.normalize("NFD", rel)).resolve()
    return alt if alt.exists() else None


def texto_archivo(p: Path) -> str:
    suf = p.suffix.lower()
    try:
        if suf in TEXTO:
            return tablas.decodificar(p.read_bytes()).replace("\x00", "")
        if suf in TABLAS:
            return tabla_markdown(p)
        if suf == ".xlsx":
            partes = []
            for hoja, filas in tablas.leer_tabla(p):
                if filas:
                    partes.append(f"## Hoja: {hoja}\n" + filas_markdown(filas))
            return "\n\n".join(partes)
        if suf == ".docx":
            from graphify.detect import docx_to_markdown
            return docx_to_markdown(p)
        if suf == ".pdf":
            from graphify.detect import extract_pdf_text
            return extract_pdf_text(p)
    except ModuleNotFoundError:
        raise
    except Exception as e:
        return f"(Spider no ha podido leer este archivo: {e.__class__.__name__})"
    return ""


def filas_markdown(filas: list[dict], maximo: int = 150) -> str:
    cab = list(filas[0].keys())
    lineas = ["| " + " | ".join(cab) + " |", "|" + "---|" * len(cab)]
    for f in filas[:maximo]:
        lineas.append("| " + " | ".join(str(f.get(c, "") if f.get(c) is not None else "").replace("|", "/").replace("\n", " ") for c in cab) + " |")
    if len(filas) > maximo:
        lineas.append(f"(… {len(filas) - maximo} filas más; para sumas usa `spider informe-ventas .`)")
    return "\n".join(lineas)


def tabla_markdown(p: Path) -> str:
    hojas = tablas.leer_tabla(p)
    if not hojas or not hojas[0][1]:
        return ""
    return filas_markdown(hojas[0][1])


def palabras(p: Path) -> int:
    suf = p.suffix.lower()
    if suf in MEDIOS:
        return 0
    try:
        if suf in TEXTO or suf in TABLAS or suf in OFFICE:
            return len(texto_archivo(p).split())
    except ModuleNotFoundError:
        return max(1, min(p.stat().st_size // 12, 50000))
    except Exception:
        return 0
    return 0


# ---------------------------------------------------------------- preparar
def proteger_mapa(raiz: Path):
    """Que Graphify no lea los archivos internos de Spider (evita leer todo dos veces)."""
    ign = raiz / ".graphifyignore"
    lineas = ign.read_text().splitlines() if ign.exists() else []
    for patron in ("CLAUDE.md", "spider-out/foto.json", "spider-out/corpus*.md", "spider-out/extraccion.json",
                   "graphify-out/"):
        if patron not in lineas:
            lineas.append(patron)
    ign.write_text("\n".join(lineas) + "\n")


def convertir_csv(raiz: Path) -> list[Path]:
    """Graphify ignora los CSV: los copiamos como tablas en Markdown para que sí entren en el mapa."""
    destino = raiz / SALIDA / "tablas"
    destino.mkdir(parents=True, exist_ok=True)
    vigentes = set()
    hechos = []
    for p in archivos(raiz):
        if p.suffix.lower() not in TABLAS:
            continue
        md = tabla_markdown(p)
        if not md:
            continue
        rel = p.relative_to(raiz)
        out = destino / ("__".join(sin_acentos(x) for x in rel.with_suffix("").parts) + ".md")
        out.write_text(f"# Tabla: {rel}\n\n> Copia automática de Spider del archivo {rel}.\n\n{md}\n", encoding="utf-8")
        vigentes.add(out.name)
        hechos.append(out)
    for viejo in destino.glob("*.md"):  # copias de CSV que ya no existen
        if viejo.name not in vigentes:
            try:
                viejo.unlink()
            except OSError:
                viejo.write_text("")
    proteger_mapa(raiz)
    return hechos


def inventario(raiz: Path) -> dict:
    inv = defaultdict(lambda: [0, 0])
    sin_leer, total = [], 0
    for p in archivos(raiz):
        suf = p.suffix.lower()
        if suf in TEXTO:
            tipo = "documentos de texto"
        elif suf == ".xlsx":
            tipo = "excel"
        elif suf in {".docx", ".pdf"}:
            tipo = "word y pdf"
        elif suf in TABLAS:
            tipo = "tablas csv"
        elif suf in MEDIOS:
            tipo = "audio, vídeo e imagen (no se leen)"
        else:
            sin_leer.append(str(p.relative_to(raiz)))
            continue
        n = palabras(p)
        inv[tipo][0] += 1
        inv[tipo][1] += n
        total += n
    return {"inv": inv, "sin_leer": sin_leer, "total": total}


def preparar(raiz: Path) -> dict:
    i = inventario(raiz)
    total, inv = i["total"], i["inv"]
    n_docs = sum(v[0] for k, v in inv.items() if not k.startswith("audio"))
    lectura = int(total * 1.4)  # en español, ~1,4 tokens por palabra
    tandas = max(1, -(-n_docs // ARCHIVOS_POR_TANDA))
    completo = TOKENS_MANUAL + tandas * TOKENS_POR_TANDA + lectura
    ahorro_t = TOKENS_ABRIR_CONVERSACION + int(lectura * 1.6) + 4000
    leer_entero = TOKENS_ABRIR_CONVERSACION + lectura
    if n_docs == 0:
        modo = "vacia"
    elif total < PALABRAS_MINIMAS:
        modo = "directo"
    elif total <= PALABRAS_AHORRO:
        modo = "ahorro"
    else:
        modo = "completo"
    return {
        "carpeta": str(raiz),
        "inventario": {k: {"archivos": v[0], "palabras": v[1]} for k, v in inv.items()},
        "no_se_leen": i["sin_leer"][:50],
        "palabras_totales": total,
        "tokens": {"modo_ahorro": ahorro_t, "modo_completo": completo, "leer_todo_en_una_pregunta": leer_entero},
        "modo_recomendado": modo,
        "gemini_disponible": bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")),
    }


def texto_preparar(r: dict) -> str:
    if r["modo_recomendado"] == "vacia":
        return "No he encontrado documentos que leer en esta carpeta. Comprueba que estás en la carpeta de tu negocio."
    t = [f"Carpeta: {r['carpeta']}", "", "Lo que he encontrado:"]
    for k, v in r["inventario"].items():
        t.append(f"  · {k}: {v['archivos']} archivos" + (f", unas {mil(v['palabras'])} palabras" if v["palabras"] else ""))
    if r["no_se_leen"]:
        t.append(f"  · No sé leer {len(r['no_se_leen'])} archivos: {', '.join(r['no_se_leen'][:5])}"
                 + (" …" if len(r["no_se_leen"]) > 5 else "") + ". Si son importantes, guárdalos como PDF, Excel o CSV.")
    k = r["tokens"]
    t += ["", "Lo que costaría (todas las cifras incluyen abrir la conversación con un Claude Code limpio; con muchos conectores, más):",
          f"  · Modo ahorro (una sola lectura): unos {mil(k['modo_ahorro'])} tokens, una vez.",
          f"  · Modo completo de Graphify (lectores en paralelo): unos {mil(k['modo_completo'])} tokens, una vez.",
          f"  · Sin mapa, cada pregunta que obligue a leerlo todo: unos {mil(k['leer_todo_en_una_pregunta'])} tokens."]
    m = r["modo_recomendado"]
    t.append("")
    if m == "directo":
        t += ["Recomendación: tu carpeta es pequeña (menos de 20.000 palabras). Claude puede leerla entera,",
              "así que el mapa casi no ahorra. Te recomiendo empezar por `spider informe-ventas .` (cuentas y descuadres)",
              "y preguntar directamente. El mapa merece la pena cuando tengas muchos más documentos."]
    elif m == "ahorro":
        t.append("Recomendación: modo ahorro.")
    else:
        t.append("Recomendación: modo completo (tu carpeta es grande). Es el más caro; avisa antes de empezar.")
    if r["gemini_disponible"]:
        t.append("Opción beta: tienes clave de Gemini. Gemini puede construir el mapa sin gastar tu límite de Claude, "
                 "pero tus documentos se enviarían a Google. Solo si lo pides.")
    return "\n".join(t)


# ---------------------------------------------------------------- cambios
def huella(p: Path) -> str:
    st = p.stat()
    if st.st_size > GRANDE:
        return f"t{st.st_size}-{int(st.st_mtime)}"
    h = hashlib.sha256()
    with p.open("rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()[:16]


def foto(raiz: Path) -> dict:
    return {nfc(str(p.relative_to(raiz))): huella(p) for p in archivos(raiz)}


def cambios(raiz: Path) -> dict:
    f = raiz / SALIDA / "foto.json"
    antes = json.loads(f.read_text()) if f.exists() else {}
    ahora = foto(raiz)
    return {
        "nuevos": sorted(set(ahora) - set(antes)),
        "modificados": sorted(k for k in ahora if k in antes and ahora[k] != antes[k]),
        "borrados": sorted(set(antes) - set(ahora)),
        "primera_vez": not antes,
    }


def marcar(raiz: Path):
    (raiz / SALIDA).mkdir(exist_ok=True)
    (raiz / SALIDA / "foto.json").write_text(json.dumps(foto(raiz), indent=1, ensure_ascii=False))


# ---------------------------------------------------------------- informe de ventas
def cargar_ajustes(raiz: Path):
    f = raiz / SALIDA / "ajustes.json"
    if f.exists():
        try:
            tablas.AJUSTES.update(json.loads(f.read_text()))
        except Exception:
            pass


def ajustes(raiz: Path, moneda: str | None, fechas: str | None) -> dict:
    cargar_ajustes(raiz)
    if moneda:
        tablas.AJUSTES["moneda"] = moneda.upper()
    if fechas:
        tablas.AJUSTES["fechas"] = "mdy" if fechas.lower() in ("mdy", "mm/dd", "eeuu", "usa", "us") else "dmy"
    (raiz / SALIDA).mkdir(exist_ok=True)
    (raiz / SALIDA / "ajustes.json").write_text(json.dumps(tablas.AJUSTES, ensure_ascii=False))
    return tablas.AJUSTES


def informe_ventas(raiz: Path, incluir=None, excluir=None) -> dict:
    cargar_ajustes(raiz)
    lista = [p for p in archivos(raiz) if p.suffix.lower() in TABLAS | {".xlsx"}]
    return tablas.informe(lista, raiz, set(incluir or []), set(excluir or []))


# ---------------------------------------------------------------- modo ahorro
def texto(raiz: Path) -> dict:
    convertir_csv(raiz)
    trozos, no_leidos, total = [], [], 0
    for p in archivos(raiz):
        suf = p.suffix.lower()
        if suf in MEDIOS or suf not in TEXTO | TABLAS | OFFICE:
            continue
        t = texto_archivo(p)
        rel = nfc(str(p.relative_to(raiz)))
        if not t.strip() or t.startswith("(Spider no ha podido"):
            no_leidos.append(rel + (" (PDF escaneado o sin texto)" if suf == ".pdf" and not t.strip() else ""))
            continue
        lineas = []
        for linea in t.strip().splitlines():
            while len(linea) > 1500:  # la lectura de Claude Code corta las líneas muy largas
                corte = linea.rfind(" ", 0, 1500)
                corte = corte if corte > 500 else 1500
                lineas.append(linea[:corte])
                linea = linea[corte:].lstrip()
            lineas.append(linea)
        palabras_doc = t.split()
        if len(palabras_doc) <= PALABRAS_POR_TROZO:
            trozos.append(f"\n=== ARCHIVO: {rel} ===\n" + "\n".join(lineas) + "\n")
        else:  # documento largo: en varios trozos, cada uno con su cabecera
            bloque, n_b, k = [], 0, 1
            for linea in lineas:
                bloque.append(linea)
                n_b += len(linea.split())
                if n_b >= PALABRAS_POR_TROZO - 200:
                    trozos.append(f"\n=== ARCHIVO: {rel} (parte {k}) ===\n" + "\n".join(bloque) + "\n")
                    bloque, n_b, k = [], 0, k + 1
            if bloque:
                trozos.append(f"\n=== ARCHIVO: {rel} (parte {k}) ===\n" + "\n".join(bloque) + "\n")
        total += len(palabras_doc)
    salida = raiz / SALIDA
    salida.mkdir(exist_ok=True)
    partes, actual, n = [], [], 0
    for tr in trozos:
        w = len(tr.split())
        if actual and n + w > PALABRAS_POR_TROZO:
            partes.append(actual)
            actual, n = [], 0
        actual.append(tr)
        n += w
    if actual:
        partes.append(actual)
    for viejo in salida.glob("corpus-*.md"):
        try:
            viejo.unlink()
        except OSError:
            viejo.write_text("")
    nombres = []
    for i, parte in enumerate(partes, 1):
        f = salida / f"corpus-{i}.md"
        f.write_text("".join(parte), encoding="utf-8")
        nombres.append(str(f.relative_to(raiz)))
    return {"partes": nombres, "archivos": len(trozos), "palabras": total, "no_se_han_podido_leer": no_leidos}


RELACIONES = {
    "menciona": "references", "relacionado": "conceptually_related_to", "comparte_datos": "shares_data_with",
    "parecido": "semantically_similar_to", "motivo": "rationale_for",
}


def traducir_informe(texto_md: str) -> str:
    texto_md = re.sub(r"Corpus is ~?([\d,]+) words.*", lambda m: f"Unas {m.group(1).replace(',', '.')} palabras.", texto_md)
    texto_md = re.sub(r"^.*(Token cost|Coste en tokens).*\n?", "", texto_md, flags=re.M)
    texto_md = re.sub(r"Extraction: (\d+)% EXTRACTED[^\n]*", r"Datos sacados directamente de los archivos: \1 %", texto_md)
    texto_md = texto_md.replace("--references-->", "→").replace("--conceptually_related_to-->", "↔")
    for en, es in sorted(TRADUCCION_INFORME.items(), key=lambda kv: -len(kv[0])):
        texto_md = texto_md.replace(en, es)
    texto_md = re.sub(r"(\d+) shown, (\d+) thin omitted", r"\1 mostrados, \2 pequeños omitidos", texto_md)
    texto_md = texto_md.replace("most connected - your core abstractions", "los que más se conectan con todo")
    texto_md = texto_md.replace("you probably didn't know these", "probablemente no las conocías")
    return texto_md


def montar(raiz: Path) -> dict:
    f = raiz / SALIDA / "extraccion.json"
    if not f.exists():
        sys.exit("No encuentro spider-out/extraccion.json. Primero Claude tiene que escribir la extracción (ver SKILL.md).")
    crudo = f.read_text(encoding="utf-8").strip()
    crudo = re.sub(r"^```(?:json)?|```$", "", crudo, flags=re.M).strip()
    try:
        ext = json.loads(crudo)
    except json.JSONDecodeError as e:
        sys.exit(f"La extracción no es un JSON válido (línea {e.lineno}): corrígela y vuelve a ejecutar `spider montar .`.")
    avisos, ids, nodos, conex = [], {}, [], []
    for n in ext.get("nodos", []):
        i = sin_acentos(n.get("id") or n.get("nombre", ""))
        if not i:
            continue
        if i in ids:
            avisos.append(f"nodo repetido, me quedo con el primero: {n.get('nombre', i)}")
            continue
        arch = nfc(n.get("archivo") or "")
        if arch and not dentro(raiz, arch):
            avisos.append(f"el nodo «{n.get('nombre', i)}» apunta a un archivo que no existe o está fuera de la carpeta: {arch}")
            arch = ""
        ids[i] = True
        nodos.append(dict(id=i, label=n.get("nombre", i), file_type="document" if n.get("tipo") == "documento" else "concept",
                          source_file=arch, source_location=None, source_url=None, captured_at=None, author=None, contributor=None))
    for c in ext.get("conexiones", []):
        a, b = sin_acentos(c.get("de", "")), sin_acentos(c.get("a", ""))
        if a not in ids or b not in ids:
            avisos.append(f"conexión descartada (nodo desconocido): {c.get('de')} → {c.get('a')}")
            continue
        rel = c.get("relacion", "menciona")
        if rel not in RELACIONES:
            avisos.append(f"relación desconocida «{rel}», la guardo como «menciona»")
        seguro = c.get("seguro", True)
        arch = nfc(c.get("archivo", "") or "")
        conex.append(dict(source=a, target=b, relation=RELACIONES.get(rel, "references"),
                          confidence="EXTRACTED" if seguro else "INFERRED", confidence_score=1.0 if seguro else 0.75,
                          source_file=arch if dentro(raiz, arch) else "", source_location=None, weight=1.0))
    from graphify.build import build_from_json
    from graphify.cluster import cluster, score_all
    from graphify.analyze import god_nodes, surprising_connections, suggest_questions
    from graphify.report import generate
    from graphify.export import to_json
    from graphify.detect import detect
    out = raiz / "graphify-out"
    out.mkdir(exist_ok=True)
    (out / ".graphify_root").write_text(str(raiz))
    proteger_mapa(raiz)
    G = build_from_json(dict(nodes=nodos, edges=conex, hyperedges=[], input_tokens=0, output_tokens=0), root=str(raiz), directed=False)
    if G.number_of_nodes() == 0:
        sys.exit("El mapa ha salido vacío: la extracción no tenía nodos válidos.")
    com = cluster(G)
    coh = score_all(G, com)
    labels = {}
    vacias = {"de", "del", "la", "el", "los", "las", "con", "por", "para", "mes", "sin", "una", "uno", "que", "y"}
    for c, miembros in com.items():
        cuenta = defaultdict(int)
        for nid in miembros:
            for w in re.findall(r"[a-záéíóúñü]{4,}", str(G.nodes[nid].get("label", "")).lower()):
                if w not in vacias:
                    cuenta[w] += 1
        top = [w for w, _ in sorted(cuenta.items(), key=lambda kv: -kv[1])[:2]]
        labels[c] = " · ".join(top).capitalize() if top else f"Grupo {c}"
    q = suggest_questions(G, com, labels)
    to_json(G, com, str(out / "graph.json"), force=True)
    informe = generate(G, com, coh, labels, god_nodes(G), surprising_connections(G, com), detect(raiz),
                       {"input": 0, "output": 0}, str(raiz), suggested_questions=q)
    (out / "GRAPH_REPORT.md").write_text(traducir_informe(informe), encoding="utf-8")
    dibujo = subprocess.run([sys.executable, "-m", "graphify", "export", "html", "--graph", str(out / "graph.json")],
                            cwd=raiz, capture_output=True, text=True)
    html = next((str(p.relative_to(raiz)) for p in out.glob("*.html")), None)
    if dibujo.returncode != 0 or not html:
        avisos.append("no he podido dibujar el mapa (graph.html); el mapa funciona igual")
    marcar(raiz)
    return {"nodos": G.number_of_nodes(), "conexiones": G.number_of_edges(), "grupos": len(com),
            "dibujo": html, "avisos": avisos[:30]}


# ---------------------------------------------------------------- buscar
def ampliar(pregunta: str) -> str:
    extra = []
    for w in sin_acentos(pregunta).split("_"):
        if w in CORTAS:
            extra += SINONIMOS[CORTAS[w]]
        for clave, lista in SINONIMOS.items():
            if len(w) > 3 and (w.startswith(clave[:4]) or clave.startswith(w[:4])):
                extra += lista
    vistos = []
    for x in extra:
        if x not in vistos and x not in pregunta.lower():
            vistos.append(x)
    return pregunta + (" " + " ".join(vistos) if vistos else "")


def consultar(raiz: Path, pregunta: str) -> tuple[list[str], list[str], str]:
    grafo = raiz / "graphify-out" / "graph.json"
    r = subprocess.run([sys.executable, "-m", "graphify", "query", ampliar(pregunta), "--graph", str(grafo), "--budget", "3000"],
                       capture_output=True, text=True)
    # 0 = respuesta; 4 = no hay coincidencias (no es un error)
    error = "" if r.returncode in (0, 4) else ((r.stderr + r.stdout).strip().splitlines() or ["error desconocido"])[-1]
    lineas = r.stdout.splitlines()
    return [l for l in lineas if l.startswith("NODE ")], [l for l in lineas if l.startswith("EDGE ")], error


def mapa_viejo(raiz: Path) -> list[str]:
    if not (raiz / SALIDA / "foto.json").exists():
        return []
    c = cambios(raiz)
    return c["nuevos"] + c["modificados"]


def buscar(raiz: Path, pregunta: str, max_archivos: int = 5, max_lineas: int = 80) -> str:
    grafo = raiz / "graphify-out" / "graph.json"
    if not grafo.exists():
        return "SIN MAPA: esta carpeta no tiene mapa. Lee los archivos que hagan falta para responder."
    nodos, aristas, error = consultar(raiz, pregunta)
    if error:
        return f"ERROR AL CONSULTAR EL MAPA: {error}\nResponde leyendo los archivos y dile a la persona que el mapa puede estar dañado (se arregla reconstruyéndolo)."
    if not nodos:
        try:
            todos = json.loads(grafo.read_text()).get("nodes", [])
        except Exception:
            todos = []
        etiquetas = ", ".join(str(n.get("label", n.get("id"))) for n in todos[:250])
        return ("NO HE ENCONTRADO NADA en el mapa con esas palabras.\n"
                "Prueba otra vez con alguna de las palabras de esta lista de elementos del mapa, o lee los archivos:\n" + etiquetas)
    raiz_de = lambda w: w[:5] if len(w) >= 5 else w
    raices = {raiz_de(w) for w in sin_acentos(ampliar(pregunta)).split("_") if len(w) > 3}
    punt = lambda l: len(raices & {raiz_de(w) for w in sin_acentos(l.split("[src=")[0]).split("_") if len(w) > 3})
    nodos.sort(key=punt, reverse=True)
    fuentes = []
    for l in nodos:
        m = re.search(r"src=(.+?) loc=", l)
        if m and m.group(1) not in fuentes and m.group(1) not in ("None", ""):
            fuentes.append(m.group(1))
    limpia = lambda l: re.sub(r" loc=\S+| community=\d+| \[EXTRACTED\]| \[INFERRED\]", "", l[5:])
    partes = ["## Lo que dice el mapa", *[limpia(l) for l in nodos[:30]]]
    if aristas:
        partes += ["", "## Conexiones", *[limpia(l).replace("--references-->", "→").replace("--conceptually_related_to-->", "↔")
                                           .replace("--shares_data_with-->", "⇄").replace("--semantically_similar_to-->", "≈").replace("--rationale_for-->", "porque")
                                           for l in aristas[:30]]]
    for rel in fuentes[:max_archivos]:
        p = dentro(raiz, rel)
        if not p:
            continue
        if p.suffix.lower() in TABLAS | {".xlsx"}:
            partes.append(f"\n## {rel}\n(Tabla: para cifras usa `spider informe-ventas .`; aquí van las primeras filas)\n"
                          + "\n".join(texto_archivo(p).splitlines()[:25]))
            continue
        lineas = texto_archivo(p).splitlines()
        partes.append(f"\n## {rel}\n" + "\n".join(lineas[:max_lineas]) + ("\n(…)" if len(lineas) > max_lineas else ""))
    if len(fuentes) > max_archivos:
        partes.append("\nOtros archivos relacionados: " + ", ".join(fuentes[max_archivos:max_archivos + 10]))
    viejos = mapa_viejo(raiz)
    if viejos:
        partes.append(f"\n⚠ El mapa está desactualizado: hay {len(viejos)} archivos nuevos o cambiados desde que se construyó "
                      f"({', '.join(viejos[:5])}). Léelos si pueden afectar a la respuesta, y propón reconstruir el mapa.")
    return "\n".join(partes)


def ahorro(raiz: Path, pregunta: str) -> dict:
    if not (raiz / "graphify-out" / "graph.json").exists():
        return {"error": "Todavía no hay mapa. Constrúyelo primero."}
    salida = buscar(raiz, pregunta)
    if salida.startswith("ERROR"):
        return {"error": "El mapa parece dañado: reconstrúyelo antes de medir el ahorro."}
    if salida.startswith(("NO HE ENCONTRADO", "SIN MAPA")):
        return {"error": "La búsqueda no ha encontrado nada, así que no tiene sentido medir el ahorro con esa pregunta."}
    leer_todo = int(sum(palabras(p) for p in archivos(raiz)) * 1.4)
    consulta = int(len(salida.split()) * 1.4)
    return {"leer_todo": leer_todo, "consultar_mapa": consulta,
            "veces_menos": round(leer_todo / consulta, 1) if consulta else None,
            "nota": "Sin contar lo que cuesta abrir la conversación, que es igual en los dos casos."}


# ---------------------------------------------------------------- consulta obligatoria
REGLA = """<!-- spider:inicio -->
## Spider: empieza por el mapa

Esta carpeta tiene un mapa de Spider en `graphify-out/`.
Antes de responder una pregunta sobre este negocio (clientes, llamadas, guiones, números, ofertas):
1. Ejecuta UNA vez `spider buscar . "<la pregunta con palabras clave>"`: te da lo que dice el mapa, sus conexiones y los trozos de archivo que importan.
2. Si pide cifras, ejecuta `spider informe-ventas .` y usa sus totales; no sumes de memoria.
3. Si la búsqueda no encuentra nada, o avisa de que el mapa está desactualizado, abre los archivos que falten.
<!-- spider:fin -->
"""


def consulta_obligatoria(raiz: Path) -> str:
    f = raiz / "CLAUDE.md"
    previo = f.read_text() if f.exists() else ""
    previo = re.sub(r"<!-- spider:inicio -->.*?<!-- spider:fin -->\n?", "", previo, flags=re.S)
    f.write_text((previo.rstrip() + "\n\n" if previo.strip() else "") + REGLA)
    return str(f)


# ---------------------------------------------------------------- diagnóstico
def diagnostico(raiz: Path) -> str:
    t = [f"Spider {VERSION}"]
    try:
        import graphify  # noqa: F401
        from importlib.metadata import version
        t.append(f"✔ Graphify {version('graphifyy')} instalado")
    except Exception:
        t.append("✘ Graphify no está instalado en este Python. Ejecuta de nuevo el instalador de Spider.")
    for mod, para in (("openpyxl", "Excel"), ("docx", "Word"), ("pypdf", "PDF")):
        try:
            __import__(mod)
            t.append(f"✔ Lector de {para}")
        except Exception:
            t.append(f"✘ Falta el lector de {para}")
    t.append("✔ Mapa en esta carpeta" if (raiz / "graphify-out" / "graph.json").exists() else "· Esta carpeta aún no tiene mapa")
    return "\n".join(t)


# ---------------------------------------------------------------- main
def valores(opcion: str) -> list[str]:
    a = sys.argv
    return [a[i + 1] for i in range(len(a) - 1) if a[i] == opcion]


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    orden, raiz = sys.argv[1], Path(sys.argv[2]).expanduser().resolve()
    if not raiz.is_dir():
        sys.exit(f"No encuentro la carpeta {raiz}")
    comprobar_carpeta(raiz)
    as_json = "--json" in sys.argv
    pregunta = next((a for a in sys.argv[3:] if not a.startswith("--") and a not in valores("--incluir") + valores("--excluir")), "")
    try:
        if orden == "preparar":
            r = preparar(raiz)
            print(json.dumps(r, ensure_ascii=False, indent=1) if as_json else texto_preparar(r))
        elif orden == "informe-ventas":
            r = informe_ventas(raiz, valores("--incluir"), valores("--excluir"))
            sin_moneda = any(m in ("SIN_CONFIRMAR", "$") for m in list(r["total"]) + list(r["excluidas_fallidas_o_reembolsadas"]))
            if sin_moneda and not (raiz / SALIDA / "ajustes.json").exists() and "--sin-preguntar" not in sys.argv:
                print("ANTES DE DAR CIFRAS necesito dos datos (solo se preguntan una vez):\n"
                      "  1. ¿En qué moneda trabajas? (EUR, USD, MXN, COP, ARS…)\n"
                      "  2. ¿Tus fechas van día/mes (España, Latinoamérica) o mes/día (EE. UU.)?\n"
                      "Pregúntaselo a la persona y guárdalo con:  spider ajustes . --moneda EUR --fechas dmy\n"
                      "Después vuelve a ejecutar  spider informe-ventas .")
                return
            print(json.dumps(r, ensure_ascii=False, indent=1) if as_json else tablas.texto_informe(r))
        elif orden == "texto":
            print(json.dumps(texto(raiz), ensure_ascii=False, indent=1))
        elif orden == "montar":
            print(json.dumps(montar(raiz), ensure_ascii=False, indent=1))
        elif orden == "buscar":
            print(buscar(raiz, pregunta))
        elif orden == "cambios":
            print(json.dumps(cambios(raiz), ensure_ascii=False, indent=1))
        elif orden == "marcar":
            marcar(raiz)
            print("Foto guardada.")
        elif orden == "ahorro":
            print(json.dumps(ahorro(raiz, pregunta or "resumen del negocio"), ensure_ascii=False, indent=1))
        elif orden == "consulta-obligatoria":
            print("Regla escrita en", consulta_obligatoria(raiz))
        elif orden == "ajustes":
            m, fe = valores("--moneda"), valores("--fechas")
            print(json.dumps(ajustes(raiz, m[0] if m else None, fe[0] if fe else None), ensure_ascii=False))
        elif orden == "diagnostico":
            print(diagnostico(raiz))
        else:
            print(__doc__)
            sys.exit(1)
    except ModuleNotFoundError as e:
        sys.exit(f"Falta una pieza de Spider ({e.name}). Usa la orden `spider` (no python3 a secas) o vuelve a ejecutar el instalador.")


if __name__ == "__main__":
    main()
