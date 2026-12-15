#!/usr/bin/env python3
"""PDF con una ficha por propiedad candidata a oferta (las aprobadas: CONDICIONAL, sin homestead).

Usage: python3 scripts/pdf_resumen.py runs/<sale_id> [--sale-date 2027-01-05]

Lee demandados_bancarrota.csv (python3 scripts/lookup_export.py primero), candidatos.csv, los registros y,
si existe, estado_en_sala.csv (estado segun las listas pegadas en la sala: VIGENTE / CANCELADA / VENDIDA ...).
Escribe runs/<sale_id>/resumen_propiedades_subasta_<fecha>.pdf.
Orden = orden de las listas de la sala: precinto, luego Sales antes que Resales, luego numero de venta.
Las CANCELADAS/VENDIDAS salen en la tabla general (en color) pero sin ficha propia.
Requiere reportlab.
"""
import csv
import json
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def rd(p):
    p = Path(p)
    return list(csv.DictReader(p.open(encoding="utf-8-sig"))) if p.exists() else []


def val(r, sec, k):
    v = (r.get(sec) or {}).get(k)
    return v.get("value") if isinstance(v, dict) else v


def money(v, dec=0):
    try:
        return f"${float(v):,.{dec}f}"
    except (TypeError, ValueError):
        return "—"


def num(v):
    try:
        return f"{float(v):,.0f}"
    except (TypeError, ValueError):
        return "—"


