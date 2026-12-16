#!/usr/bin/env python3
"""Excel con TODOS los terrenos sin homestead de una o varias ventas, con toda la informacion y notas de los registros.

Usage: python3 scripts/excel_todos_terrenos.py salida.xlsx runs/<sale_id> [runs/<sale_id> ...]

Una hoja por venta (en el orden dado) con una fila por terreno (tipo LOTE segun funnel_export, sin homestead en el roll),
incluidos los descartados por el filtro automatico y los EN ESPERA. Columnas: lista oficial, HCAD, impuestos, fisico (FEMA),
valuacion, titulo (resumen de la busqueda en el Clerk), legal, revision del agente (decision, razon, contradicciones,
condiciones, pendientes) y, si existen, estado_en_sala.csv / resultados_subasta.csv. Requiere funnel_export.py corrido.
Despues recalcular con el recalc.py de la skill xlsx.
"""
import csv
import json
import re
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

F = "Arial"
TXT = {"Razón de la revisión", "Contradicciones señaladas", "Condiciones para comprar", "Pendientes para ti o un abogado", "Resumen del título",
       "Nota de redención (legal)", "Notas del condado / scout", "Motivo del filtro / espera", "Dueño HCAD", "Dirección"}


def rd(p):
    p = Path(p)
    return list(csv.DictReader(p.open(encoding="utf-8-sig"))) if p.exists() else []


def val(r, sec, k):
    v = (r.get(sec) or {}).get(k)
    return v.get("value") if isinstance(v, dict) else v


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def yrs(rows):
    if not isinstance(rows, list):
        return ""
    return "; ".join(f"{x.get('year')}: ${float(x.get('total') or 0):,.0f}" for x in rows if isinstance(x, dict))


