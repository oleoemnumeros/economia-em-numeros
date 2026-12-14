"""Sonda temporária (clima do relatório), 4ª rodada.
1) NASA POWER diário 1991-2020 nas 182 estações: média das máximas e mínimas diárias e chuva, mesma definição e
   mesmo período das normais do Inmet (a climatologia mensal da NASA traz a máxima e a mínima do mês, não a média).
2) CHIRPS pelo ClimateSERV (SERVIR/NASA), testado em Salvador."""
import concurrent.futures as cf
import json
import os
import time

import requests

OUT = "sonda/out_clima4"
os.makedirs(OUT, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (compatible; EconomiaEmNumeros/1.0; dados abertos)"}
log = {}
FIM = time.time() + 45 * 60


def get(url, timeout=300, **kw):
    err = None
    for t in range(3):
        try:
            r = requests.get(url, headers=UA, timeout=timeout, **kw)
            if r.status_code in (429, 500, 502, 503, 504):
                raise RuntimeError(f"HTTP {r.status_code}")
            return r
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(8 * (t + 1))
    raise err


comp = json.load(open("sonda/out_clima3/comparacao.json"))

# 2) ClimateSERV (CHIRPS = datatype 0), Salvador, média mensal de 2020 só para testar o acesso
cs = {}
x, y = comp["83229"]["xy"]
geo = json.dumps({"type": "Polygon", "coordinates": [[[x - .03, y - .03], [x + .03, y - .03], [x + .03, y + .03], [x - .03, y + .03], [x - .03, y - .03]]]})
for base in ("https://climateserv.servirglobal.net/api/", "https://climateserv.servirglobal.net/chirps/"):
    try:
        r = get(base + "submitDataRequest/", params={"datatype": 0, "begintime": "01/01/2020", "endtime": "12/31/2020", "intervaltype": 1,
                                                     "operationtype": 5, "geometry": geo}, timeout=120)
        cs[base] = {"status": r.status_code, "resp": r.text[:400]}
        jid = r.text.strip().strip('[]"')
        if r.status_code == 200 and jid and len(jid) < 80:
            for _ in range(30):
                time.sleep(5)
                pr = get(base + "getDataRequestProgress/", params={"id": jid}, timeout=60).text
                if "100" in pr or "-1" in pr:
                    break
            d = get(base + "getDataFromRequest/", params={"id": jid}, timeout=120)
            cs[base]["dados"] = d.text[:1500]
            break
    except Exception as e:  # noqa: BLE001
        cs[base] = {"erro": str(e)[:300]}
log["climateserv"] = cs

# 1) NASA POWER diário
URL = ("https://power.larc.nasa.gov/api/temporal/daily/point?parameters=PRECTOTCORR,T2M_MAX,T2M_MIN&community=AG"
       "&longitude={x}&latitude={y}&start=19910101&end=20201231&format=JSON")


def uma(c):
    if time.time() > FIM:
        return c, None
    x, y = comp[c]["xy"]
    try:
        p = get(URL.format(x=x, y=y)).json()["properties"]["parameter"]
    except Exception as e:  # noqa: BLE001
        return c, {"erro": str(e)[:150]}
    soma = {k: [[0.0, 0] for _ in range(12)] for k in p}
    chuva_ano = {}
    for k, serie in p.items():
        for d, v in serie.items():
            if v is None or v <= -900:
                continue
            m = int(d[4:6]) - 1
            soma[k][m][0] += v
            soma[k][m][1] += 1
            if k == "PRECTOTCORR":
                chuva_ano[d[:4]] = chuva_ano.get(d[:4], 0) + v
    anos = len(chuva_ano) or 30
    return c, {"p": [round(s / anos, 1) for s, n in soma["PRECTOTCORR"]],
               "tx": [round(s / n, 2) if n else None for s, n in soma["T2M_MAX"]],
               "tn": [round(s / n, 2) if n else None for s, n in soma["T2M_MIN"]], "anos": anos}


res = {}
with cf.ThreadPoolExecutor(4) as ex:
    for c, o in ex.map(uma, sorted(comp)):
        if o:
            res[c] = o
json.dump(res, open(f"{OUT}/nasa_diario.json", "w"), ensure_ascii=False)
log["nasa_diario"] = {"ok": sum(1 for v in res.values() if "p" in v), "erros": [v["erro"] for v in res.values() if "erro" in v][:5]}
json.dump(log, open(f"{OUT}/_log.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(log, ensure_ascii=False, indent=1)[:5000])
