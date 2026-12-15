#!/usr/bin/env python3
"""Excel de terrenos revisados por agente (CONDICIONAL primero, luego VIGILAR) con $/sf y comparables de duplex.

Usage: python3 scripts/excel_terrenos.py runs/<sale_id>

Lee demandados_bancarrota.csv (python3 scripts/lookup_export.py primero) y los registros. Escribe
runs/<sale_id>/terrenos_ordenados.xlsx con formulas para apertura/valor y $/sf. Orden: decision
(CONDICIONAL antes que VIGILAR) y tamano de mayor a menor. Requiere openpyxl; recalcular despues con el
recalc.py de la skill xlsx para que las formulas tengan valor en cache.
"""
import csv
import json
import re
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

F = "Arial"
COMPS = [("5915 Doolittle Blvd", "77033", 499999, 2805, "https://www.zillow.com/homedetails/5915-Doolittle-Blvd-Houston-TX-77033/97659961_zpid"),
         ("5941 Southlea St", "77033", 529900, 2980, "https://www.zillow.com/homedetails/5941-Southlea-St-Houston-TX-77033/27942548_zpid"),
         ("7809 Queen St", "77028", 417500, 1953, "https://www.zillow.com/homedetails/7809-Queen-St-A-B-Houston-TX-77028/457295989_zpid")]


