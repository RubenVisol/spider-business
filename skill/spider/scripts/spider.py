#!/usr/bin/env python3
"""Spider: ayudante de Graphify pensado para negocios y para gente que no programa.

Órdenes:
  preparar <carpeta>        inventario, tablas CSV convertidas, presupuesto de tokens y aviso de carpeta pequeña
  cambios <carpeta>         qué archivos han cambiado desde la última vez que se construyó el mapa
  marcar <carpeta>          guarda la "foto" de los archivos (se usa al terminar de construir el mapa)
  informe-ventas <carpeta>  suma ventas de los Excel y CSV: por servicio, cliente, mes y lo que falta por cobrar
  ahorro <carpeta> "pregunta"  compara cuántos tokens cuesta leerlo todo frente a consultar el mapa
  consulta-obligatoria <carpeta>  escribe en CLAUDE.md la regla de mirar el mapa antes de responder
  texto <carpeta>           (modo ahorro) junta todos los documentos en spider-out/corpus.md para leerlos de una vez
  montar <carpeta>          (modo ahorro) construye el mapa a partir de spider-out/extraccion.json
  buscar <carpeta> "pregunta"  consulta el mapa y saca los trozos de archivo que importan, todo en un paso

Basado en Graphify (https://github.com/Graphify-Labs/graphify), licencias Apache-2.0 y MIT.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import subprocess
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

SALIDA = "spider-out"
TEXTO = {".md", ".mdx", ".txt", ".rst", ".html"}
OFFICE = {".docx", ".xlsx", ".pdf"}
TABLAS = {".csv", ".tsv"}
MEDIOS = {".mp3", ".wav", ".m4a", ".mp4", ".mov", ".png", ".jpg", ".jpeg", ".webp"}
IGNORAR = {SALIDA, "graphify-out", ".git", "node_modules", "__pycache__", ".venv"}

# Coste fijo de una construcción en Claude Code, calibrado con una prueba real (9 dic 2026):
# 15 archivos y ~1.400 palabras gastaron 133.453 tokens de entrada. Casi todo es coste fijo:
# el manual de Graphify y, sobre todo, cada lector (subagente) que arranca con su propio contexto.
TOKENS_MANUAL = 60000
TOKENS_POR_TANDA = 40000
ARCHIVOS_POR_TANDA = 15
PALABRAS_MINIMAS = 20000  # por debajo, todo cabe en una conversación y el mapa sobra
PALABRAS_AHORRO = 60000   # hasta aquí, el modo ahorro lee todo de una vez sin lanzar lectores


def mil(n) -> str:
    return f"{int(n):,}".replace(",", ".")


def sin_acentos(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def archivos(raiz: Path):
    for p in sorted(raiz.rglob("*")):
        if p.is_file() and p.name not in {"CLAUDE.md", "AGENTS.md", ".graphifyignore"} and not any(parte in IGNORAR or parte.startswith(".") for parte in p.relative_to(raiz).parts):
            yield p


def leer_tabla(p: Path) -> list[tuple[str, list[dict]]]:
    """Devuelve [(nombre_hoja, filas)] de un CSV, TSV o Excel."""
    if p.suffix.lower() in TABLAS:
        crudo = p.read_bytes()
        for cod in ("utf-8-sig", "latin-1"):
            try:
                texto = crudo.decode(cod)
                break
            except UnicodeDecodeError:
                continue
        try:
            dialecto = csv.Sniffer().sniff(texto[:4000], delimiters=",;\t|")
        except csv.Error:
            dialecto = csv.excel
        return [(p.stem, list(csv.DictReader(texto.splitlines(), dialect=dialecto)))]
    if p.suffix.lower() == ".xlsx":
        try:
            import openpyxl
        except ImportError:
            sys.exit("Falta openpyxl para leer Excel. Vuelve a ejecutar el instalador de Spider.")
        wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
        hojas = []
        for ws in wb.worksheets:
            filas = list(ws.iter_rows(values_only=True))
            if not filas:
                continue
            cab = [str(c) if c is not None else f"col{i}" for i, c in enumerate(filas[0])]
            hojas.append((ws.title, [dict(zip(cab, f)) for f in filas[1:] if any(v is not None for v in f)]))
        return hojas
    return []


def palabras(p: Path) -> int:
    suf = p.suffix.lower()
    try:
        if suf in TEXTO:
            return len(p.read_text(errors="ignore").split())
        if suf in TABLAS or suf == ".xlsx":
            return sum(len(" ".join(str(v) for v in f.values()).split()) for _, filas in leer_tabla(p) for f in filas)
        if suf in {".docx", ".pdf"}:
            return max(1, p.stat().st_size // 12)  # aproximación: sin abrir el archivo
    except Exception:
        return 0
    return 0


# ---------------------------------------------------------------- preparar
def convertir_csv(raiz: Path) -> list[Path]:
    """Graphify ignora los CSV: los copiamos como tablas en Markdown para que sí los lea."""
    destino = raiz / SALIDA / "tablas"
    hechos = []
    for p in archivos(raiz):
        if p.suffix.lower() not in TABLAS:
            continue
        hojas = leer_tabla(p)
        if not hojas or not hojas[0][1]:
            continue
        filas = hojas[0][1]
        cab = list(filas[0].keys())
        rel = p.relative_to(raiz)
        lineas = [f"# Tabla: {rel}", "", f"> Copia automática de Spider del archivo {rel} ({len(filas)} filas).", "",
                  "| " + " | ".join(cab) + " |", "|" + "---|" * len(cab)]
        for f in filas[:2000]:
            lineas.append("| " + " | ".join(str(f.get(c, "")).replace("|", "/") for c in cab) + " |")
        if len(filas) > 2000:
            lineas.append(f"\n(Se muestran 2.000 de {len(filas)} filas; para sumas usa /spider informe-ventas.)")
        destino.mkdir(parents=True, exist_ok=True)
        out = destino / (sin_acentos(str(rel.with_suffix(""))) + ".md")
        out.write_text("\n".join(lineas) + "\n", encoding="utf-8")
        hechos.append(out)
    # Que Graphify no lea la regla de CLAUDE.md ni la foto interna de Spider como si fueran del negocio.
    ign = raiz / ".graphifyignore"
    lineas = ign.read_text().splitlines() if ign.exists() else []
    for patron in ("CLAUDE.md", "spider-out/foto.json"):
        if patron not in lineas:
            lineas.append(patron)
    ign.write_text("\n".join(lineas) + "\n")
    return hechos


def preparar(raiz: Path) -> dict:
    tablas = convertir_csv(raiz)
    inv = defaultdict(lambda: [0, 0])
    sin_leer = []
    total = 0
    for p in archivos(raiz):
        suf = p.suffix.lower()
        if suf in TEXTO or suf in OFFICE:
            tipo = "documentos" if suf in TEXTO else ("excel" if suf == ".xlsx" else "word/pdf")
        elif suf in TABLAS:
            tipo = "tablas csv (convertidas)"
        elif suf in MEDIOS:
            tipo = "audio/vídeo/imagen"
        else:
            sin_leer.append(str(p.relative_to(raiz)))
            continue
        n = palabras(p)
        inv[tipo][0] += 1
        inv[tipo][1] += n
        if suf not in MEDIOS:
            total += n
    n_docs = sum(v[0] for k, v in inv.items() if k != "audio/vídeo/imagen")
    tandas = max(1, -(-n_docs // ARCHIVOS_POR_TANDA))
    lectura = int(total * 1.4)  # en español, ~1,4 tokens por palabra
    minimo = TOKENS_MANUAL + tandas * TOKENS_POR_TANDA + lectura
    maximo = int(minimo * 1.6)  # respuestas de los lectores y reintentos
    leer_entero = int(total * 1.4) + 1000  # lo que cuesta que Claude lea la carpeta entera en una pregunta
    res = {
        "carpeta": str(raiz),
        "inventario": {k: {"archivos": v[0], "palabras": v[1]} for k, v in inv.items()},
        "tablas_csv_convertidas": [str(t.relative_to(raiz)) for t in tablas],
        "no_se_leen": sin_leer[:50],
        "palabras_totales": total,
        "tokens_estimados": {"minimo": minimo, "maximo": maximo},
        "carpeta_pequena": total < PALABRAS_MINIMAS,
        "leer_entero": leer_entero,
    }
    import os
    gemini = bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))
    ahorro_tokens = int(lectura * 1.6) + 4000  # leer el corpus una vez + escribir la extracción
    if total < PALABRAS_MINIMAS:
        modo = "directo"
    elif gemini:
        modo = "gemini"
    elif total <= PALABRAS_AHORRO:
        modo = "ahorro"
    else:
        modo = "completo"
    res["modo_recomendado"] = modo
    res["tokens_modo_ahorro"] = ahorro_tokens
    res["gemini_disponible"] = gemini
    return res


def texto_preparar(r: dict) -> str:
    t = [f"Carpeta: {r['carpeta']}", "", "Lo que he encontrado:"]
    for k, v in r["inventario"].items():
        t.append(f"  · {k}: {v['archivos']} archivos, unas {mil(v['palabras'])} palabras")
    if r["tablas_csv_convertidas"]:
        t.append(f"  · He convertido {len(r['tablas_csv_convertidas'])} tablas CSV para que se puedan leer (Graphify solo no las lee).")
    if r["no_se_leen"]:
        t.append(f"  · No se leerán {len(r['no_se_leen'])} archivos de tipos desconocidos (p. ej. {r['no_se_leen'][0]}).")
    e = r["tokens_estimados"]
    t += ["", f"Construir el mapa gastará entre {mil(e['minimo'])} y {mil(e['maximo'])} tokens de tu cuenta, una sola vez.",
          "Después, cada pregunta consulta el mapa en vez de releer las carpetas."]
    t.append(f"Con el MODO AHORRO (una sola lectura, sin lectores en paralelo): unos {mil(r['tokens_modo_ahorro'])} tokens.")
    if r.get("gemini_disponible"):
        t.append("Tienes clave de Gemini: el mapa puede construirlo Gemini sin gastar tu límite de Claude.")
    t.append(f"Para comparar: que Claude lea la carpeta entera en una pregunta cuesta unos {mil(r['leer_entero'])} tokens.")
    nombres = {"directo": "no construir mapa: que Claude lea los archivos directamente",
               "ahorro": "modo ahorro", "gemini": "construir con Gemini", "completo": "modo completo (Graphify con lectores en paralelo)"}
    t.append(f"Recomendación: {nombres[r['modo_recomendado']]}.")
    if r["carpeta_pequena"]:
        t += ["", "AVISO: tu carpeta es pequeña (menos de 20.000 palabras). Claude puede leerla entera en una conversación,",
              "así que el mapa casi no te ahorrará nada. Merece la pena cuando tengas muchos más documentos."]
    return "\n".join(t)


# ---------------------------------------------------------------- cambios
def foto(raiz: Path) -> dict:
    return {str(p.relative_to(raiz)): hashlib.sha256(p.read_bytes()).hexdigest()[:16] for p in archivos(raiz)}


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
SIN = {
    "importe": ["importe", "total", "precio", "amount", "venta", "ventas", "ingreso", "ingresos", "facturado", "eur", "usd", "monto", "valor"],
    "servicio": ["servicio", "producto", "plan", "product", "concepto", "item", "oferta"],
    "cliente": ["cliente", "customer", "nombre", "empresa", "client", "comprador"],
    "fecha": ["mes", "fecha", "date", "month", "periodo", "dia"],
    "cobrado": ["cobrado", "pagado", "paid", "estado_pago", "status", "estado", "cobro"],
}
NO = {"si", "sí", "yes", "true", "1", "pagado", "paid", "cobrado", "succeeded", "completo"}


def columna(cab: list[str], tipo: str) -> str | None:
    norm = {c: sin_acentos(c) for c in cab}
    for clave in SIN[tipo]:
        for c, n in norm.items():
            if n == clave or n.startswith(clave + "_") or n.endswith("_" + clave):
                return c
    for clave in SIN[tipo]:
        for c, n in norm.items():
            if clave in n:
                return c
    return None


def numero(v) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^\d,.\-]", "", str(v))
    if not s:
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".") if len(s.split(",")[-1]) <= 2 else s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def informe_ventas(raiz: Path) -> dict:
    fuentes = []
    por = {k: defaultdict(float) for k in ("servicio", "cliente", "fecha")}
    total = pendiente = 0.0
    filas_usadas = 0
    for p in archivos(raiz):
        if p.suffix.lower() not in TABLAS | {".xlsx"}:
            continue
        for hoja, filas in leer_tabla(p):
            if not filas:
                continue
            cab = list(filas[0].keys())
            imp = columna(cab, "importe")
            if not imp or sin_acentos(hoja).startswith(("gasto", "coste", "costo", "expense")) or sin_acentos(p.stem).startswith(("gasto", "resumen")):
                continue
            cols = {k: columna(cab, k) for k in ("servicio", "cliente", "fecha", "cobrado")}
            usadas = 0
            for f in filas:
                v = numero(f.get(imp))
                if v is None:
                    continue
                usadas += 1
                total += v
                for k in ("servicio", "cliente"):
                    if cols[k]:
                        por[k][str(f.get(cols[k]) or "sin dato")] += v
                if cols["fecha"]:
                    por["fecha"][str(f.get(cols["fecha"]) or "sin fecha")[:7]] += v
                if cols["cobrado"] and str(f.get(cols["cobrado"]) or "").strip().lower() not in NO:
                    pendiente += v
            if usadas:
                filas_usadas += usadas
                fuentes.append({"archivo": str(p.relative_to(raiz)), "hoja": hoja, "filas": usadas,
                                "columnas": {"importe": imp, **cols}})
    orden = lambda d: dict(sorted(d.items(), key=lambda x: -x[1]))
    return {"total": round(total, 2), "pendiente_de_cobro": round(pendiente, 2), "filas": filas_usadas,
            "por_servicio": orden(por["servicio"]), "por_cliente": orden(por["cliente"]),
            "por_mes": dict(sorted(por["fecha"].items())), "fuentes": fuentes}


def texto_ventas(r: dict) -> str:
    eur = lambda x: f"{x:,.0f} €".replace(",", ".")
    if not r["fuentes"]:
        return "No he encontrado ninguna tabla con una columna de importes (total, precio, importe…)."
    t = [f"Ventas totales: {eur(r['total'])} ({r['filas']} ventas)", f"Pendiente de cobro: {eur(r['pendiente_de_cobro'])}", "", "Por servicio:"]
    t += [f"  · {k}: {eur(v)} ({v / r['total'] * 100:.0f} %)" for k, v in r["por_servicio"].items()]
    t += ["", "Clientes que más facturan:"] + [f"  · {k}: {eur(v)}" for k, v in list(r["por_cliente"].items())[:5]]
    t += ["", "Por mes:"] + [f"  · {k}: {eur(v)}" for k, v in r["por_mes"].items()]
    t += ["", "Sacado de: " + "; ".join(f"{f['archivo']} ({f['hoja']})" for f in r["fuentes"])]
    return "\n".join(t)


# ---------------------------------------------------------------- ahorro
def ahorro(raiz: Path, pregunta: str) -> dict:
    leer_todo = int(sum(palabras(p) for p in archivos(raiz) if p.suffix.lower() not in MEDIOS) * 1.4)
    grafo = raiz / "graphify-out" / "graph.json"
    if not grafo.exists():
        return {"error": "Todavía no hay mapa. Constrúyelo primero."}
    consulta = int(len(buscar(raiz, pregunta).split()) * 1.4)  # lo que Claude lee con `spider buscar`
    return {"leer_todo": leer_todo, "consultar_mapa": consulta,
            "veces_menos": round(leer_todo / consulta, 1) if consulta else None}


# ---------------------------------------------------------------- consulta obligatoria
REGLA = """<!-- spider:inicio -->
## Spider: mira el mapa antes de responder