def sheet_for(wb, run, first):
    emb = {x["account_no"]: x for x in rd(run / "embudo_sheet.csv")}
    cand = {x["account_no"]: x for x in rd(run / "candidatos.csv")}
    est = {x["account_no"]: x for x in rd(run / "estado_en_sala.csv")}
    res = {x["account_no"]: x for x in rd(run / "resultados_subasta.csv")}
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", run.name)
    ws = wb.active if first else wb.create_sheet()
    ws.title = f"Terrenos {m.group(1)}-{m.group(2)}-{m.group(3)}"
    hdr = ["Etapa del embudo", "Decisión", "Cuenta HCAD", "Dirección", "Precinto", "Venta #", "Tipo de venta", "Causa (cause no.)", "Fecha de sentencia", "Años en sentencia",
           "Apertura ($)", "Valor HCAD ($)", "Apertura / valor", "Tamaño HCAD (sf)", "Tamaño GIS (sf)", "Acres", "Dimensiones aprox.", "Apertura $/sf", "Valor HCAD $/sf",
           "Clase HCAD", "Dueño HCAD", "Dueño desde", "Dirección postal del dueño", "Exenciones HCAD", "Descripción legal", "Valor terreno HCAD ($)", "Valor previo HCAD ($)",
           "Total adeudado ($)", "Impuestos que hereda el comprador (est., $)", "Impuestos post-sentencia ($)", "Adeudado por año",
           "Jurisdicción", "Zona FEMA", "% en zona de alto riesgo (SFHA)", "Floodway",
           "Techo teórico de puja ($)", "Costo total estimado ($)", "Cierre esperado por razón ($)", "Cierre esperado por prima ($)", "Margen esperado",
           "Resumen del título", "Nota de redención (legal)", "Razón de la revisión", "Contradicciones señaladas", "Condiciones para comprar", "Pendientes para ti o un abogado",
           "Notas del condado / scout", "Motivo del filtro / espera", "Estado en sala", "Resultado de la subasta"]
    ws.append(hdr)
    rows = [x for x in emb.values() if x["tipo"] == "LOTE" and x["homestead"] != "yes"]

    def key(x):
        order = {"CONDICIONAL": 0, "VIGILAR": 1, "SOLO CERCA DE LA APERTURA": 2, "NO PARA DUPLEX": 3, "BAJA": 4, "DESCARTADA": 5}
        return (x["etapa_final"][:1] != "5", order.get(x["decision"], 9), x["etapa_final"], num(x["apertura"]) or 1e12)

    rows.sort(key=key)
    for i, e in enumerate(rows):
        a = e["account_no"]
        r = json.loads((run / "records" / f"{e['property_id']}.json").read_text())
        n = cand.get(a, {}).get("notes", "")
        rv = r.get("review") or {}
        rr = i + 2
        prec = re.search(r"Precinct\s*(\d+)", n)
        sale = re.search(r"sale#\s*(\d+)", n)
        tipo = re.search(r"tipo\s+(\w+)", n)
        yj = re.search(r"anios_en_sentencia\s+([^;]+)", n)
        blk = "; ".join(f"[{b.get('agent')}] {b.get('item')}" for b in (r.get("human_blockers") or []) if isinstance(b, dict))
        ws.append([
            e["etapa_final"], e["decision"] or "", a, e["direccion"], int(prec.group(1)) if prec else None, int(sale.group(1)) if sale else None,
            tipo.group(1) if tipo else "", cand.get(a, {}).get("cause_no", ""), val(r, "legal", "judgment_date") or "", yj.group(1).strip() if yj else "",
            num(e["apertura"]), num(e["valor_hcad"]), f'=IFERROR(K{rr}/L{rr},"")', num(val(r, "intake", "hcad_land_sqft")), num(val(r, "physical", "lot_sqft_gis")),
            num(val(r, "intake", "hcad_acres")), (val(r, "physical", "lot_dimensions_est") or "").replace(" (rectangulo minimo rotado)", ""),
            f'=IFERROR(K{rr}/IF(O{rr}>0,O{rr},N{rr}),"")', f'=IFERROR(L{rr}/IF(O{rr}>0,O{rr},N{rr}),"")',
            val(r, "intake", "hcad_state_class") or "", (val(r, "intake", "hcad_owner") or "").replace(" (1.0000%)", ""), val(r, "intake", "hcad_owner_since") or "",
            val(r, "intake", "hcad_mailing_address") or "", val(r, "intake", "hcad_exemptions") or "", val(r, "intake", "hcad_legal") or "",
            num(val(r, "intake", "hcad_land_value")), num(val(r, "intake", "hcad_prior_market_value")),
            num(val(r, "tax", "total_due_all_years")), num(val(r, "tax", "buyer_tax_tail_estimate")), num(val(r, "tax", "post_judgment_taxes")), yrs(val(r, "tax", "delinquent_by_year")),
            val(r, "physical", "parcel_city") or "", val(r, "physical", "fema_effective_zone") or "", num(val(r, "physical", "fema_sfha_pct")), val(r, "physical", "floodway") if val(r, "physical", "floodway") is not None else "",
            num(rv.get("bid_ceiling")) if rv else num(val(r, "valuation", "bid_ceiling")), num(rv.get("all_in_cost_estimate")) if rv else num(val(r, "valuation", "all_in_cost_at_expected_close")),
            num(val(r, "valuation", "expected_close_from_ratio")), num(val(r, "valuation", "expected_close_from_premium")), num(val(r, "valuation", "margin_at_expected_close")),
            val(r, "title", "title_summary") or "", val(r, "legal", "redemption_note") or "", rv.get("rationale", ""),
            " | ".join(f"{j + 1}) {c}" for j, c in enumerate(rv.get("contradictions") or [])), " | ".join(f"{j + 1}) {c}" for j, c in enumerate(rv.get("conditions_to_buy") or [])),
            blk, re.sub(r"; fuente https?://\S+", "", n), e.get("motivo", "") or e.get("detalle", ""), est.get(a, {}).get("estado_en_sala", ""),
            (f"VENDIDA ${float(res[a]['precio_venta']):,.0f}" if a in res else "")])
    hf = PatternFill("solid", fgColor="1F3864")
    thin = Side(style="thin", color="BBBBBB")
    for c in ws[1]:
        c.font = Font(name=F, bold=True, color="FFFFFF")
        c.fill = hf
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
    fills = {"CONDICIONAL": "E2EFDA", "VIGILAR": "FCE4D6", "SOLO CERCA DE LA APERTURA": "FFF2CC", "BAJA": "F8CBAD", "NO PARA DUPLEX": "F8CBAD"}
    money = {"Apertura ($)", "Valor HCAD ($)", "Valor terreno HCAD ($)", "Valor previo HCAD ($)", "Total adeudado ($)", "Impuestos que hereda el comprador (est., $)",
             "Impuestos post-sentencia ($)", "Techo teórico de puja ($)", "Costo total estimado ($)", "Cierre esperado por razón ($)", "Cierre esperado por prima ($)"}
    for row in ws.iter_rows(min_row=2, max_row=len(rows) + 1):
        for c in row:
            h = hdr[c.column - 1]
            c.font = Font(name=F, size=10)
            c.border = Border(top=thin, bottom=thin, left=thin, right=thin)
            c.alignment = Alignment(vertical="top", wrap_text=h in TXT)
            if h in money:
                c.number_format = "$#,##0"
            elif h in ("Tamaño HCAD (sf)", "Tamaño GIS (sf)"):
                c.number_format = "#,##0"
            elif h in ("Apertura $/sf", "Valor HCAD $/sf"):
                c.number_format = "$#,##0.00"
            elif h in ("Apertura / valor", "Margen esperado"):
                c.number_format = "0.0%"
            elif h == "Acres":
                c.number_format = "0.00"
        d = row[1].value
        if d in fills:
            row[1].fill = PatternFill("solid", fgColor=fills[d])
        row[7].font = Font(name=F, size=10, bold=True)
    widths = {"Dirección": 30, "Dueño HCAD": 28, "Resumen del título": 60, "Razón de la revisión": 70, "Contradicciones señaladas": 70, "Condiciones para comprar": 70,
              "Pendientes para ti o un abogado": 50, "Nota de redención (legal)": 40, "Notas del condado / scout": 40, "Motivo del filtro / espera": 40, "Etapa del embudo": 22,
              "Decisión": 16, "Descripción legal": 28, "Dirección postal del dueño": 28, "Adeudado por año": 34, "Zona FEMA": 18, "Estado en sala": 20}
    for j, h in enumerate(hdr, 1):
        ws.column_dimensions[get_column_letter(j)].width = widths.get(h, 13)
    ws.row_dimensions[1].height = 45
    ws.freeze_panes = "E2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(hdr))}{len(rows) + 1}"
    return len(rows)


