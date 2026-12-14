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


def diag(ini, fim):
    x, y = comp["83229"]["xy"]
    d = 0.03
    geo = json.dumps({"type": "Polygon", "coordinates": [[[x - d, y - d], [x + d, y - d], [x + d, y + d], [x - d, y + d], [x - d, y - d]]]})
    out = {}
    t0 = time.time()
    r = get("submitDataRequest/", {"datatype": 0, "begintime": ini, "endtime": fim, "intervaltype": 0, "operationtype": 5, "geometry": geo})
    out["submit"] = r.text[:200]
    jid = r.text.strip().strip('[]"')
    prs = []
    for _ in range(150):
        time.sleep(4)
        pr = get("getDataRequestProgress/", {"id": jid}, 60).text.strip()
        prs.append(pr)
        if pr in ("[100.0]", "[100]", "[-1]"):
            break
    out["progresso"] = prs[-5:]
    dd = get("getDataFromRequest/", {"id": jid}, 300)
    out["status"] = dd.status_code
    out["inicio"] = dd.text[:300]
    try:
        j = dd.json()
        out["n"] = len(j.get("data", []))
        out["chaves"] = list(j)[:10]
    except Exception as e:  # noqa: BLE001
        out["json_erro"] = str(e)[:100]
    out["s"] = round(time.time() - t0)
    return out


log = {f"{a}": diag(a, b) for a, b in (("01/01/2020", "12/31/2020"), ("01/01/2011", "12/31/2020"), ("01/01/1991", "12/31/2020"))}
json.dump(log, open(f"{OUT}/_diag.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(log, ensure_ascii=False, indent=1))
raise SystemExit(0)


def uma(c):
    if time.time() > FIM:
        return c, None
    x, y = comp[c]["xy"]
    d = 0.03   # ~3 km para cada lado: o pixel do CHIRPS tem ~5 km
    geo = json.dumps({"type": "Polygon", "coordinates": [[[x - d, y - d], [x + d, y - d], [x + d, y + d], [x - d, y + d], [x - d, y - d]]]})
    try:
        jid = get("submitDataRequest/", {"datatype": 0, "begintime": "01/01/1991", "endtime": "12/31/2020", "intervaltype": 0,
                                         "operationtype": 5, "geometry": geo}).text.strip().strip('[]"')
        for _ in range(120):
            time.sleep(5)
            pr = get("getDataRequestProgress/", {"id": jid}, 60).text
            if "100" in pr or "-1" in pr:
                break
        dados = get("getDataFromRequest/", {"id": jid}, 300).json()["data"]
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


res = {}
with cf.ThreadPoolExecutor(4) as ex:
    for c, o in ex.map(uma, sorted(comp, key=lambda k: k != "83229")):
        if o:
            res[c] = o
json.dump(res, open(f"{OUT}/chirps.json", "w"), ensure_ascii=False)
log = {"ok": sum(1 for v in res.values() if "p" in v), "erros": [v["erro"] for v in res.values() if "erro" in v][:5],
       "salvador": res.get("83229")}
json.dump(log, open(f"{OUT}/_log.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(log, ensure_ascii=False, indent=1))
