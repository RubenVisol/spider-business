#!/usr/bin/env python3
"""Spider: ayudante de Graphify pensado para negocios y para gente que no programa.

Órdenes:
  preparar <carpeta>        inventario, tablas CSV convertidas, presupuesto de tokens y aviso de carpeta pequeña
  cambios <carpeta>         qué archivos han cambiado desde la última vez que se construyó el mapa
  marcar <carpeta>          guarda la "foto" de los archivos (se usa al terminar de construir el mapa)
  informe-ventas <carpeta>  suma ventas de los Excel y CSV: por servicio, cliente, mes y lo que falta por cobrar
  ahorro <carpeta> "pregunta"  compara cuántos tokens cuesta leerlo todo frente a consultar el mapa
  consulta-obligatoria <carpeta>  escribe en CLAUDE.md la regla de mirar el mapa antes de responder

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

# Coste fijo aproximado de una construcción con Graphify: su manual (~6.700 palabras)
# más las instrucciones que recibe cada lector de documentos (~1.300 palabras por tanda).
TOKENS_MANUAL = 9000
TOKENS_POR_TANDA = 2000
ARCHIVOS_POR_TANDA = 15
PALABRAS_MINIMAS = 20000  # por debajo, todo cabe en una conversación y el mapa sobra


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
    res = {
        "carpeta": str(raiz),
        "inventario": {k: {"archivos": v[0], "palabras": v[1]} for k, v in inv.items()},
        "tablas_csv_convertidas": [str(t.relative_to(raiz)) for t in tablas],
        "no_se_leen": sin_leer[:50],
        "palabras_totales": total,
        "tokens_estimados": {"minimo": minimo, "maximo": maximo},
        "carpeta_pequena": total < PALABRAS_MINIMAS,
    }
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
    out = subprocess.run([sys.executable, "-m", "graphify", "query", pregunta, "--graph", str(grafo)], capture_output=True, text=True).stdout
    consulta = int(len(out.split()) * 1.4)
    return {"leer_todo": leer_todo, "consultar_mapa": consulta,
            "veces_menos": round(leer_todo / consulta, 1) if consulta else None}


# ---------------------------------------------------------------- consulta obligatoria
REGLA = """<!-- spider:inicio -->
## Spider: mira el mapa antes de responder

Esta carpeta tiene un mapa de Spider en `graphify-out/`.
Antes de responder cualquier pregunta sobre este negocio (clientes, llamadas, guiones, números, ofertas):
1. Ejecuta `graphify query "<la pregunta>" --graph graphify-out/graph.json` y usa los archivos que señale.
2. Si la pregunta pide cifras, ejecuta `spider informe-ventas .` y usa sus totales; no sumes de memoria.
3. Abre solo los archivos que el mapa señale. No leas carpetas enteras.
4. Si el mapa no encuentra nada, dilo y busca tú en las carpetas.
<!-- spider:fin -->
"""


def consulta_obligatoria(raiz: Path) -> str:
    f = raiz / "CLAUDE.md"
    previo = f.read_text() if f.exists() else ""
    previo = re.sub(r"<!-- spider:inicio -->.*?<!-- spider:fin -->\n?", "", previo, flags=re.S)
    f.write_text((previo.rstrip() + "\n\n" if previo.strip() else "") + REGLA)
    return str(f)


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
    elif orden == "consulta-obligatoria":
        print("Regla escrita en", consulta_obligatoria(raiz))
    else:
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