def main(argv):
    out, runs = Path(argv[1]), [Path(a) for a in argv[2:]]
    wb = Workbook()
    counts = [sheet_for(wb, r, i == 0) for i, r in enumerate(runs)]
    ws = wb.create_sheet("Notas")
    notes = ["Terrenos sin homestead de las ventas incluidas, con todo lo que tenemos en los registros (runs/<venta>/records).",
             "- Orden: revisados por agente primero (CONDICIONAL, VIGILAR, SOLO CERCA DE LA APERTURA, NO PARA DUPLEX, BAJA), luego los descartados por el filtro automático o EN ESPERA de datos del condado.",
             "- Valor HCAD es el estimado del condado, no un avalúo. En la venta del 1-dic-2026 un terreno se vendió al 58% de su valor HCAD (~$3.5/sf); varios valores HCAD son poco confiables.",
             "- Techo teórico = puja máxima de un modelo con supuestos propios (reventa al valor HCAD, 25% de retorno, quiet title $4,000, cierre 3%); no incluye liens que sobreviven que el modelo no cuantifica.",
             "- Título = lectura del índice del County Clerk (sin imágenes). 'Sin gravámenes visibles' no es título limpio; falta leer imágenes y pedir informe de título.",
             "- Demandados, tipo de citación y bancarrota: sin verificar en todos (District Clerk con login y captcha; PACER de pago).",
             "- Estado en sala: la web del condado no muestra cancelaciones; solo las listas que el Constable pega en la sala (disponible solo para la venta de diciembre).",
             "- Las filas sin revisión de agente traen solo lo mecánico (HCAD, impuestos, FEMA, modelo); su 'Motivo del filtro / espera' dice por qué quedaron fuera.",
             "- Recomendado: revisión de un abogado antes de pujar. Este documento es informativo."]
    for t in notes:
        ws.append([t])
    ws.column_dimensions["A"].width = 150
    for row in ws.iter_rows():
        for c in row:
            c.font = Font(name=F, size=10)
            c.alignment = Alignment(wrap_text=True, vertical="top")
    wb.save(out)
    print(f"{out}: " + ", ".join(f"{r.name}={n}" for r, n in zip(runs, counts)))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv)
