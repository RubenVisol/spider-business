"""Lectura de tablas de negocio y cuentas de ventas para Spider.

Pensado para exportaciones reales en español y en inglés: Excel con título encima de la cabecera,
CSV con punto y coma, miles con punto, decimales con coma, fechas dd/mm/aaaa, Stripe, varias monedas.
"""
from __future__ import annotations

import csv
import datetime as dt
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

TABLAS = {".csv", ".tsv"}


def norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


# ------------------------------------------------------------------ lectura
def decodificar(crudo: bytes) -> str:
    if crudo[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return crudo.decode("utf-16")
    if crudo[:3] == b"\xef\xbb\xbf":
        return crudo[3:].decode("utf-8", errors="replace")
    try:
        return crudo.decode("utf-8")
    except UnicodeDecodeError:
        return crudo.decode("cp1252", errors="replace")


def fila_cabecera(filas: list[list]) -> int:
    """Primera fila que parece una cabecera: al menos 2 celdas de texto y, si es posible, alguna palabra de columna conocida."""
    conocidas = {k for v in SIN.values() for k in v}
    mejor = 0
    for i, f in enumerate(filas[:15]):
        textos = [norm(c) for c in f if isinstance(c, str) and c.strip() and not re.fullmatch(r"[\d.,\s€$-]+", c)]
        if len(textos) >= 2:
            if any(any(k in t for k in conocidas) for t in textos):
                return i
            if not mejor:
                mejor = i
    return mejor


def a_dicts(filas: list[list]) -> list[dict]:
    filas = [list(f) for f in filas if any(c not in (None, "") for c in f)]
    if not filas:
        return []
    h = fila_cabecera(filas)
    cab, vistos = [], {}
    for i, c in enumerate(filas[h]):
        nombre = str(c).strip() if c not in (None, "") else f"col{i}"
        if nombre in vistos:
            vistos[nombre] += 1
            nombre = f"{nombre}_{vistos[nombre]}"
        vistos.setdefault(nombre, 0)
        cab.append(nombre)
    return [dict(zip(cab, f)) for f in filas[h + 1:]]


def leer_tabla(p: Path) -> list[tuple[str, list[dict]]]:
    """[(hoja, filas)] de un CSV, TSV o Excel. Detecta separador, codificación y fila de cabecera."""
    suf = p.suffix.lower()
    if suf in TABLAS:
        texto = decodificar(p.read_bytes()).replace("\x00", "")
        try:
            dialecto = csv.Sniffer().sniff(texto[:4000], delimiters=",;\t|")
        except csv.Error:
            dialecto = csv.excel_tab if suf == ".tsv" else csv.excel
        return [(p.stem, a_dicts(list(csv.reader(texto.splitlines(), dialect=dialecto))))]
    if suf == ".xlsx":
        import openpyxl  # lo instala el instalador de Spider
        wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
        return [(ws.title, a_dicts(list(ws.iter_rows(values_only=True)))) for ws in wb.worksheets]
    return []


# ------------------------------------------------------------------ valores
def numero(v) -> float | None:
    """Convierte importes en formato español o inglés: 1.490 · 1.234,56 · 1,234.56 · 18,5 · -45 · (45)."""
    if v is None or v == "" or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    negativo = s.startswith("-") or (s.startswith("(") and s.endswith(")"))
    s = re.sub(r"[^\d,.]", "", s)
    if not s or not re.search(r"\d", s):
        return None
    if "," in s and "." in s:
        dec = "," if s.rfind(",") > s.rfind(".") else "."
        s = s.replace("." if dec == "," else ",", "").replace(",", ".")
    elif s.count(".") > 1 or s.count(",") > 1:
        s = s.replace(".", "").replace(",", "")  # 1.234.567
    else:
        sep = "," if "," in s else ("." if "." in s else None)
        if sep:
            ent, dec = s.split(sep)
            if len(dec) == 3 and ent not in ("", "0"):
                s = ent + dec  # separador de miles: 1.490 / 1,490
            else:
                s = ent + "." + dec
    try:
        n = float(s)
    except ValueError:
        return None
    return -n if negativo else n


def mes(v) -> str | None:
    if isinstance(v, (dt.datetime, dt.date)):
        return f"{v.year:04d}-{v.month:02d}"
    s = str(v or "").strip()
    m = re.match(r"(\d{4})[-/.](\d{1,2})", s)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}"
    m = re.match(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})", s)
    if m:
        a = int(m.group(3))
        a = a + 2000 if a < 100 else a
        d, mm = int(m.group(1)), int(m.group(2))
        if mm > 12 and d <= 12:  # formato estadounidense mm/dd
            d, mm = mm, d
        return f"{a:04d}-{mm:02d}"
    return None