Esta carpeta tiene un mapa de Spider en `graphify-out/`.
Antes de responder una pregunta sobre este negocio (clientes, llamadas, guiones, números, ofertas):
1. Ejecuta UNA vez `spider buscar . "<la pregunta>"`: te da lo que dice el mapa y los trozos de archivo que importan.
2. Si pide cifras, ejecuta `spider informe-ventas .` y usa sus totales; no sumes de memoria.
3. Responde con eso. Abre otro archivo solo si de verdad falta un dato. No leas carpetas enteras.
<!-- spider:fin -->
"""


def consulta_obligatoria(raiz: Path) -> str:
    f = raiz / "CLAUDE.md"
    previo = f.read_text() if f.exists() else ""
    previo = re.sub(r"<!-- spider:inicio -->.*?<!-- spider:fin -->\n?", "", previo, flags=re.S)
    f.write_text((previo.rstrip() + "\n\n" if previo.strip() else "") + REGLA)
    return str(f)


# ---------------------------------------------------------------- modo ahorro
def texto_archivo(p: Path, raiz: Path) -> str:
    suf = p.suffix.lower()
    try:
        if suf in TEXTO:
            return p.read_text(errors="ignore")
        if suf == ".xlsx":
            from graphify.detect import xlsx_to_markdown
            return recortar_tabla(xlsx_to_markdown(p))
        if suf == ".docx":
            from graphify.detect import docx_to_markdown
            return docx_to_markdown(p)
        if suf == ".pdf":
            from graphify.detect import extract_pdf_text
            return extract_pdf_text(p)
    except Exception as e:
        return f"(no se pudo leer: {e})"
    return ""


def recortar_tabla(md: str, filas: int = 150) -> str:
    out, n = [], 0
    for linea in md.splitlines():
        if linea.startswith("|"):
            n += 1
            if n > filas + 2:
                continue
        else:
            if n > filas + 2:
                out.append(f"(… {n - filas - 2} filas más; para sumas usa `spider informe-ventas`)")
            n = 0
        out.append(linea)
    if n > filas + 2:
        out.append(f"(… {n - filas - 2} filas más; para sumas usa `spider informe-ventas`)")
    return "\n".join(out)


def texto(raiz: Path) -> dict:
    convertir_csv(raiz)
    trozos, total = [], 0
    lista = [p for p in archivos(raiz) if p.suffix.lower() in TEXTO | {".xlsx", ".docx", ".pdf"}]
    lista += sorted((raiz / SALIDA / "tablas").glob("*.md")) if (raiz / SALIDA / "tablas").exists() else []
    for p in lista:
        t = texto_archivo(p, raiz)
        if p.parent.name == "tablas" and SALIDA in p.parts:
            t = recortar_tabla(t)
        if not t.strip():
            continue
        rel = p.relative_to(raiz)
        trozos.append(f"\n=== ARCHIVO: {rel} ===\n{t.strip()}\n")
        total += len(t.split())
    out = raiz / SALIDA / "corpus.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("".join(trozos), encoding="utf-8")
    return {"corpus": str(out.relative_to(raiz)), "archivos": len(trozos), "palabras": total}


RELACIONES = {
    "menciona": "references", "relacionado": "conceptually_related_to", "comparte_datos": "shares_data_with",
    "parecido": "semantically_similar_to", "motivo": "rationale_for", "usa": "references", "compra": "references",
}


def montar(raiz: Path) -> dict:
    """Convierte la extracción compacta de Spider al formato de Graphify y construye el mapa."""
    f = raiz / SALIDA / "extraccion.json"
    if not f.exists():
        sys.exit("No encuentro spider-out/extraccion.json. Primero Claude tiene que escribir la extracción.")
    ext = json.loads(f.read_text())
    avisos, ids = [], set()
    nodos, conex = [], []
    for n in ext.get("nodos", []):
        i = sin_acentos(n.get("id") or n.get("nombre", ""))
        if not i or i in ids:
            continue
        arch = n.get("archivo") or ""
        if arch and not (raiz / arch).exists():
            avisos.append(f"archivo inexistente en nodo {i}: {arch}")
        ids.add(i)
        nodos.append(dict(id=i, label=n.get("nombre", i), file_type="concept" if n.get("tipo") != "documento" else "document",
                          source_file=arch, source_location=None, source_url=None, captured_at=None, author=None, contributor=None))
    for c in ext.get("conexiones", []):
        a, b = sin_acentos(c.get("de", "")), sin_acentos(c.get("a", ""))
        if a not in ids or b not in ids:
            avisos.append(f"conexión descartada (nodo desconocido): {c.get('de')} → {c.get('a')}")
            continue
        seguro = c.get("seguro", True)
        conex.append(dict(source=a, target=b, relation=RELACIONES.get(c.get("relacion", "menciona"), "references"),
                          confidence="EXTRACTED" if seguro else "INFERRED", confidence_score=1.0 if seguro else 0.75,
                          source_file=c.get("archivo", ""), source_location=None, weight=1.0))
    from graphify.build import build_from_json
    from graphify.cluster import cluster, score_all
    from graphify.analyze import god_nodes, surprising_connections, suggest_questions
    from graphify.report import generate
    from graphify.export import to_json
    from graphify.detect import detect
    salida = raiz / "graphify-out"
    salida.mkdir(exist_ok=True)
    (salida / ".graphify_root").write_text(str(raiz))
    G = build_from_json(dict(nodes=nodos, edges=conex, hyperedges=[], input_tokens=0, output_tokens=0), root=str(raiz), directed=False)
    if G.number_of_nodes() == 0:
        sys.exit("El mapa ha salido vacío: la extracción no tenía nodos válidos.")
    com = cluster(G)
    coh = score_all(G, com)
    etiquetas = {int(k): v for k, v in ext.get("grupos", {}).items()} if ext.get("grupos") else {}
    labels = {c: etiquetas.get(c, f"Grupo {c}") for c in com}
    q = suggest_questions(G, com, labels)
    to_json(G, com, str(salida / "graph.json"), force=True)
    (salida / "GRAPH_REPORT.md").write_text(generate(G, com, coh, labels, god_nodes(G), surprising_connections(G, com),
                                                    detect(raiz), {"input": 0, "output": 0}, str(raiz), suggested_questions=q))
    return {"nodos": G.number_of_nodes(), "conexiones": G.number_of_edges(), "grupos": len(com), "avisos": avisos[:20]}


def buscar(raiz: Path, pregunta: str, max_archivos: int = 4, max_lineas: int = 80) -> str:
    """Una sola orden: consulta el mapa y devuelve los trozos de archivo relevantes (menos pasos, menos tokens)."""
    grafo = raiz / "graphify-out" / "graph.json"
    if not grafo.exists():
        return "No hay mapa en esta carpeta. Lee los archivos directamente."
    out = subprocess.run([sys.executable, "-m", "graphify", "query", pregunta, "--graph", str(grafo), "--budget", "2500"],
                         capture_output=True, text=True).stdout
    nodos = [l for l in out.splitlines() if l.startswith("NODE ")]
    # Ordenamos por parecido con la pregunta (raíces de 4 letras), para que el archivo clave salga primero.
    raices = {w[:4] for w in sin_acentos(pregunta).split("_") if len(w) > 3}
    punt = lambda l: len(raices & {w[:4] for w in sin_acentos(l.split("[src=")[0]).split("_") if len(w) > 3})
    nodos.sort(key=punt, reverse=True)
    fuentes = []
    for l in nodos:
        m = re.search(r"src=([^\s\]]+)", l)
        if m and m.group(1) not in fuentes and m.group(1) != "None":
            fuentes.append(m.group(1))
    partes = ["## Lo que dice el mapa", *[re.sub(r" loc=None| community=\d+", "", l[5:]) for l in nodos[:25]], ""]
    for rel in fuentes[:max_archivos]:
        p = raiz / rel
        if not p.exists():
            continue
        if p.suffix.lower() in {".xlsx", ".csv"}:
            partes.append(f"## {rel}\n(Tabla: para cifras usa `spider informe-ventas .`)\n")
            continue
        lineas = texto_archivo(p, raiz).splitlines()
        partes.append(f"## {rel}\n" + "\n".join(lineas[:max_lineas]) + ("\n(…)" if len(lineas) > max_lineas else "") + "\n")
    if len(fuentes) > max_archivos:
        partes.append("Otros archivos relacionados: " + ", ".join(fuentes[max_archivos:max_archivos + 8]))
    return "\n".join(partes)


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    orden, raiz = sys.argv[1], Path(sys.argv[2]).expanduser().resolve()
    if not raiz.is_dir():
        sys.exit(f"No encuentro la carpeta {raiz}")
    as_json = "--json" in sys.argv
    if orden == "preparar":
        r = preparar(raiz)
        print(json.dumps(r, ensure_ascii=False, indent=1) if as_json else texto_preparar(r))
    elif orden == "cambios":
        print(json.dumps(cambios(raiz), ensure_ascii=False, indent=1))
    elif orden == "marcar":
        marcar(raiz)
        print("Foto guardada.")
    elif orden == "informe-ventas":
        r = informe_ventas(raiz)
        print(json.dumps(r, ensure_ascii=False, indent=1) if as_json else texto_ventas(r))
    elif orden == "ahorro":
        pregunta = next((a for a in sys.argv[3:] if not a.startswith("--")), "resumen del negocio")
        print(json.dumps(ahorro(raiz, pregunta), ensure_ascii=False, indent=1))
    elif orden == "texto":
        print(json.dumps(texto(raiz), ensure_ascii=False))
    elif orden == "montar":
        print(json.dumps(montar(raiz), ensure_ascii=False, indent=1))
    elif orden == "buscar":
        pregunta = next((a for a in sys.argv[3:] if not a.startswith("--")), "")
        print(buscar(raiz, pregunta))
    elif orden == "consulta-obligatoria":
        print("Regla escrita en", consulta_obligatoria(raiz))
    else:
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