def main(argv):
    run = Path(argv[1])
    cand = {x["account_no"]: x for x in csv.DictReader((run / "candidatos.csv").open(encoding="utf-8-sig"))}
    dem = [x for x in csv.DictReader((run / "demandados_bancarrota.csv").open(encoding="utf-8-sig"))
           if x["tipo"] == "LOTE" and x["etapa"].startswith("5") and x["decision"] in ("CONDICIONAL", "VIGILAR")]

    def fsf(x):
        try:
            return float(x["tamano_sqft"])
        except ValueError:
            return 0.0

    dem.sort(key=lambda x: (x["decision"] != "CONDICIONAL", -fsf(x)))
    wb = Workbook()
    ws = wb.active
    ws.title = "Terrenos"
    hdr = ["#", "Decisión", "Cuenta HCAD", "Dirección", "Precinto / Venta #", "Causa (cause no.)", "Tamaño (sf)", "Acres", "Dimensiones aprox.", "Apertura ($)",
           "Valor HCAD ($)", "Apertura / valor", "Apertura $/sf", "Valor HCAD $/sf", "Dueño HCAD", "Qué dice la revisión", "Sentencia", "Estado en sala"]
    ws.append(hdr)
    for i, x in enumerate(dem, 1):
        a = x["cuenta"]
        n = cand[a]["notes"]
        p = re.search(r"Precinct\s*(\d+)", n)
        s_ = re.search(r"sale#\s*(\d+)", n)
        r = i + 1
        why = re.sub(r"\s+", " ", re.split(r"\s*REFRESH", x["motivo_revisor"])[0])[:500]
        ws.append([i, x["decision"], a, x["direccion"], f"P{p.group(1) if p else '?'} / #{s_.group(1) if s_ else '?'}", x["causa_condado"], float(x["tamano_sqft"] or 0),
                   float(x["acres"] or 0), x["dimensiones_est"], float(x["apertura"] or 0), float(x["valor_hcad"] or 0), f'=IFERROR(J{r}/K{r},"")',
                   f'=IFERROR(J{r}/G{r},"")', f'=IFERROR(K{r}/G{r},"")', x["dueno_HCAD"], why, x["fecha_sentencia"], x.get("estado_en_sala") or "SIN CONFIRMAR"])
    n = len(dem) + 1
    hf = PatternFill("solid", fgColor="1F3864")
    thin = Side(style="thin", color="BBBBBB")
    for c in ws[1]:
        c.font = Font(name=F, bold=True, color="FFFFFF")
        c.fill = hf
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
    fills = {"CONDICIONAL": "E2EFDA", "VIGILAR": "F8CBAD"}
    for row in ws.iter_rows(min_row=2, max_row=n):
        for c in row:
            c.font = Font(name=F, size=10)
            c.border = Border(top=thin, bottom=thin, left=thin, right=thin)
            c.alignment = Alignment(vertical="top", wrap_text=c.column in (4, 9, 15, 16))
        row[1].fill = PatternFill("solid", fgColor=fills[row[1].value])
        row[5].font = Font(name=F, size=11, bold=True)
        row[6].number_format = "#,##0"
        row[7].number_format = "0.00"
        row[9].number_format = "$#,##0"
        row[10].number_format = "$#,##0"
        row[11].number_format = "0.0%"
        row[12].number_format = "$#,##0.00"
        row[13].number_format = "$#,##0.00"
    for col, w in zip("ABCDEFGHIJKLMNOPQR", [5, 14, 16, 30, 13, 17, 11, 8, 16, 13, 14, 11, 13, 13, 28, 70, 12, 22]):
        ws.column_dimensions[col].width = w
    ws.row_dimensions[1].height = 32
    ws.freeze_panes = "E2"
    ws.auto_filter.ref = f"A1:R{n}"
    r = n + 2
    for t in ["Notas:", "- Orden: decisión (CONDICIONAL antes que VIGILAR) y tamaño de mayor a menor. 'Valor HCAD' es el estimado del condado, no un avalúo; en la venta de diciembre un terreno se vendió al 58% del valor HCAD y a ~$3.5/sf mientras HCAD lo valoraba mucho más alto en otros.",
              "- Demandados, tipo de citación y bancarrota siguen sin verificar en todos (District Clerk con login y captcha; PACER de pago). Recomendado: revisión de abogado antes de pujar.",
              "- Estado en sala: la web del condado no muestra cancelaciones; solo las listas que el Constable pega en la sala. Confirmar el día de la venta.",
              f"- Fuente: {run} (registros por propiedad, revisión profunda de los terrenos CONDICIONAL)."]:
        ws.cell(r, 1, t).font = Font(name=F, size=10, bold=(t == "Notas:"))
        r += 1
    r += 1
    ws.cell(r, 1, "Duplex nuevos: comparables de lista (construcción, precio por pie cuadrado)").font = Font(name=F, size=11, bold=True)
    for j, t in enumerate(["#", "Dirección", "Zip", "Precio de lista ($)", "Pies cuadrados", "$ por sf (lista)", "Fuente"], 1):
        c = ws.cell(r + 1, j, t)
        c.font = Font(name=F, bold=True, color="FFFFFF")
        c.fill = hf
    for i, (a_, z, pr, sf, u) in enumerate(COMPS, 1):
        rr = r + 1 + i
        for j, v in enumerate([i, a_, z, pr, sf, f'=IFERROR(D{rr}/E{rr},"")', u], 1):
            c = ws.cell(rr, j, v)
            c.font = Font(name=F, size=10)
        ws.cell(rr, 4).number_format = "$#,##0"
        ws.cell(rr, 5).number_format = "#,##0"
        ws.cell(rr, 6).number_format = "$#,##0"
    ra = r + 2 + len(COMPS)
    ws.cell(ra, 2, "Promedio simple").font = Font(name=F, size=10, bold=True)
    for col, fmt in ((4, "$#,##0"), (5, "#,##0"), (6, "$#,##0")):
        L = "DEF"[col - 4]
        c = ws.cell(ra, col, f"=AVERAGE({L}{r + 2}:{L}{r + 1 + len(COMPS)})")
        c.font = Font(name=F, size=10, bold=True)
        c.number_format = fmt
    ws.cell(ra + 1, 1, "Precios de LISTA (lo que piden), no de venta; búsqueda web de nov-2026, solo 3 listas con pies cuadrados: no es un promedio de mercado. Costos de construcción: no buscados.").font = Font(name=F, size=10)
    out = run / "terrenos_ordenados.xlsx"
    wb.save(out)
    print(f"{len(dem)} terrenos -> {out}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv)
