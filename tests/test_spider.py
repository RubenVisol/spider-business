"""Pruebas automáticas de Spider. Ejecutar:  python3 tests/test_spider.py   (o con pytest)"""
import csv, json, subprocess, sys, tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "skill" / "spider" / "scripts"))
import tablas  # noqa: E402
SPIDER = [sys.executable, str(AQUI.parent / "skill" / "spider" / "scripts" / "spider.py")]


def test_numeros():
    casos = {"1.490": 1490, "1.234,56": 1234.56, "1,234.56": 1234.56, "18,5": 18.5, "350,00": 350, "1.234.567": 1234567,
             "45.00": 45, "0.5": 0.5, "-45": -45, "(45)": -45, "1.490 €": 1490, "$1,490.00": 1490, "": None, "abc": None, 12: 12}
    for txt, esperado in casos.items():
        assert tablas.numero(txt) == esperado, (txt, tablas.numero(txt), esperado)


def test_meses():
    assert tablas.mes("15/09/2026") == "2026-09"
    assert tablas.mes("2026-10-21 10:00:00") == "2026-10"
    assert tablas.mes("03/09/26") == "2026-09"
    assert tablas.mes("2026-08") == "2026-08"


def test_estados():
    assert tablas.estado("Pagada") == "cobrado" and tablas.estado("Cobrada") == "cobrado" and tablas.estado("Sí") == "cobrado"
    assert tablas.estado("Pendiente") == "pendiente" and tablas.estado("No") == "pendiente"
    assert tablas.estado("") == "sin_dato"
    assert tablas.estado("Refunded") == "excluir" and tablas.estado("Failed") == "excluir"


