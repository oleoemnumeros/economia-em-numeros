"""Sonda temporária (clima do relatório), 3ª rodada: NASA POWER e CHIRPS nas 182 estações das normais 1991-2020,
para medir o erro de cada base contra a medição do Inmet."""
import concurrent.futures as cf
import json
import os
import re
import time

import requests

OUT = "sonda/out_clima3"
os.makedirs(OUT, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
log = {}
FIM = time.time() + 45 * 60


def get(url, timeout=240):
    for t in range(3):
        try:
            r = requests.get(url, headers=UA, timeout=timeout)
            if r.status_code in (429, 500, 502, 503, 504):
                raise RuntimeError(f"HTTP {r.status_code}")
            return r
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(5 * (t + 1))
    raise err


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


# estações das normais 1991-2020 com chuva completa e coordenada oficial
coord = {str(int(l[2])): (l[6], l[5]) for l in json.load(open("sonda/out_clima2/estacoes_9120.json")) if isinstance(l[2], (int, float)) and isinstance(l[5], (int, float))}
norm = {}
for v, arq in (("p", "normais_PREC"), ("tx", "normais_TMAX"), ("tn", "normais_TMIN")):
    for l in json.load(open(f"sonda/out_clima/{arq}.json")):
        if isinstance(l[1], (int, float)):
            vals = [num(x) for x in l[4:17]]
            norm.setdefault(str(int(l[1])), {"n": l[2], "uf": l[3]})[v] = vals
est = {c: d for c, d in norm.items() if c in coord and d.get("p") and all(x is not None for x in d["p"][:12])}
log["estacoes"] = len(est)

# CHIRPS pela IRI Data Library: descobre a sintaxe que funciona, testando em Salvador (Ondina)
IRI = "https://iridl.ldeo.columbia.edu/SOURCES/.UCSB/.CHIRPS/.v2p0/.monthly/.global/.precipitation/"
SUFIXOS = [
    "T/(Jan%201991)/(Dec%202020)/RANGEEDGES/X/{x}/VALUE/Y/{y}/VALUE/yearly-climatology/T/exch/table-/text/text/skipanyNaN/-table/.html",
    "X/{x}/VALUE/Y/{y}/VALUE/T/(Jan%201991)/(Dec%202020)/RANGEEDGES/yearly-climatology/T/exch/table-/text/text/skipanyNaN/-table/.html",
    "X/({x})/VALUE/Y/({y})/VALUE/T/(Jan%201991)/(Dec%202020)/RANGEEDGES/yearly-climatology/T+exch+table-+text+text+skipanyNaN+-table+.html",
]


def chirps(x, y, suf):
    r = get(IRI + suf.format(x=x, y=y))
    if r.status_code != 200:
        return None, r.text[:300]
    vals = [float(v) for v in re.findall(r"<td[^>]*>\s*(-?\d+\.?\d*(?:[eE][-+]?\d+)?)\s*</td>", r.text)]
    return vals, r.text[:600]


sx, sy = coord["83229"]
suf_ok = None
for i, s in enumerate(SUFIXOS):
    try:
        vals, amostra = chirps(sx, sy, s)
        log[f"iri_teste_{i}"] = {"vals": vals[:30] if vals else None, "amostra": amostra}
        if vals and len(vals) >= 12:
            suf_ok = s
            break
    except Exception as e:  # noqa: BLE001
        log[f"iri_teste_{i}"] = {"erro": str(e)[:300]}
log["iri_sufixo"] = suf_ok

NASA = ("https://power.larc.nasa.gov/api/temporal/climatology/point?parameters=PRECTOTCORR,T2M_MAX,T2M_MIN"
        "&community=AG&longitude={x}&latitude={y}&format=JSON")
DIAS = [31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
MES = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def uma(c):
    x, y = coord[c]
    out = {"c": c, "xy": [x, y]}
    if time.time() > FIM:
        return out
    try:
        p = get(NASA.format(x=x, y=y)).json()["properties"]["parameter"]
        out["nasa_p"] = [round(p["PRECTOTCORR"][m] * DIAS[i], 1) for i, m in enumerate(MES)]
        out["nasa_tx"] = [p["T2M_MAX"][m] for m in MES]
        out["nasa_tn"] = [p["T2M_MIN"][m] for m in MES]
    except Exception as e:  # noqa: BLE001
        out["nasa_erro"] = str(e)[:150]
    if suf_ok:
        try:
            vals, _ = chirps(x, y, suf_ok)
            out["chirps_bruto"] = vals
        except Exception as e:  # noqa: BLE001
            out["chirps_erro"] = str(e)[:150]
    return out


res = {}
with cf.ThreadPoolExecutor(4) as ex:
    for o in ex.map(uma, sorted(est)):
        res[o["c"]] = {**o, **est[o["c"]]}
json.dump(res, open(f"{OUT}/comparacao.json", "w"), ensure_ascii=False)
log["com_nasa"] = sum(1 for v in res.values() if "nasa_p" in v)
log["com_chirps"] = sum(1 for v in res.values() if v.get("chirps_bruto"))
json.dump(log, open(f"{OUT}/_log.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(log, ensure_ascii=False, indent=1)[:5000])
