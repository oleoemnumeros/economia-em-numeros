"""Sonda temporária (clima do relatório): normais do Inmet, listas de estações e onde estão as bases de chuva do CHIRPS."""
import io
import json
import os
import re

import requests

OUT = "sonda/out_clima"
os.makedirs(OUT, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (compatible; EconomiaEmNumeros/1.0; dados abertos)"}
log = {}


def get(url, **kw):
    return requests.get(url, headers=UA, timeout=kw.pop("timeout", 180), **kw)


# 1) normais: todas as linhas, cruas
import openpyxl  # noqa: E402
for v in ("PREC", "TMAX", "TMIN"):
    try:
        r = get(f"https://portal.inmet.gov.br/uploads/normais/Normal-Climatologica-{v}.xlsx")
        wb = openpyxl.load_workbook(io.BytesIO(r.content), read_only=True)
        log[v] = {"abas": wb.sheetnames}
        linhas = []
        for ws in wb.worksheets:
            for l in ws.iter_rows(values_only=True):
                linhas.append([ws.title] + ["" if c is None else (c if isinstance(c, (int, float)) else str(c)) for c in l[:17]])
        json.dump(linhas, open(f"{OUT}/normais_{v}.json", "w"), ensure_ascii=False)
        log[v]["linhas"] = len(linhas)
    except Exception as e:  # noqa: BLE001
        log[v] = {"erro": str(e)[:300]}

# 2) listas de estações do Inmet (convencionais e automáticas)
for t in ("M", "T"):
    try:
        r = get(f"https://apitempo.inmet.gov.br/estacoes/{t}")
        json.dump(r.json(), open(f"{OUT}/estacoes_{t}.json", "w"), ensure_ascii=False)
        log[f"estacoes_{t}"] = {"status": r.status_code, "n": len(r.json())}
    except Exception as e:  # noqa: BLE001
        log[f"estacoes_{t}"] = {"erro": str(e)[:300]}

# 3) catálogos alternativos (portal do Inmet)
for nome, url in (("catalogo_conv", "https://portal.inmet.gov.br/paginas/catalogoman"),
                  ("catalogo_aut", "https://portal.inmet.gov.br/paginas/catalogoaut"),
                  ("normais_pagina", "https://portal.inmet.gov.br/normais")):
    try:
        r = get(url)
        log[nome] = {"status": r.status_code, "tam": len(r.content), "links": sorted(set(re.findall(r'href="([^"]+\.(?:csv|xlsx|xls|json|zip|pdf))"', r.text)))[:60]}
    except Exception as e:  # noqa: BLE001
        log[nome] = {"erro": str(e)[:300]}

# 4) CHIRPS / CHPclim: o que existe para baixar
for nome, url in (("chpclim", "https://data.chc.ucsb.edu/products/CHPclim/"),
                  ("chirps_mensal", "https://data.chc.ucsb.edu/products/CHIRPS-2.0/global_monthly/tifs/"),
                  ("chirps_raiz", "https://data.chc.ucsb.edu/products/CHIRPS-2.0/global_monthly/")):
    try:
        r = get(url)
        hrefs = re.findall(r'href="([^"?][^"]*)"', r.text)
        log[nome] = {"status": r.status_code, "n": len(hrefs), "primeiros": hrefs[:25], "ultimos": hrefs[-8:]}
    except Exception as e:  # noqa: BLE001
        log[nome] = {"erro": str(e)[:300]}

json.dump(log, open(f"{OUT}/_log.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(log, ensure_ascii=False, indent=1)[:6000])
