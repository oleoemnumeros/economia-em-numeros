"""Sonda temporária (clima do relatório), 2ª rodada: lista oficial das estações das normais (com coordenadas),
normais 1981-2010 e acesso ao CHIRPS."""
import io
import json
import os
import re
import urllib.parse

import requests

OUT = "sonda/out_clima2"
os.makedirs(OUT, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
log = {}
BASE = "https://portal.inmet.gov.br/uploads/normais/"


def get(url, **kw):
    return requests.get(url, headers=UA, timeout=kw.pop("timeout", 180), **kw)


def planilha(nome, conteudo):
    linhas = []
    if conteudo[:2] == b"PK":
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(conteudo), read_only=True)
        for ws in wb.worksheets:
            for l in ws.iter_rows(values_only=True):
                linhas.append([ws.title] + ["" if c is None else (c if isinstance(c, (int, float)) else str(c)) for c in l[:20]])
    else:
        import xlrd
        wb = xlrd.open_workbook(file_contents=conteudo)
        for ws in wb.sheets():
            for i in range(ws.nrows):
                linhas.append([ws.name] + [c if isinstance(c, (int, float)) else str(c) for c in ws.row_values(i)[:20]])
    json.dump(linhas, open(f"{OUT}/{nome}.json", "w"), ensure_ascii=False)
    return len(linhas)


for nome, arq in (("estacoes_9120", "Normal-Climatologica-ESTAÇÕES.xlsx"),
                  ("estacoes_8110", "Estações-Normal-Climatoógica-1981-2010.xls"),
                  ("prec_8110", "30-Precipitação-Acumulada-NCB_1981-2010.xls"),
                  ("tmax_8110", "02-Temperatura-Máxima-NCB_1981-2010.xls"),
                  ("tmin_8110", "03-Temperatura-Mínima-NCB_1981-2010.xls")):
    try:
        r = get(BASE + urllib.parse.quote(arq))
        log[nome] = {"status": r.status_code, "tam": len(r.content)}
        if r.status_code == 200:
            log[nome]["linhas"] = planilha(nome, r.content)
    except Exception as e:  # noqa: BLE001
        log[nome] = {"erro": str(e)[:300]}

# CHIRPS: arquivo direto e serviço de recorte por ponto (IRI Data Library), testados em Salvador
testes = {
    "chc_tif": "https://data.chc.ucsb.edu/products/CHIRPS-2.0/global_monthly/tifs/chirps-v2.0.2020.01.tif.gz",
    "chc_nc": "https://data.chc.ucsb.edu/products/CHIRPS-2.0/global_monthly/netcdf/",
    "iri_ponto": "https://iridl.ldeo.columbia.edu/SOURCES/.UCSB/.CHIRPS/.v2p0/.monthly/.global/.precipitation/"
                 "X/-38.51/VALUE/Y/-13.01/VALUE/T/(Jan%201991)/(Dec%202020)/RANGEEDGES/T/12/splitstreamgrid/%5BT2%5Daverage/data.json",
}
for nome, url in testes.items():
    try:
        r = get(url, timeout=300, stream=True)
        b = r.raw.read(400000)
        log[nome] = {"status": r.status_code, "tipo": r.headers.get("content-type"), "tam_lido": len(b), "inicio": b[:600].decode("latin-1")}
    except Exception as e:  # noqa: BLE001
        log[nome] = {"erro": str(e)[:300]}

json.dump(log, open(f"{OUT}/_log.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(log, ensure_ascii=False, indent=1)[:6000])
