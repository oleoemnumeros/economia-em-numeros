"""Sonda: baixa os dados públicos de um município para o protótipo da ficha da cidade (Economia em Números)."""
import io, json, os, sys, time, traceback, zipfile, csv
import requests

COD = os.environ.get("COD", "2927408")
NOME = os.environ.get("NOME_TSE", "SALVADOR")
UF = os.environ.get("UF", "BA")
OUT = "sonda/out3"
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


def tse_zip():
    out = {}
    for url in ("https://cdn.tse.jus.br/estatistica/sead/odsele/votacao_candidato_munzona/votacao_candidato_munzona_2024.zip",
                f"https://cdn.tse.jus.br/estatistica/sead/odsele/votacao_candidato_munzona/votacao_candidato_munzona_2024_{UF}.zip"):
        r = get(url, timeout=600)
        out[url] = {"status": r.status_code, "tam": len(r.content), "inicio": r.content[:40].hex()}
        if r.content[:2] != b"PK":
            continue
        z = zipfile.ZipFile(io.BytesIO(r.content))
        out["arquivos"] = z.namelist()
        arqs = [n for n in z.namelist() if n.lower().endswith(".csv") and f"_{UF}" in n.upper()]
        tot = {}
        for arq in arqs:
            with z.open(arq) as f:
                cab = None
                for l in csv.reader(io.TextIOWrapper(f, encoding="latin-1"), delimiter=";"):
                    if cab is None:
                        cab = l; ix = {c: i for i, c in enumerate(cab)}; out["cab"] = cab; continue
                    if l[ix["NM_UE"]].upper() != NOME:
                        continue
                    k = (l[ix["NR_TURNO"]], l[ix["DS_CARGO"]], l[ix["NM_URNA_CANDIDATO"]], l[ix["SG_PARTIDO"]], l[ix["DS_SIT_TOT_TURNO"]])
                    tot[k] = tot.get(k, 0) + int(l[ix["QT_VOTOS_NOMINAIS"]] or 0)
        out["linhas"] = [list(k) + [v] for k, v in sorted(tot.items(), key=lambda kv: -kv[1])]
        break
    return out
tarefa("tse_2024", tse_zip)
salva("_log", log)
print(json.dumps({k: v.get("ok") for k, v in log.items()}, indent=1))
