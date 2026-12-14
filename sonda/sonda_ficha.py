"""Sonda: baixa os dados públicos de um município para o protótipo da ficha da cidade (Economia em Números)."""
import io, json, os, sys, time, traceback, zipfile, csv
import requests

COD = os.environ.get("COD", "2927408")
NOME = os.environ.get("NOME_TSE", "SALVADOR")
UF = os.environ.get("UF", "BA")
OUT = "sonda/out"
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
tarefa("ibge_localidade", lambda: json_de(f"{IBGE}/v1/localidades/municipios/{COD}"))
tarefa("ibge_malha", lambda: json_de(f"{IBGE}/v3/malhas/municipios/{COD}?formato=application/vnd.geo%2Bjson&qualidade=intermediaria"))
tarefa("ibge_malha_meta", lambda: json_de(f"{IBGE}/v3/malhas/municipios/{COD}/metadados"))
tarefa("ibge_malha_uf", lambda: json_de(f"{IBGE}/v3/malhas/estados/{COD[:2]}?formato=application/vnd.geo%2Bjson&qualidade=minima&intrarregiao=municipio"))
for t, q in {"6579": "v/all/p/all", "4714": "v/all/p/all", "5938": "v/all/p/all", "1685": "v/all/p/last%206",
             "5457": "v/214,215,216/p/last%201/c782/all", "3939": "v/all/p/last%201/c79/all", "74": "v/all/p/last%201/c80/all",
             "9514": "v/all/p/all", "9543": "v/all/p/all", "6802": "v/all/p/all"}.items():
    tarefa(f"sidra_{t}", lambda t=t, q=q: json_de(f"{SIDRA}/t/{t}/n6/{COD}/{q}"))
# Siconfi: receitas (DCA I-C) de 2015 a 2025 e despesa com pessoal (RGF Anexo 01, 3º quadrimestre)
SIC = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt"
def siconfi_serie():
    out = {}
    for a in range(2015, 2026):
        out[f"dca_rec_{a}"] = json_de(f"{SIC}/dca?an_exercicio={a}&no_anexo=DCA-Anexo%20I-C&id_ente={COD}")
        out[f"dca_des_{a}"] = json_de(f"{SIC}/dca?an_exercicio={a}&no_anexo=DCA-Anexo%20I-E&id_ente={COD}")
        out[f"rgf_{a}"] = json_de(f"{SIC}/rgf?an_exercicio={a}&in_periodicidade=Q&nr_periodo=3&co_tipo_demonstrativo=RGF&no_anexo=RGF-Anexo%2001&co_esfera=M&co_poder=E&id_ente={COD}")
        time.sleep(1)
    for p in (1, 2):
        out[f"rgf_2026_{p}"] = json_de(f"{SIC}/rgf?an_exercicio=2026&in_periodicidade=Q&nr_periodo={p}&co_tipo_demonstrativo=RGF&no_anexo=RGF-Anexo%2001&co_esfera=M&co_poder=E&id_ente={COD}")
    return out
tarefa("siconfi", siconfi_serie)
# Clima: normais do Inmet 1991-2020 (planilhas por variável) e NASA POWER (série mensal)
def inmet():
    out = {}
    for v in ("PREC", "TMAX", "TMIN", "NUMDIAS-PREC", "Precipitacao-Acumulada", "Temperatura-Maxima", "Temperatura-Minima"):
        url = f"https://portal.inmet.gov.br/uploads/normais/Normal-Climatologica-{v}.xlsx"
        try:
            r = get(url, timeout=120)
            out[v] = {"status": r.status_code, "tam": len(r.content)}
            if r.status_code == 200 and r.content[:2] == b"PK":
                import openpyxl
                wb = openpyxl.load_workbook(io.BytesIO(r.content), read_only=True)
                ws = wb[wb.sheetnames[0]]
                linhas = [[str(c) if c is not None else "" for c in l] for l in ws.iter_rows(values_only=True)]
                out[v]["cab"] = linhas[:4]
                out[v]["linhas"] = [l for l in linhas if any(UF in c for c in l) and any(NOME[:6] in c.upper() for c in l)]
        except Exception as e:
            out[v] = {"erro": str(e)}
    return out
