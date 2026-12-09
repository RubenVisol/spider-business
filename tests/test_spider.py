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
    r = subprocess.run(SPIDER + ["informe-ventas", str(carpeta), "--json"], capture_output=True, text=True)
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
        escribir_csv(d / "resumen-ventas-2026.csv", [["fecha", "cliente", "total"], ["01/11/2026", "Ana", "2.100"]])
        r = informe(d)
        assert r["total"] == {"EUR": 1490 + 350 + 18.5 + 2100}, r["total"]
        assert r["pendiente"]["EUR"] == 350
        assert r["sin_dato_de_cobro"]["EUR"] == 18.5
        assert r["devoluciones"]["EUR"] == -60
        assert r["por_mes"]["EUR"]["2026-09"] == 1490
        descartadas = {x["tabla"] for x in r["tablas_descartadas"]}
        assert "ofertas/tarifas.csv" in descartadas and "contactos.csv" in descartadas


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
        r = informe(d)
        assert r["total"]["USD"] == 890 and r["excluidas_fallidas_o_reembolsadas"]["USD"] == 165.5
        assert r["total"]["EUR"] == 363 and r["pendiente"]["EUR"] == 242
        assert "Ana" in r["por_cliente"]["USD"]
        assert any(x["mes"] == "2026-09" and x["resumen"] == 500 for x in r["descuadres"])


def test_ejemplo():
    r = informe(AQUI.parent / "ejemplo-negocio")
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