def escribir_csv(p, filas, sep=",", cod="utf-8"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(("\r\n".join(sep.join(map(str, f)) for f in filas) + "\r\n").encode(cod))


def informe(carpeta):
    r = subprocess.run(SPIDER + ["informe-ventas", str(carpeta), "--json", "--sin-preguntar"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_negocio_espanol():
    with tempfile.TemporaryDirectory(dir=Path.home()) as d:
        d = Path(d)
        escribir_csv(d / "crm" / "ventas.csv", [["Fecha", "Cliente", "Servicio", "Importe", "Estado"],
                                                ["15/09/2026", "José Núñez", "Bono", "1.490", "Pagada"],
                                                ["02/10/2026", "María Peña", "Láser", "350,00", "Pendiente"],
                                                ["05/10/2026", "Ramón", "Corte", "18,5", ""],
                                                ["06/10/2026", "Lucía", "Tinte", "-60", "Pagada"]], sep=";", cod="cp1252")
        escribir_csv(d / "ofertas" / "tarifas.csv", [["servicio", "precio"], ["Bono", "1490"]])
        escribir_csv(d / "contactos.csv", [["nombre", "valor"], ["Nuria", "75"]])
        escribir_csv(d / "resumen-ventas-2026.csv", [["mes", "ventas"], ["2026-09", "1.490"]])  # resumen: no se suma
        escribir_csv(d / "ventas-octubre.csv", [["fecha", "cliente", "total"], ["01/11/2026", "Ana", "2.100"]])
        r = informe(d)
        assert r["total"] == {"SIN_CONFIRMAR": 1490 + 350 + 18.5 + 2100}, r["total"]  # sin ajustes no supone euros
        subprocess.run(SPIDER + ["ajustes", str(d), "--moneda", "EUR"], check=True, capture_output=True)
        r = informe(d)
        assert r["total"] == {"EUR": 1490 + 350 + 18.5 + 2100}, r["total"]
        assert r["pendiente"]["EUR"] == 350
        assert r["sin_dato_de_cobro"]["EUR"] == 18.5
        assert r["devoluciones"]["EUR"] == -60
        assert r["por_mes"]["EUR"]["2026-09"] == 1490
        descartadas = {x["tabla"] for x in r["tablas_descartadas"]}
        assert "ofertas/tarifas.csv" in descartadas and "contactos.csv" in descartadas
        assert "resumen-ventas-2026.csv" in r["tablas_resumen"]


def test_stripe_y_excel():
    import openpyxl
    with tempfile.TemporaryDirectory(dir=Path.home()) as d:
        d = Path(d)
        escribir_csv(d / "stripe.csv", [["id", "Created date (UTC)", "Amount", "Amount Refunded", "Currency", "Status", "Customer ID", "Customer Description"],
                                        ["ch_1", "2026-09-01 10:00", "890.00", "0.00", "usd", "Paid", "cus_1", "Ana"],
                                        ["ch_2", "2026-09-02 10:00", "45.00", "0.00", "usd", "Failed", "cus_2", "Luis"],
                                        ["ch_3", "2026-09-03 10:00", "120.50", "120.50", "usd", "Refunded", "cus_3", "Eva"]])
        wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Facturas 2026"
        ws.append(["Facturación 2026"]); ws.append([])
        ws.append(["Nº", "Fecha", "Cliente", "Base imponible", "Importe IVA", "Total", "Pagada"])
        ws.append(["F1", "2026-09-10", "Ana", 100, 21, 121, "Sí"]); ws.append(["F2", "2026-10-10", "Eva", 200, 42, 242, "No"])
        ws.append(["TOTAL", "", "", 300, 63, 363, ""])
        ws2 = wb.create_sheet("Compras proveedores"); ws2.append(["fecha", "proveedor", "importe"]); ws2.append(["2026-09-01", "X", 780])
        ws3 = wb.create_sheet("Resumen"); ws3.append(["mes", "total"]); ws3.append(["2026-09", 500])
        wb.save(d / "facturacion.xlsx")
        wb2 = openpyxl.Workbook(); w = wb2.active; w.title = "Facturas recibidas"
        w.append(["Fecha", "Proveedor", "Total"]); w.append(["2026-09-05", "Luz SA", 90])
        wb2.save(d / "facturas-recibidas-2026.xlsx")
        subprocess.run(SPIDER + ["ajustes", str(d), "--moneda", "EUR"], check=True, capture_output=True)
        r = informe(d)
        assert r["total"]["USD"] == 890 and r["excluidas_fallidas_o_reembolsadas"]["USD"] == 165.5
        assert r["total"]["EUR"] == 363 and r["pendiente"]["EUR"] == 242
        assert "Ana" in r["por_cliente"]["USD"]
        assert any(x["mes"] == "2026-09" and x["resumen"] == 500 for x in r["descuadres"])
        assert any("recibidas" in x["tabla"] for x in r["tablas_descartadas"])


def test_duplicados_y_mixtos():
    import openpyxl
    with tempfile.TemporaryDirectory(dir=Path.home()) as d:
        d = Path(d)
        escribir_csv(d / "stripe.csv", [["Created date (UTC)", "Amount", "Currency", "Status", "Customer Description"],
                                        ["2026-09-01", "890.00", "eur", "Paid", "Ana"]])
        escribir_csv(d / "mis-ventas.csv", [["fecha", "cliente", "importe"], ["01/09/2026", "ana@correo.com", "890"]])
        wb = openpyxl.Workbook(); wb.active.title = "Hoja1"
        wb.active.append(["fecha", "concepto", "importe"]); wb.active.append(["2026-09-01", "Alquiler", 700])
        wb.save(d / "gastos-y-ventas.xlsx")
        subprocess.run(SPIDER + ["ajustes", str(d), "--moneda", "EUR"], check=True, capture_output=True)
        r = informe(d)
        assert r["posibles_duplicados"], r
        assert any("gastos-y-ventas" in x["tabla"] for x in r["tablas_descartadas"])


def test_fechas_eeuu_y_peso():
    with tempfile.TemporaryDirectory(dir=Path.home()) as d:
        d = Path(d)
        escribir_csv(d / "sales.csv", [["date", "customer", "amount"], ["03/04/2026", "Joe", "$1,200.50"]], sep=";")
        subprocess.run(SPIDER + ["ajustes", str(d), "--moneda", "MXN", "--fechas", "mdy"], check=True, capture_output=True)
        r = informe(d)
        assert r["total"] == {"MXN": 1200.5} and "2026-03" in r["por_mes"]["MXN"], r


def test_fechas_por_columna_y_stripe_parcial():
    with tempfile.TemporaryDirectory(dir=Path.home()) as d:
        d = Path(d)
        escribir_csv(d / "quickbooks.csv", [["date", "customer", "amount"], ["09/15/2026", "Joe", "100"], ["10/05/2026", "Ann", "50"]], sep=";")
        escribir_csv(d / "stripe.csv", [["Created date (UTC)", "Amount", "Amount Refunded", "Currency", "Status", "Customer Description"],
                                        ["2026-09-01", "1000.00", "400.00", "usd", "Paid", "Eva"],
                                        ["2026-09-02", "50.00", "0.00", "usd", "Uncaptured", "Leo"]])
        subprocess.run(SPIDER + ["ajustes", str(d), "--moneda", "USD"], check=True, capture_output=True)
        r = informe(d)
        assert r["por_mes"]["USD"].get("2026-10") == 50, r["por_mes"]
        assert r["total"]["USD"] == 100 + 50 + 600, r["total"]


def test_documento_largo_troceado():
    with tempfile.TemporaryDirectory(dir=Path.home()) as d:
        d = Path(d)
        (d / "llamada-larga.txt").write_text(("palabra " * 20000).strip())
        out = json.loads(subprocess.run(SPIDER + ["texto", str(d)], capture_output=True, text=True).stdout)
        assert len(out["partes"]) >= 3
        for parte in out["partes"]:
            t = (d / parte).read_text()
            assert len(t.split()) <= 5200 and max(len(l) for l in t.splitlines()) <= 1500


def test_ejemplo():
    with tempfile.TemporaryDirectory(dir=Path.home()) as d:
        import shutil
        e = Path(d) / "ej"; shutil.copytree(AQUI.parent / "ejemplo-negocio", e)
        r = informe(e)
        assert r["total"] == {"EUR": 19630} and r["pendiente"]["EUR"] == 780
        assert {x["mes"] for x in r["descuadres"]} == {"2026-09", "2026-10"}


def test_buscar_por_ideas():
    """El mapa de ejemplo construido con la extracción de referencia debe encontrar al cliente en riesgo."""
    import shutil
    with tempfile.TemporaryDirectory(dir=Path.home()) as d:
        d = Path(d) / "negocio"
        shutil.copytree(AQUI.parent / "ejemplo-negocio", d)
        (d / "spider-out").mkdir()
        shutil.copy(AQUI / "extraccion-ejemplo.json", d / "spider-out" / "extraccion.json")
        r = subprocess.run(SPIDER + ["montar", str(d)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        for q in ["¿Qué clientes se me van?", "impagos", "¿Quién está descontento?", "¿Quién no ha pagado?"]:
            out = subprocess.run(SPIDER + ["buscar", str(d), q], capture_output=True, text=True).stdout
            primeras = "\n".join(out.splitlines()[:5])
            assert "forja" in primeras.lower(), (q, primeras)
        out = subprocess.run(SPIDER + ["buscar", str(d), "astronautas en marte"], capture_output=True, text=True).stdout
        assert out.startswith("NO HE ENCONTRADO")
        r = subprocess.run(SPIDER + ["ahorro", str(d), "astronautas en marte"], capture_output=True, text=True).stdout
        assert "error" in r


def test_pregunta_moneda():
    with tempfile.TemporaryDirectory(dir=Path.home()) as d:
        d = Path(d)
        escribir_csv(d / "ventas.csv", [["fecha", "cliente", "importe"], ["01/09/2026", "Ana", "100"]])
        out = subprocess.run(SPIDER + ["informe-ventas", str(d)], capture_output=True, text=True).stdout
        assert out.startswith("ANTES DE DAR CIFRAS"), out
        subprocess.run(SPIDER + ["ajustes", str(d), "--moneda", "EUR"], check=True, capture_output=True)
        out = subprocess.run(SPIDER + ["informe-ventas", str(d)], capture_output=True, text=True).stdout
        assert "VENTAS TOTALES: 100 €" in out, out


def test_carpeta_personal_bloqueada():
    r = subprocess.run(SPIDER + ["preparar", str(Path.home())], capture_output=True, text=True)
    assert r.returncode != 0 and "seguridad" in (r.stderr + r.stdout).lower()


if __name__ == "__main__":
    fallos = 0
    for nombre, f in list(globals().items()):
        if nombre.startswith("test_"):
            try:
                f(); print("✔", nombre)
            except Exception as e:
                fallos += 1; print("✘", nombre, "→", repr(e))
    sys.exit(1 if fallos else 0)