COBRADO = {"si", "s", "yes", "y", "true", "1", "pagado", "pagada", "cobrado", "cobrada", "paid", "succeeded",
           "completado", "completada", "complete", "completed", "ok", "x"}
PENDIENTE = {"no", "n", "false", "0", "pendiente", "unpaid", "open", "vencida", "vencido", "impagada", "impagado",
             "sin_cobrar", "pending", "overdue", "due"}
EXCLUIR = {"failed", "fallido", "fallida", "refunded", "reembolsado", "reembolsada", "devuelto", "devuelta",
           "anulado", "anulada", "cancelado", "cancelada", "canceled", "cancelled", "void", "rechazado", "rechazada"}


def estado(v) -> str:
    s = norm(v)
    if not s:
        return "sin_dato"
    if s in EXCLUIR or any(s.startswith(e) for e in EXCLUIR):
        return "excluir"
    if s in COBRADO:
        return "cobrado"
    if s in PENDIENTE:
        return "pendiente"
    return "sin_dato"


# ------------------------------------------------------------------ columnas
SIN = {
    "importe": ["total", "importe", "amount", "importe_total", "total_factura", "venta", "ventas", "ingreso", "ingresos",
                "facturado", "monto", "valor", "precio", "price", "net", "neto"],
    "cliente": ["cliente", "customer_description", "customer_name", "customer", "nombre", "client", "empresa",
                "comprador", "razon_social", "name"],
    "servicio": ["servicio", "producto", "concepto", "description", "descripcion", "plan", "product", "item", "oferta"],
    "fecha": ["fecha", "created_date", "date", "mes", "month", "periodo", "dia", "fecha_factura"],
    "estado": ["estado", "status", "pagada", "pagado", "cobrado", "cobrada", "paid", "estado_pago", "cobro"],
    "moneda": ["moneda", "currency", "divisa"],
}
# Columnas que parecen importes pero no lo son
NO_IMPORTE = ("iva", "tax", "impuesto", "fee", "comision", "refund", "reembols", "devol", "base", "converted",
              "descuento", "discount", "coste", "cost", "unit", "unitario", "id", "telefono", "cp", "cantidad", "qty")
NO_CLIENTE = ("id", "email", "mail", "telefono", "phone", "nif", "cif", "dni")


def columna(cab: list[str], tipo: str) -> str | None:
    n = {c: norm(c) for c in cab}
    malos = NO_IMPORTE if tipo == "importe" else (NO_CLIENTE if tipo == "cliente" else ())
    validas = {c: v for c, v in n.items() if not any(m in v.split("_") or v.startswith(m) for m in malos)}
    for clave in SIN[tipo]:
        for c, v in validas.items():
            if v == clave:
                return c
    for clave in SIN[tipo]:
        for c, v in validas.items():
            if v.startswith(clave + "_") or v.endswith("_" + clave) or clave in v.split("_"):
                return c
    return None


def moneda_de(f: dict, col_moneda: str | None, col_importe: str) -> str:
    if col_moneda and f.get(col_moneda):
        m = str(f[col_moneda]).strip().upper()
        return {"€": "EUR", "$": "USD", "US$": "USD"}.get(m, m)
    txt = str(f.get(col_importe, "")) + " " + col_importe
    if "$" in txt or "usd" in txt.lower():
        return "USD"
    return "EUR"


# ------------------------------------------------------------------ clasificación de tablas
NOMBRES_NO_VENTA = ("gasto", "compra", "proveedor", "coste", "costo", "devoluc", "tarifa", "precio", "presupuesto",
                    "nomina", "expense", "purchase", "refund", "price", "cost")
NOMBRES_RESUMEN = ("resumen", "summary", "total", "balance")


NOMBRES_VENTA = ("venta", "factur", "ingreso", "cobro", "sales", "invoice", "payment", "pago", "pedido", "order")
GENERICOS = ("hoja", "sheet", "tabla", "datos", "data")


def clasificar(archivo: str, hoja: str, filas: list[dict]) -> tuple[str, dict]:
    """Devuelve (tipo, columnas). tipo: ventas | resumen | descartada (con motivo).
    Manda el nombre de la hoja; el del archivo solo cuenta si la hoja tiene un nombre genérico (Hoja1, Sheet1) o es un CSV."""
    if not filas:
        return "descartada", {"motivo": "vacía"}
    cab = list(filas[0].keys())
    cols = {k: columna(cab, k) for k in SIN}
    h, a = norm(hoja), norm(archivo)
    generica = h == a or not h or any(h.startswith(g) for g in GENERICOS)
    n = a if generica else h
    if any(x in n for x in NOMBRES_VENTA) and not any(x in n for x in NOMBRES_NO_VENTA if x not in ("gasto",)) and cols["importe"]:
        if cols["fecha"]:
            return "ventas", cols
    if not cols["importe"]:
        return "descartada", {"motivo": "no tiene columna de importe"}
    if any(x in n for x in NOMBRES_NO_VENTA):
        return "descartada", {"motivo": "por su nombre parece de gastos, compras, devoluciones o precios", **cols}
    if any(x in n for x in NOMBRES_RESUMEN) or (cols["fecha"] and not cols["cliente"] and not cols["servicio"] and len(cab) <= 3):
        return "resumen", cols
    if not cols["fecha"]:
        return "descartada", {"motivo": "no tiene columna de fecha: puede ser una lista de precios o de contactos (dime si es de ventas)", **cols}
    return "ventas", cols