def short(t, n):
    t = re.sub(r"\s+", " ", t or "").strip()
    return escape(t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…")


def main(argv):
    run = Path(argv[1])
    sale_date = argv[argv.index("--sale-date") + 1] if "--sale-date" in argv else re.search(r"(\d{4}-\d{2}-\d{2})", run.name).group(1)
    cand = {x["account_no"]: x for x in rd(run / "candidatos.csv")}
    est = {x["account_no"]: x for x in rd(run / "estado_en_sala.csv")}
    dem = [x for x in rd(run / "demandados_bancarrota.csv") if x["aprobada"] == "SI"]
    rows = []
    for x in dem:
        a = x["cuenta"]
        r = json.loads((run / "records" / f"{x['property_id']}.json").read_text())
        n = cand[a]["notes"]
        prec = re.search(r"Precinct\s*(\d+)", n)
        sale = re.search(r"sale#\s*(\d+)", n)
        tipo = re.search(r"tipo\s+(\w+)", n)
        c = val(r, "physical", "parcel_centroid") or {}
        rv = r.get("review") or {}
        e = est.get(a, {})
        rows.append(dict(
            a=a, addr=x["direccion"], prec=prec.group(1) if prec else "?", sale=sale.group(1) if sale else "?",
            stype=tipo.group(1) if tipo else "?", kind="Terreno" if x["tipo"] == "LOTE" else "Casa", sf=x["tamano_sqft"], ac=x["acres"],
            dim=x["dimensiones_est"], ap=x["apertura"], hv=x["valor_hcad"], ceil=x["techo_teorico"], owner=x["dueno_HCAD"],
            since=x["dueno_desde"], sent=x["fecha_sentencia"], cause=x["causa_condado"], fema=val(r, "physical", "fema_effective_zone") or "",
            city=val(r, "physical", "parcel_city") or "", hereda=val(r, "tax", "buyer_tax_tail_estimate"), due=val(r, "tax", "total_due_all_years"),
            cierre=max([v for v in (val(r, "valuation", "expected_close_from_ratio"), val(r, "valuation", "expected_close_from_premium")) if v] or [""]),
            lat=c.get("lat"), lon=c.get("lon"), why=re.split(r"\s*REFRESH", rv.get("rationale", ""))[0], conds=rv.get("conditions_to_buy") or [],
            ncon=len(rv.get("contradictions") or []), blk=len(r.get("human_blockers") or []), legal=val(r, "intake", "hcad_legal") or "",
            bsf=val(r, "intake", "hcad_building_sqft") or "", est=e.get("estado_en_sala", ""), estd=e.get("detalle", "")))

    def okey(r):
        resale = 1 if "resale" in r["stype"].lower() else 0
        sale = int(r["sale"]) if r["sale"].isdigit() else 999
        return (int(r["prec"]) if r["prec"].isdigit() else 99, resale, sale)

    rows.sort(key=okey)
    live = [r for r in rows if not r["est"].startswith(("CANCELADA", "VENDIDA"))]
    dead = [r for r in rows if r["est"].startswith(("CANCELADA", "VENDIDA"))]
    for i, r in enumerate(live + dead, 1):
        r["n"] = i

    NAVY = colors.HexColor("#1F3864")
    GREY = colors.HexColor("#F2F2F2")

    def st(name, **k):
        return ParagraphStyle(name, fontName=k.pop("fontName", "Helvetica"), **k)

    H1 = st("h1", fontSize=20, leading=24, textColor=NAVY, fontName="Helvetica-Bold", spaceAfter=6)
    H2 = st("h2", fontSize=13, leading=16, textColor=NAVY, fontName="Helvetica-Bold", spaceBefore=8, spaceAfter=4)
    B = st("b", fontSize=9.5, leading=12.5)
    SM = st("sm", fontSize=8.5, leading=11)
    TC = st("tc", fontSize=8, leading=10)
    TO = st("to", fontSize=7.5, leading=9.5)
    TOC = st("toc", fontSize=10, leading=12, fontName="Helvetica-Bold")
    TH = st("th", fontSize=7.5, leading=9.5, fontName="Helvetica-Bold", textColor=colors.white)
    CZ = st("cz", fontSize=16, leading=20, textColor=NAVY, fontName="Helvetica-Bold")

    def P(t, s=B):
        return Paragraph(t, s)

    def footer(c, doc):
        c.saveState()
        c.setFont("Helvetica", 7.5)
        c.setFillColor(colors.grey)
        c.drawString(0.6 * inch, 0.4 * inch, f"Subasta Harris County {sale_date} - Solo informativo, no es asesoría legal. Verificar con el condado y un abogado antes de pujar.")
        c.drawRightString(letter[0] - 0.6 * inch, 0.4 * inch, f"Pág. {doc.page}")
        c.restoreState()

    out = run / f"resumen_propiedades_subasta_{sale_date}.pdf"
    doc = SimpleDocTemplate(str(out), pagesize=letter, leftMargin=0.6 * inch, rightMargin=0.6 * inch, topMargin=0.6 * inch,
                            bottomMargin=0.7 * inch, title=f"Resumen de propiedades - Subasta Harris {sale_date}")
    nl = sum(1 for r in rows if r["kind"] == "Terreno")
    s = [P("Subasta de impuestos de Harris County", H1),
         P(f"Fecha de la subasta: {sale_date}. Resumen de las {len(rows)} propiedades candidatas a oferta ({nl} terrenos y {len(rows) - nl} casas).", B),
         Spacer(1, 6), P("Dónde y cuándo", H2),
         P('<b>Lugar:</b> Bayou City Event Center, 9401 Knight Road, Houston, TX 77045. <b>Registro de postores:</b> desde las 8:30 a.m. <b>Ventas:</b> entre 10:00 a.m. y 4:00 p.m. (el condado no publica la hora exacta de cada propiedad). Puja en persona, levantando la tarjeta de postor. Pago en efectivo o fondos certificados. Estacionamiento $5 en efectivo; suele llenarse hacia las 9:30 a.m. Fuente: <link href="https://www.hctax.net/Property/TaxSales" color="blue">hctax.net/Property/TaxSales</link>. Verifica estos datos para tu fecha.', B),
         P("<b>Orden:</b> las propiedades van en el orden en que aparecen en las listas de la sala (por precinto; dentro de cada uno, primero las Sales y luego las Resales). El condado no publica la hora de cada venta: confirma con el Constable el orden real. El precinto y el \"Venta #\" vienen de la lista oficial del condado. El condado puede retirar propiedades en cualquier momento antes de la venta.", B)]
    if est:
        s += [P("Estado en la sala", H2), P("<b>VIGENTE</b> = sin sello de cancelada en las listas pegadas en la sala. <b>CANCELADA</b> = lleva el sello. <b>VENDIDA</b> = ya se vendió. La web del condado no muestra el estado de cancelación; solo las listas de la sala. Confirma cada cuenta con el Constable antes de pujar.", B)]
    else:
        s += [P("Estado en la sala", H2), P("<b>Sin confirmar.</b> La web del condado NO muestra si una venta fue cancelada; eso solo aparece en las listas que el Constable pega en la sala (sello \"SALE CANCELLED\"). El día de la subasta revisa cada cuenta de este resumen en esas listas antes de pujar. En la venta de diciembre, 16 de las 25 candidatas aparecieron canceladas.", B)]
    s += [P("Cómo leer este resumen", H2),
          P("<b>Apertura</b> = precio de salida que publica el condado; puede cambiar. <b>Valor HCAD</b> = estimado de mercado del condado, no un avalúo (en la venta de diciembre un terreno se vendió al 58% del valor HCAD, y HCAD infla algunos terrenos). <b>Techo teórico</b> = puja máxima de un modelo con supuestos propios; en casas es optimista. <b>Impuestos que hereda</b> = estimado de lo que queda a cargo del comprador. Los terrenos son tu estrategia (dúplex); las casas están fuera de ella.", B),
          P("<b>Sin verificar en ninguna:</b> demandados, tipo de citación y bancarrota (District Clerk con login y captcha; PACER de pago). Todas están CONDICIONAL, ninguna COMPRA FUERTE. Se recomienda revisión de un abogado y un informe de título antes de pujar.", B), PageBreak()]
    s.append(P("Resumen general, en orden de venta", H2))
    hd = ["N.º", "Estado", "Prec. / Venta #", "Cuenta HCAD", "Causa", "Dirección", "Tipo", "Tamaño (sf)", "Apertura", "Valor HCAD"]
    data = [[P(h, TH) for h in hd]]
    for r in live + dead:
        addr = "S/N " + r["addr"][2:] if r["addr"].startswith("0 ") else r["addr"]
        label = "SIN CONFIRMAR" if not r["est"] else r["est"].split(" (")[0] + (f"<br/>{r['est'].split('(', 1)[1].strip(')')}" if "(" in r["est"] and r["est"].startswith("VENDIDA") else "")
        data.append([P(str(r["n"]), TO), P(f"<b>{label}</b>", TO), P(f"P{r['prec']} / #{r['sale']}", TO), P(r["a"], TO), P(r["cause"], TOC),
                     P(escape(addr), TO), P(r["kind"], TO), P(num(r["sf"]), TO), P(money(r["ap"]), TO), P(money(r["hv"]), TO)])
    t = Table(data, colWidths=[0.3 * inch, 0.85 * inch, 0.6 * inch, 0.92 * inch, 0.85 * inch, 1.4 * inch, 0.52 * inch, 0.5 * inch, 0.6 * inch, 0.66 * inch], repeatRows=1)
    sty = [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, GREY]), ("VALIGN", (0, 0), (-1, -1), "TOP"),
           ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#BBBBBB"))]
    for i, r in enumerate(live + dead, 1):
        if r["est"].startswith("CANCELADA"):
            sty.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#FBE5E1")))
        elif r["est"].startswith("VENDIDA"):
            sty.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#DDEBF7")))
        elif r["est"].startswith("VIGENTE"):
            sty.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#E2EFDA")))
    t.setStyle(TableStyle(sty))
    s += [t, Spacer(1, 8), P("<i>S/N = sin número de calle en la lista del condado.</i>", SM), PageBreak()]
    for r in live:
        maps = f"https://www.google.com/maps?q={r['lat']},{r['lon']}" if r["lat"] else ""
        sv = f"https://www.google.com/maps/@?api=1&map_action=pano&viewpoint={r['lat']},{r['lon']}" if r["lat"] else ""
        addr = "S/N " + r["addr"][2:] if r["addr"].startswith("0 ") else r["addr"]
        s.append(P(f"{r['n']}. {escape(addr)}", H1))
        s.append(P(f"CAUSA (cause no.): {r['cause']}", CZ))
        s.append(P(f"Orden {r['n']} - {r['kind']} - Cuenta HCAD {r['a']} - <b>Precinto {r['prec']} - Venta # {r['sale']}</b> (tipo de venta: {r['stype']})", B))
        if r["est"]:
            s.append(P(f"<b>Estado en la sala: {escape(r['est'])}</b> - {escape(r['estd'])}", B))
        s.append(Spacer(1, 4))
        facts = [["Apertura (precio de salida)", money(r["ap"], 2), "Valor HCAD (estimado)", money(r["hv"])],
                 ["Tamaño del lote", f"{num(r['sf'])} sf ({r['ac']} acres)", "Dimensiones aprox.", r["dim"] or "—"],
                 ["Techo teórico (modelo)", money(r["ceil"]), "Cierre esperado (modelo)", money(r["cierre"])],
                 ["Impuestos que hereda (est.)", money(r["hereda"]), "Total adeudado hoy", money(r["due"], 2)],
                 ["Jurisdicción", (r["city"] or "—")[:60], "Zona de inundación FEMA", (r["fema"] or "—")[:34]],
                 ["Dueño en HCAD", r["owner"][:46], "Dueño desde", r["since"] or "—"],
                 ["Causa del condado", r["cause"], "Fecha de sentencia", r["sent"] or "—"]]
        facts.append(["Construcción (HCAD)", f"{num(r['bsf'])} sf", "Descripción legal", (r["legal"] or "—")[:44]] if r["kind"] == "Casa" else ["Descripción legal", (r["legal"] or "—")[:60], "", ""])
        tb = Table([[P(f"<b>{escape(a)}</b>", TC), P(escape(str(b)), TC), P(f"<b>{escape(c)}</b>", TC), P(escape(str(d)), TC)] for a, b, c, d in facts],
                   colWidths=[1.55 * inch, 2.15 * inch, 1.55 * inch, 2.15 * inch])
        tb.setStyle(TableStyle([("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, GREY]), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#BBBBBB"))]))
        s.append(tb)
        if maps:
            s += [Spacer(1, 5), P(f'<b>Para verla:</b> <link href="{maps}" color="blue">Abrir en Google Maps</link> - <link href="{sv}" color="blue">Street View</link> (ubicación aproximada del centro del predio, del GIS del condado). Ir a verla desde la calle; no entrar a propiedad privada.', B)]
        s += [P("Qué dice la revisión", H2), P(short(r["why"], 900), B)]
        if r["conds"]:
            s.append(P("Condiciones antes de pujar", H2))
            for c in r["conds"][:4]:
                s.append(P("• " + short(c, 260), B))
        s += [Spacer(1, 4), P(f"Revisión: CONDICIONAL - {r['ncon']} contradicciones señaladas - {r['blk']} pendientes para ti o un abogado. Demandados, citación y bancarrota: sin verificar.", SM), PageBreak()]
    if s and isinstance(s[-1], PageBreak):
        s.pop()
    doc.build(s, onFirstPage=footer, onLaterPages=footer)
    print(f"{len(rows)} propiedades -> {out}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv)
