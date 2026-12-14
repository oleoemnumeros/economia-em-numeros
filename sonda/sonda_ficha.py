"""Sonda: baixa os dados públicos de um município para o protótipo da ficha da cidade (Economia em Números)."""
import io, json, os, sys, time, traceback, zipfile, csv
import requests

COD = os.environ.get("COD", "2927408")
NOME = os.environ.get("NOME_TSE", "SALVADOR")
UF = os.environ.get("UF", "BA")
OUT = "sonda/out2"
os.makedirs(OUT, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (compatible; EconomiaEmNumeros/1.0)"}
log = {}

def get(url, **kw):
    for i in range(3):
        try:
            r = requests.get(url, headers=UA, timeout=kw.pop("timeout", 90), **kw)
            return r
        except Exception as e:
            err = e
            time.sleep(3)
    raise err

def salva(nome, obj):
    with open(f"{OUT}/{nome}.json", "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)

def tarefa(nome, fn):
    t = time.time()
    try:
        r = fn()
        salva(nome, r)
        log[nome] = {"ok": True, "s": round(time.time() - t, 1)}
    except Exception as e:
        log[nome] = {"ok": False, "erro": f"{type(e).__name__}: {e}", "tb": traceback.format_exc()[-800:]}

def json_de(url, **kw):
    r = get(url, **kw)
    return {"url": url, "status": r.status_code, "dados": r.json() if r.status_code == 200 else r.text[:500]}

IBGE = "https://servicodados.ibge.gov.br/api"
SIDRA = "https://apisidra.ibge.gov.br/values"

TSE_MUN = os.environ.get("TSE_MUN", "38490")
def tse_json():
    out = {}
    for cargo in ("0011", "0013"):
        url = f"https://resultados.tse.jus.br/oficial/ele2024/619/dados-simplificados/{UF.lower()}/{UF.lower()}{TSE_MUN}-c{cargo}-e000619-r.json"
        out[cargo] = json_de(url)
    return out
tarefa("tse_2024", tse_json)
for t in ("9509", "9426", "6449"):
    tarefa(f"sidra_{t}", lambda t=t: json_de(f"{SIDRA}/t/{t}/n6/{COD}/v/all/p/last%203"))
salva("_log", log)
print(json.dumps({k: v.get("ok") for k, v in log.items()}, indent=1))
