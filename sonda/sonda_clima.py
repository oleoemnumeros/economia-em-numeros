"""Sonda temporária (clima do relatório), 5ª rodada: CHIRPS (pelo ClimateSERV) 1991-2020 nas 182 estações das normais."""
import concurrent.futures as cf
import json
import os
import time

import requests

OUT = "sonda/out_clima5"
os.makedirs(OUT, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (compatible; EconomiaEmNumeros/1.0; dados abertos)"}
API = "https://climateserv.servirglobal.net/api/"
FIM = time.time() + 50 * 60
comp = json.load(open("sonda/out_clima3/comparacao.json"))


def get(path, params, timeout=120):
    err = None
    for t in range(3):
        try:
            r = requests.get(API + path, params=params, headers=UA, timeout=timeout)
            if r.status_code >= 500 or r.status_code == 429:
                raise RuntimeError(f"HTTP {r.status_code}")
            return r
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(10 * (t + 1))
    raise err


def janela(geo, ini, fim):
    jid = get("submitDataRequest/", {"datatype": 0, "begintime": ini, "endtime": fim, "intervaltype": 0,
                                     "operationtype": 5, "geometry": geo}).text.strip().strip('[]"')
    for _ in range(150):
        time.sleep(4)
        pr = get("getDataRequestProgress/", {"id": jid}, 60).text.strip()
        if pr in ("[100.0]", "[100]", "[-1]"):
            break
    return get("getDataFromRequest/", {"id": jid}, 300).json()["data"]


def uma(c):
    if time.time() > FIM:
        return c, None
    x, y = comp[c]["xy"]
    d = 0.03   # ~3 km para cada lado: o pixel do CHIRPS tem ~5 km
    geo = json.dumps({"type": "Polygon", "coordinates": [[[x - d, y - d], [x + d, y - d], [x + d, y + d], [x - d, y + d], [x - d, y - d]]]})
    try:
        dados = janela(geo, "01/01/1991", "12/31/2010") + janela(geo, "01/01/2011", "12/31/2020")   # a API aceita até 20 anos
    except Exception as e:  # noqa: BLE001
        return c, {"erro": str(e)[:200]}
    soma, anos = [0.0] * 12, set()
    for it in dados:
        v = (it.get("value") or {}).get("avg")
        if v is None or v < 0:
            continue
        soma[int(it["month"]) - 1] += v
        anos.add(it["year"])
    n = len(anos) or 30
    return c, {"p": [round(s / n, 1) for s in soma], "anos": n, "dias": len(dados)}


import random  # noqa: E402
ordem = sorted(comp)
random.Random(42).shuffle(ordem)
ordem.remove("83229")
ordem.insert(0, "83229")


res = {}
with cf.ThreadPoolExecutor(6) as ex:
    for c, o in ex.map(uma, ordem):
        if o:
            res[c] = o
json.dump(res, open(f"{OUT}/chirps.json", "w"), ensure_ascii=False)
log = {"ok": sum(1 for v in res.values() if "p" in v), "erros": [v["erro"] for v in res.values() if "erro" in v][:5],
       "salvador": res.get("83229")}
json.dump(log, open(f"{OUT}/_log.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(log, ensure_ascii=False, indent=1))