def es_fila_total(f: dict) -> bool:
    return any(isinstance(v, str) and norm(v) in ("total", "totales", "suma", "subtotal", "total_general") for v in f.values())


# ------------------------------------------------------------------ informe
def informe(archivos: list[Path], raiz: Path, incluir: set[str] | None = None, excluir: set[str] | None = None) -> dict:
    incluir, excluir = incluir or set(), excluir or set()
    usadas, descartadas, resumenes = [], [], []
    tot = defaultdict(float)
    pend = defaultdict(float)
    sin_dato = defaultdict(float)
    devol = defaultdict(float)
    excl = defaultdict(float)
    por = {k: defaultdict(lambda: defaultdict(float)) for k in ("servicio", "cliente", "mes")}
    filas_n = 0
    hay_estado = False
    for p in archivos:
        try:
            hojas = leer_tabla(p)
        except Exception as e:
            descartadas.append({"tabla": str(p.relative_to(raiz)), "motivo": f"no se pudo leer ({e.__class__.__name__})"})
            continue
        for hoja, filas in hojas:
            ref = str(p.relative_to(raiz)) + ("" if p.suffix.lower() in TABLAS else f" › {hoja}")
            tipo, cols = clasificar(p.stem, hoja, filas)
            if ref in incluir and tipo != "ventas":
                tipo = "ventas"
                cab = list(filas[0].keys()) if filas else []
                cols = {k: columna(cab, k) for k in SIN}
            if ref in excluir:
                tipo, cols = "descartada", {"motivo": "la has excluido tú"}
            if tipo == "descartada":
                descartadas.append({"tabla": ref, "motivo": cols.get("motivo")})
                continue
            if tipo == "resumen":
                resumenes.append((ref, filas, cols))
                continue
            imp = cols["importe"]
            n_tabla = 0
            for f in filas:
                if es_fila_total(f):
                    continue
                v = numero(f.get(imp))
                if v is None:
                    continue
                mon = moneda_de(f, cols["moneda"], imp)
                est = estado(f.get(cols["estado"])) if cols["estado"] else "sin_dato"
                if cols["estado"]:
                    hay_estado = True
                if est == "excluir":
                    excl[mon] += v
                    continue
                if v < 0:
                    devol[mon] += v
                    continue
                n_tabla += 1
                tot[mon] += v
                if est == "pendiente":
                    pend[mon] += v
                elif est == "sin_dato" and cols["estado"]:
                    sin_dato[mon] += v
                for k, col in (("servicio", cols["servicio"]), ("cliente", cols["cliente"])):
                    if col:
                        por[k][mon][str(f.get(col) or "sin dato").strip()] += v
                if cols["fecha"]:
                    por["mes"][mon][mes(f.get(cols["fecha"])) or "sin fecha"] += v
            filas_n += n_tabla
            usadas.append({"tabla": ref, "filas": n_tabla,
                           "columnas": {k: v for k, v in cols.items() if v and k != "motivo"}})
    # Descuadres: comparar los resúmenes mensuales con lo calculado
    descuadres = []
    for ref, filas, cols in resumenes:
        cab = list(filas[0].keys())
        cm = cols["fecha"] or next((c for c in cab if norm(c) in ("mes", "month", "periodo")), None)
        ci = cols["importe"]
        for f in filas:
            m, v = mes(f.get(cm)) if cm else None, numero(f.get(ci))
            if not m or v is None:
                continue
            mon_r = moneda_de(f, cols["moneda"], ci)
            calc = por["mes"].get(mon_r, {}).get(m, 0)
            if calc and abs(calc - v) > max(1, 0.01 * v):
                descuadres.append({"mes": m, "resumen": v, "calculado": round(calc, 2), "diferencia": round(v - calc, 2), "tabla": ref, "moneda": mon_r})
    ordenar = lambda d: {mon: dict(sorted(x.items(), key=lambda kv: -kv[1])) for mon, x in d.items()}
    return {
        "total": {k: round(v, 2) for k, v in tot.items()},
        "pendiente": {k: round(v, 2) for k, v in pend.items()} if hay_estado else None,
        "sin_dato_de_cobro": {k: round(v, 2) for k, v in sin_dato.items() if v},
        "devoluciones": {k: round(v, 2) for k, v in devol.items() if v},
        "excluidas_fallidas_o_reembolsadas": {k: round(v, 2) for k, v in excl.items() if v},
        "filas": filas_n,
        "por_servicio": ordenar(por["servicio"]),
        "por_cliente": ordenar(por["cliente"]),
        "por_mes": {mon: dict(sorted(x.items())) for mon, x in por["mes"].items()},
        "tablas_usadas": usadas,
        "tablas_resumen": [r[0] for r in resumenes],
        "tablas_descartadas": descartadas,
        "descuadres": descuadres,
    }