tarefa("inmet", inmet)
LAT, LON = os.environ.get("LAT", "-12.97"), os.environ.get("LON", "-38.51")
tarefa("nasa_mensal", lambda: json_de(f"https://power.larc.nasa.gov/api/temporal/monthly/point?parameters=PRECTOTCORR,T2M_MAX,T2M_MIN&community=AG&longitude={LON}&latitude={LAT}&start=2001&end=2025&format=JSON", timeout=180))
# TSE 2024: votação por candidato e município (só o município pedido)
def tse():
    url = f"https://cdn.tse.jus.br/estatistica/sead/odsele/votacao_candidato_munzona/votacao_candidato_munzona_2024_{UF}.zip"
    r = get(url, timeout=300)
    z = zipfile.ZipFile(io.BytesIO(r.content))
    arq = [n for n in z.namelist() if n.endswith(".csv") and UF in n][0]
    tot = {}
    cab = None
    with z.open(arq) as f:
        for l in csv.reader(io.TextIOWrapper(f, encoding="latin-1"), delimiter=";"):
            if cab is None:
                cab = l; ix = {c: i for i, c in enumerate(cab)}; continue
            if l[ix["NM_UE"]].upper() != NOME:
                continue
            k = (l[ix["NR_TURNO"]], l[ix["DS_CARGO"]], l[ix["NM_URNA_CANDIDATO"]], l[ix["SG_PARTIDO"]], l[ix["DS_SIT_TOT_TURNO"]], l[ix.get("NM_COLIGACAO", ix["SG_PARTIDO"])])
            tot[k] = tot.get(k, 0) + int(l[ix["QT_VOTOS_NOMINAIS"]] or 0)
    return {"url": url, "arquivo": arq, "cab": cab, "linhas": [list(k) + [v] for k, v in sorted(tot.items(), key=lambda kv: -kv[1])]}
tarefa("tse_2024", tse)
# IDEB por município (Inep): tenta 2025 e 2023, anos iniciais e finais
def ideb():
    out = {}
    for etapa in ("anos_iniciais", "anos_finais"):
        for ano in (2025, 2023):
            url = f"https://download.inep.gov.br/ideb/resultados/divulgacao_{etapa}_municipios_{ano}.zip"
            try:
                r = get(url, timeout=300)
            except Exception as e:
                out[f"{etapa}_{ano}"] = {"erro": str(e)}; continue
            out[f"{etapa}_{ano}"] = {"status": r.status_code, "tam": len(r.content)}
            if r.status_code != 200 or r.content[:2] != b"PK":
                continue
            z = zipfile.ZipFile(io.BytesIO(r.content))
            nome = [n for n in z.namelist() if n.lower().endswith((".xlsx", ".xls"))]
            out[f"{etapa}_{ano}"]["arquivos"] = z.namelist()
            if nome:
                import openpyxl
                wb = openpyxl.load_workbook(io.BytesIO(z.read(nome[0])), read_only=True)
                ws = wb[wb.sheetnames[0]]
                ls = [[str(c) if c is not None else "" for c in l] for l in ws.iter_rows(values_only=True)]
                out[f"{etapa}_{ano}"]["cab"] = ls[:12]
                out[f"{etapa}_{ano}"]["linhas"] = [l for l in ls if COD in l or COD[:6] in l]
            break
    return out
tarefa("ideb", ideb)
# Portal da Transparência: emendas parlamentares (arquivo único)
def emendas():
    url = "https://portaldatransparencia.gov.br/download-de-dados/emendas-parlamentares/UNICO"
    r = get(url, timeout=300, allow_redirects=True)
    out = {"status": r.status_code, "tam": len(r.content), "tipo": r.headers.get("content-type")}
    if r.content[:2] == b"PK":
        z = zipfile.ZipFile(io.BytesIO(r.content)); out["arquivos"] = z.namelist()
        for n in z.namelist():
            with z.open(n) as f:
                rd = csv.reader(io.TextIOWrapper(f, encoding="latin-1"), delimiter=";")
                cab = next(rd); out.setdefault("cab", {})[n] = cab
                ix = {c: i for i, c in enumerate(cab)}
                linhas = [l for l in rd if any(COD in c or (NOME in c.upper() and UF in " ".join(l)) for c in l)]
                out.setdefault("linhas", {})[n] = linhas[:3000]
    return out
tarefa("emendas", emendas)
salva("_log", log)
print(json.dumps({k: v.get("ok") for k, v in log.items()}, indent=1))
