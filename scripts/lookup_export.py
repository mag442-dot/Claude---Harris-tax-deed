#!/usr/bin/env python3
"""Hoja de consulta por propiedad (todas las de la lista) -> demandados_bancarrota.csv.

Usage: python3 scripts/lookup_export.py runs/<sale_id>

Una fila por propiedad de la lista oficial: aprobada (CONDICIONAL tras revision de agente, sin homestead),
tipo, cuenta, direccion, tamano, causa, dueno, apertura, valor HCAD, decision, motivo y condiciones del
revisor, y columnas vacias para lo que solo puede hacer Miguel (demandados, citacion, bancarrota).
Si existe runs/<sale_id>/estado_en_sala.csv (cuenta, estado_en_sala) lo agrega como columna.
Requiere haber corrido funnel_export.py y summary_export.py antes.
"""
import csv
import json
import sys
from pathlib import Path


def rd(p):
    p = Path(p)
    return list(csv.DictReader(p.open(encoding="utf-8-sig"))) if p.exists() else []


def g(rec, sec, key):
    v = (rec.get(sec) or {}).get(key)
    return v.get("value") if isinstance(v, dict) else v


def main(argv):
    run = Path(argv[1])
    emb = {x["account_no"]: x for x in rd(run / "embudo_sheet.csv")}
    res = {x["account_no"]: x for x in rd(run / "resumen_sheet.csv")}
    cand = {x["account_no"]: x for x in rd(run / "candidatos.csv")}
    est = {x["account_no"]: x.get("estado_en_sala", "") for x in rd(run / "estado_en_sala.csv")}
    rows = []
    for f in sorted((run / "records").glob("*.json")):
        r = json.loads(f.read_text())
        a = (r.get("account_no") or "").strip()
        e, rs = emb.get(a, {}), res.get(a, {})
        appr = e.get("etapa_final", "").startswith("5") and e.get("decision") == "CONDICIONAL"
        rows.append({
            "aprobada": "SI" if appr else "NO", "estado_en_sala": est.get(a, ""), "tipo": e.get("tipo", ""), "cuenta": a,
            "direccion": e.get("direccion") or cand.get(a, {}).get("address", ""),
            "tamano_sqft": g(r, "physical", "lot_sqft_gis") or g(r, "intake", "hcad_land_sqft") or "",
            "acres": g(r, "intake", "hcad_acres") or "",
            "dimensiones_est": (g(r, "physical", "lot_dimensions_est") or "").replace(" (rectangulo minimo rotado)", ""),
            "causa_condado": cand.get(a, {}).get("cause_no", ""),
            "dueno_HCAD": (g(r, "intake", "hcad_owner") or "").replace(" (1.0000%)", ""),
            "dueno_desde": g(r, "intake", "hcad_owner_since") or "",
            "fecha_sentencia": g(r, "legal", "judgment_date") or "", "apertura": e.get("apertura", ""),
            "valor_hcad": e.get("valor_hcad", ""), "techo_teorico": e.get("techo_teorico", ""),
            "homestead": e.get("homestead", ""), "etapa": e.get("etapa_final", ""), "decision": e.get("decision", ""),
            "motivo_revisor": rs.get("motivo_del_revisor") or e.get("motivo", ""),
            "condiciones_para_comprar": rs.get("condiciones_para_comprar", ""),
            "primera_contradiccion": rs.get("primera_contradiccion", ""),
            "demandados_DistrictClerk_(tuyo)": "", "citacion_(tuyo)": "", "bancarrota_PACER_(tuyo)": "", "notas_(tuyo)": "",
            "property_id": r.get("property_id", "")})

    def key(x):
        try:
            ap = float(x["apertura"])
        except ValueError:
            ap = 1e12
        return (x["aprobada"] != "SI", x["tipo"] != "LOTE", x["homestead"] == "yes", ap)

    rows.sort(key=key)
    out = run / "demandados_bancarrota.csv"
    with out.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} filas; {sum(1 for x in rows if x['aprobada'] == 'SI')} aprobadas -> {out}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv)