def dinero(x: float, mon: str) -> str:
    simb = {"EUR": "€", "USD": "$"}.get(mon, mon)
    s = f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if s.endswith(",00"):
        s = s[:-3]
    return f"{s} {simb}"


def texto_informe(r: dict) -> str:
    if not r["tablas_usadas"]:
        t = ["No he encontrado ninguna tabla de ventas."]
        if r["tablas_descartadas"]:
            t.append("Tablas que he visto y no he sumado:")
            t += [f"  · {d['tabla']}: {d['motivo']}" for d in r["tablas_descartadas"]]
            t.append("Si alguna es de ventas, dímelo y la incluyo (spider informe-ventas . --incluir \"<tabla>\").")
        return "\n".join(t)
    t = ["ANTES DE NADA, comprueba que estas son tus tablas de ventas:"]
    for u in r["tablas_usadas"]:
        c = u["columnas"]
        t.append(f"  ✔ {u['tabla']} ({u['filas']} ventas) · importe: «{c.get('importe')}»"
                 + (f" · cliente: «{c['cliente']}»" if c.get("cliente") else "")
                 + (f" · fecha: «{c['fecha']}»" if c.get("fecha") else "")
                 + (f" · cobro: «{c['estado']}»" if c.get("estado") else ""))
    for d in r["tablas_descartadas"]:
        t.append(f"  ✘ {d['tabla']}: no sumada ({d['motivo']})")
    for s in r["tablas_resumen"]:
        t.append(f"  ≈ {s}: es un resumen; no la sumo, la uso para buscar descuadres")
    t.append("")
    monedas = list(r["total"].keys())
    if len(monedas) > 1:
        t.append("Hay varias monedas: las doy por separado, sin mezclarlas.")
    for mon in monedas:
        t.append(f"VENTAS TOTALES: {dinero(r['total'][mon], mon)}")
        if r["pendiente"] is None:
            t.append("  Pendiente de cobro: no lo sé (las tablas no dicen si está cobrado).")
        else:
            t.append(f"  Pendiente de cobro: {dinero(r['pendiente'].get(mon, 0), mon)}")
            if r["sin_dato_de_cobro"].get(mon):
                t.append(f"  Sin dato de cobro (celda vacía o desconocida): {dinero(r['sin_dato_de_cobro'][mon], mon)}")
        if r["devoluciones"].get(mon):
            t.append(f"  Devoluciones (importes negativos, no sumados): {dinero(r['devoluciones'][mon], mon)}")
        if r["excluidas_fallidas_o_reembolsadas"].get(mon):
            t.append(f"  Cobros fallidos, reembolsados o anulados (no sumados): {dinero(r['excluidas_fallidas_o_reembolsadas'][mon], mon)}")
        if r["por_servicio"].get(mon):
            t.append("  Por servicio:")
            t += [f"    · {k}: {dinero(v, mon)} ({v / r['total'][mon] * 100:.0f} %)" for k, v in list(r["por_servicio"][mon].items())[:10]]
        if r["por_cliente"].get(mon):
            t.append("  Clientes que más facturan:")
            t += [f"    · {k}: {dinero(v, mon)}" for k, v in list(r["por_cliente"][mon].items())[:5]]
        if r["por_mes"].get(mon):
            t.append("  Por mes:")
            t += [f"    · {k}: {dinero(v, mon)}" for k, v in r["por_mes"][mon].items()]
        t.append("")
    if r["descuadres"]:
        t.append("⚠ DESCUADRES ENCONTRADOS:")
        for d in r["descuadres"]:
            mo = d.get("moneda", "EUR")
            t.append(f"  · {d['mes']}: el resumen ({d['tabla']}) dice {dinero(d['resumen'], mo)}, "
                     f"pero las ventas suman {dinero(d['calculado'], mo)}. Diferencia: {dinero(d['diferencia'], mo)}.")
    t.append("Las cuentas las hace el programa, no la IA. Si una tabla está mal clasificada, dímelo y la cambio.")
    return "\n".join(t)
