"""Relatório do município: os dados que mudam pouco, para os 5.570 municípios.

Cada parte baixa um arquivo nacional e grava um resumo compacto em data/relatorio/. O que muda todo mês
(Caged, salários, Bolsa Família, repasses) já está em data/ e entra na hora de gerar o site.

  base      IBGE, API de Localidades: nome, UF, regiões                     base.json
  ibge      SIDRA: área, Censo 2022, estimativas, PIB, empresas, agro       ibge.json.gz
  malhas    IBGE, malhas: mapa da UF (traço simples) e contorno da cidade    malhas/UF.json, contornos.json.gz
  tse       TSE, votação por candidato, eleições municipais de 2024         tse2024.json.gz
  ideb      Inep, Ideb por município e rede                                 ideb.json.gz
  clima     Inmet, Normais 1991-2020; estação mais próxima até 50 km        clima.json.gz
  emendas   CGU, emendas parlamentares por local de aplicação               emendas.json.gz
  comex     Comex em Números (MDIC): exportação e importação por ano        comex.json.gz
  siconfi   Tesouro, Siconfi: receitas, despesas e pessoal, cidade a cidade siconfi/COD.json (aos poucos)

Uso: python scripts/relatorio_dados.py [partes...] [--minutos N] [--forcar]
Sem partes, roda as que estão vencidas (cada uma tem a sua validade) e o Siconfi até acabar o tempo.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import datetime as dt
import gzip
import io
import json
import math
import re
import socket
import ssl
import sys
import time
import traceback
import unicodedata
import urllib.parse
import zipfile
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / "data" / "relatorio"
IBGE = "https://servicodados.ibge.gov.br/api"
SIDRA = "https://apisidra.ibge.gov.br/values"
SIC = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt"
UA = {"User-Agent": "Mozilla/5.0 (compatible; EconomiaEmNumeros/1.0; dados abertos)"}
HOJE = dt.date.today()
LOG: dict = {}

UFS = {"11": "RO", "12": "AC", "13": "AM", "14": "RR", "15": "PA", "16": "AP", "17": "TO", "21": "MA", "22": "PI", "23": "CE",
       "24": "RN", "25": "PB", "26": "PE", "27": "AL", "28": "SE", "29": "BA", "31": "MG", "32": "ES", "33": "RJ", "35": "SP",
       "41": "PR", "42": "SC", "43": "RS", "50": "MS", "51": "MT", "52": "GO", "53": "DF"}
# Validade de cada parte, em dias (o Siconfi tem regra própria, cidade a cidade)
VALIDADE = {"base": 30, "ibge": 14, "malhas": 180, "tse": 365, "ideb": 30, "clima": 180, "emendas": 7, "comex": 7}
ARQ = {"base": "base.json", "ibge": "ibge.json.gz", "malhas": "contornos.json.gz", "tse": "tse2024.json.gz", "ideb": "ideb.json.gz",
       "clima": "clima.json.gz", "emendas": "emendas.json.gz", "comex": "comex.json.gz"}


def log(*a):
    print(*a, flush=True)


def get(url, tentativas=4, timeout=180, sessao=None, **kw):
    err = None
    for t in range(tentativas):
        try:
            r = (sessao or requests).get(url, headers=UA, timeout=timeout, **kw)
            if r.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"HTTP {r.status_code}")
            return r
        except Exception as e:  # noqa: BLE001
            err = e
            # 429 = pedidos demais: espera mais (o Siconfi limita a frequência)
            time.sleep((15 if "429" in str(e) else 4) * (t + 1))
    raise err


def grava(nome: str, obj) -> None:
    p = PASTA / nome
    p.parent.mkdir(parents=True, exist_ok=True)
    txt = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    if nome.endswith(".gz"):
        with gzip.GzipFile(p, "wb", mtime=0) as g:  # mtime fixo: o arquivo só muda quando o dado muda
            g.write(txt.encode())
    else:
        p.write_text(txt, encoding="utf-8")


def le(nome: str):
    p = PASTA / nome
    if not p.exists():
        return None
    if nome.endswith(".gz"):
        return json.load(gzip.open(p, "rt", encoding="utf-8"))
    return json.loads(p.read_text(encoding="utf-8"))


def norm(s: str) -> str:
    """Nome sem acento, minúsculo e só letras e números (para casar nomes de fontes diferentes)."""
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


def num(v):
    if v is None:
        return None
    s = str(v).strip()
    if s in ("", "-", "...", "..", "X", "x", "ND", "nd"):
        return None
    try:
        return float(s.replace(",", ".")) if s.count(",") == 1 and "." not in s else float(s)
    except ValueError:
        return None


def br(s: str) -> float:
    """Valor no formato 1.234,56."""
    s = (s or "").strip()
    return float(s.replace(".", "").replace(",", ".")) if s else 0.0


def base_municipios() -> dict:
    b = le("base.json")
    if not b:
        raise RuntimeError("rode a parte 'base' primeiro")
    return b["mun"]


# ---------------------------------------------------------------- base
def parte_base():
    r = get(f"{IBGE}/v1/localidades/municipios?view=nivelado")
    mun = {}
    for m in r.json():
        mun[str(m["municipio-id"])] = [m["municipio-nome"], m["UF-sigla"], m["UF-nome"], m["regiao-nome"],
                                       m.get("regiao-imediata-nome") or "", m.get("regiao-intermediaria-nome") or ""]
    if len(mun) < 5500:
        raise RuntimeError(f"só {len(mun)} municípios")
    grava("base.json", {"gerado": HOJE.isoformat(), "fonte": "IBGE, API de Localidades", "mun": mun})
    return {"municipios": len(mun)}


# ---------------------------------------------------------------- IBGE (SIDRA)
def sidra(caminho: str) -> list[dict]:
    r = get(f"{SIDRA}/{caminho}", timeout=400)
    if r.status_code != 200:
        raise RuntimeError(f"SIDRA {r.status_code}: {caminho}: {r.text[:200]}")
    d = r.json()
    return d[1:] if isinstance(d, list) else []


def anos_tabela(t: int) -> list[str]:
    m = get(f"{IBGE}/v3/agregados/{t}/periodos").json()
    return [p["id"] for p in m]


def classificacoes(t: int) -> dict:
    m = get(f"{IBGE}/v3/agregados/{t}/metadados").json()
    return {c["nome"]: c["id"] for c in m.get("classificacoes", [])}


def parte_ibge():
    out: dict = {}
    def M(c):
        return out.setdefault(c, {})
    # Censo 2022: população, área e densidade
    for r in sidra("t/4714/n6/all/v/93,6318,614/p/all"):
        k = {"93": "pc", "6318": "a", "614": "d"}[r["D2C"]]
        M(r["D1C"])[k] = num(r["V"])
    # Estimativas da população (em blocos de anos: a API limita o tamanho da resposta)
    anos = anos_tabela(6579)
    for i in range(0, len(anos), 6):
        for r in sidra(f"t/6579/n6/all/v/9324/p/{','.join(anos[i:i + 6])}"):
            v = num(r["V"])
            if v:
                M(r["D1C"]).setdefault("pe", []).append([int(r["D3N"]), v])
    # Alfabetização (Censo 2022): total de sexo, cor ou raça e idade
    cl = classificacoes(9543)
    filtro = "/".join(f"c{cl[n]}/{c}" for n, c in (("Sexo", 6794), ("Cor ou raça", 95251), ("Idade", 100362)) if n in cl)
    for r in sidra(f"t/9543/n6/all/v/2513/p/all/{filtro}"):
        M(r["D1C"])["al"] = num(r["V"])
    # PIB: série do PIB, participação na UF e no Brasil e valor adicionado por setor
    anos = anos_tabela(5938)
    for i in range(0, len(anos), 8):
        for r in sidra(f"t/5938/n6/all/v/37/p/{','.join(anos[i:i + 8])}"):
            v = num(r["V"])
            if v:
                M(r["D1C"]).setdefault("pib", []).append([int(r["D3N"]), v * 1000])
    for r in sidra(f"t/5938/n6/all/v/496,497/p/{anos[-1]}"):
        M(r["D1C"])["pbr" if r["D2C"] == "496" else "puf"] = num(r["V"])
    vab: dict = {}
    for v in (498, 513, 517, 6575, 525):
        for r in sidra(f"t/5938/n6/all/v/{v}/p/{','.join(anos[-4:])}"):
            x = num(r["V"])
            if x is not None:
                vab.setdefault(r["D1C"], {}).setdefault(int(r["D3N"]), {})[v] = x * 1000
    for c, por_ano in vab.items():
        ok = [a for a, d in por_ano.items() if all(k in d for k in (513, 517, 6575, 525))]
        if ok:
            a = max(ok)
            d = por_ano[a]
            M(c)["vab"] = [a, d[513], d[517], d[6575], d[525]]
    # Cadastro Central de Empresas
    anos = anos_tabela(9509)[-3:]
    for r in sidra(f"t/9509/n6/all/v/367,707,708,10143/p/{','.join(anos)}"):
        v = num(r["V"])
        if v is not None:
            M(r["D1C"]).setdefault("cem", {}).setdefault(r["D2C"], {})[r["D3N"]] = v
    # Produção agrícola (valor por produto) e rebanhos: por UF, para caber no limite da API
    ano_pam = anos_tabela(5457)[-1]
    ano_ppm = anos_tabela(3939)[-1]
    for cuf in UFS:
        if cuf == "53":
            continue
        pam: dict = {}
        for r in sidra(f"t/5457/n6/in%20n3%20{cuf}/v/215/p/{ano_pam}/c782/all"):
            v = num(r["V"])
            if v:
                pam.setdefault(r["D1C"], {})[r["D4N"].rstrip("*")] = v
        for c, d in pam.items():
            tot = d.pop("Total", None)
            top = sorted(d.items(), key=lambda kv: -kv[1])[:5]
            M(c)["pam"] = [int(ano_pam), tot, top]
    for r in sidra(f"t/3939/n6/all/v/105/p/{ano_ppm}/c79/all"):
        v = num(r["V"])
        if v and " - " not in r["D4N"].replace(" - total", ""):
            M(r["D1C"]).setdefault("ppm", [int(ano_ppm), []])[1].append([r["D4N"].replace(" - total", ""), v])
    for c, d in out.items():
        for k in ("pe", "pib"):
            if k in d:
                d[k].sort()
        if "ppm" in d:
            d["ppm"][1].sort(key=lambda x: -x[1])
    grava("ibge.json.gz", {"gerado": HOJE.isoformat(), "fonte": "IBGE, SIDRA (tabelas 4714, 6579, 9543, 5938, 9509, 5457, 3939)", "mun": out})
    return {"municipios": len(out), "com_pib": sum(1 for d in out.values() if "pib" in d)}


# ---------------------------------------------------------------- malhas
def _aneis(geom):
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    return [anel for poly in polys for anel in poly[:1]]  # só o contorno externo de cada polígono


def _dp(pts, tol):
    """Douglas-Peucker iterativo. Anel fechado é cortado no ponto mais distante do início."""
    if len(pts) < 4:
        return pts
    if tuple(pts[0]) == tuple(pts[-1]):
        x0, y0 = pts[0]
        k = max(range(len(pts)), key=lambda m: (pts[m][0] - x0) ** 2 + (pts[m][1] - y0) ** 2)
        if 0 < k < len(pts) - 1:
            return _dp(pts[:k + 1], tol)[:-1] + _dp(pts[k:], tol)
    manter = [False] * len(pts)
    manter[0] = manter[-1] = True
    pilha = [(0, len(pts) - 1)]
    while pilha:
        i, j = pilha.pop()
        (x1, y1), (x2, y2) = pts[i], pts[j]
        dx, dy = x2 - x1, y2 - y1
        n = math.hypot(dx, dy) or 1e-12
        dmax, k = -1, -1
        for m in range(i + 1, j):
            x, y = pts[m]
            d = abs(dy * (x - x1) - dx * (y - y1)) / n
            if d > dmax:
                dmax, k = d, m
        if dmax > tol:
            manter[k] = True
            pilha += [(i, k), (k, j)]
    return [p for p, f in zip(pts, manter) if f]


def _delta(pts, esc):
    """Coordenadas inteiras (grau × esc) em diferenças: [x0, y0, dx1, dy1, ...]."""
    out, px, py = [], 0, 0
    for x, y in pts:
        ix, iy = round(x * esc), round(y * esc)
        if out and ix == px and iy == py:
            continue
        out += [ix - px, iy - py]
        px, py = ix, iy
    return out


def _centroide(aneis):
    a = cx = cy = 0.0
    for r in aneis:
        for (x0, y0), (x1, y1) in zip(r, r[1:]):
            f = x0 * y1 - x1 * y0
            a += f
            cx += (x0 + x1) * f
            cy += (y0 + y1) * f
    if abs(a) < 1e-12:
        xs = [p[0] for r in aneis for p in r]
        ys = [p[1] for r in aneis for p in r]
        return [sum(xs) / len(xs), sum(ys) / len(ys)]
    return [cx / (3 * a), cy / (3 * a)]


def parte_malhas():
    contornos, n = {}, 0
    for cuf, sg in UFS.items():
        q = "formato=application/vnd.geo%2Bjson&intrarregiao=municipio"
        g_min = get(f"{IBGE}/v3/malhas/estados/{cuf}?{q}&qualidade=minima").json()
        feats = []
        for f in g_min["features"]:
            cod = str(f["properties"]["codarea"])
            feats.append([cod, [_delta(_dp(r, 0.004), 1000) for r in _aneis(f["geometry"]) if len(r) > 3]])
        grava(f"malhas/{sg}.json", {"uf": sg, "esc": 1000, "m": feats})
        g_int = get(f"{IBGE}/v3/malhas/estados/{cuf}?{q}&qualidade=intermediaria").json()
        for f in g_int["features"]:
            cod = str(f["properties"]["codarea"])
            aneis = [r for r in _aneis(f["geometry"]) if len(r) > 3]
            xs = [p[0] for r in aneis for p in r]
            ys = [p[1] for r in aneis for p in r]
            tol = max(max(xs) - min(xs), max(ys) - min(ys)) / 350
            aneis.sort(key=len, reverse=True)
            simp = [_dp(r, tol) for r in aneis[:12]]
            contornos[cod] = {"c": [round(v, 4) for v in _centroide(aneis)], "g": [_delta(r, 10000) for r in simp if len(r) > 3]}
            n += 1
    grava("contornos.json.gz", {"gerado": HOJE.isoformat(), "fonte": "IBGE, API de Malhas (qualidade intermediária, simplificada)", "esc": 10000, "mun": contornos})
    return {"municipios": n}


# ---------------------------------------------------------------- TSE 2024
# Nomes antigos ou grafias diferentes (TSE e Comex Stat) -> nome no IBGE, por UF
_APELIDOS = {
    "RN": {"Arês": "Arez", "Açu": "Assú", "Presidente Juscelino": "Serra Caiada", "Boa Saúde": "Januário Cicco"},
    "PE": {"Belém de São Francisco": "Belém do São Francisco", "Lagoa do Itaenga": "Lagoa de Itaenga"},
    "MG": {"Brasópolis": "Brazópolis", "Dona Eusébia": "Dona Euzébia", "São Thomé das Letras": "São Tomé das Letras",
           "Barão de Monte Alto": "Barão do Monte Alto"},
    "PA": {"Eldorado dos Carajás": "Eldorado do Carajás", "Santa Isabel do Pará": "Santa Izabel do Pará"},
    "SP": {"Embu": "Embu das Artes", "São Luís do Paraitinga": "São Luiz do Paraitinga"},
    "TO": {"Fortaleza do Tabocão": "Tabocão", "São Valério da Natividade": "São Valério"},
    "MA": {"Governador Edison Lobão": "Ribeirãozinho do Maranhão"},
    "CE": {"Itapagé": "Itapajé"},
    "RJ": {"Parati": "Paraty", "Trajano de Moreis": "Trajano de Moraes"},
    "SC": {"Piçarras": "Balneário Piçarras", "Presidente Castelo Branco": "Presidente Castello Branco"},
    "MT": {"Poxoréo": "Poxoréu", "Santo Antônio do Leverger": "Santo Antônio de Leverger"},
    "BA": {"Santa Teresinha": "Santa Terezinha", "Camacã": "Camacan"},
    "PB": {"Seridó": "São Vicente do Seridó", "São Sebastião da Lagoa de Roça": "São Sebastião de Lagoa de Roça"},
    "RR": {"São Luiz": "São Luiz do Anauá"},
    "RO": {"Alvorada do Oeste": "Alvorada D'Oeste", "Espigão do Oeste": "Espigão D'Oeste"},
    "PR": {"Munhoz de Mello": "Munhoz de Melo"},
    "SE": {"Amparo de São Francisco": "Amparo do São Francisco"},
}
APELIDOS = {(uf, norm(a)): norm(b) for uf, d in _APELIDOS.items() for a, b in d.items()}


def casar(idx: dict, uf: str, nome: str):
    """Código IBGE do município pelo nome e UF, tolerando acentos e os nomes antigos conhecidos."""
    n = norm(nome)
    return idx.get((uf, n)) or idx.get((uf, APELIDOS.get((uf, n), "")))
PARTICULAS = {"de", "da", "do", "das", "dos", "e"}


def nome_proprio(s: str) -> str:
    ps = s.lower().split()
    return " ".join(p if (i and p in PARTICULAS) else p[:1].upper() + p[1:] for i, p in enumerate(ps))


def parte_tse():
    base = base_municipios()
    idx = {(uf, norm(nome)): c for c, (nome, uf, *_r) in base.items()}
    url = "https://cdn.tse.jus.br/estatistica/sead/odsele/votacao_candidato_munzona/votacao_candidato_munzona_2024.zip"
    z = zipfile.ZipFile(io.BytesIO(get(url, timeout=600).content))
    arq = [n for n in z.namelist() if n.endswith(".csv") and "BRASIL" not in n]
    votos, valid, sit, nao_casados = {}, {}, {}, set()
    for a in arq:
        with z.open(a) as f:
            rd = csv.reader(io.TextIOWrapper(f, encoding="latin-1"), delimiter=";")
            cab = next(rd)
            ix = {c: i for i, c in enumerate(cab)}
            for l in rd:
                if "ordin" not in norm(l[ix["NM_TIPO_ELEICAO"]]):
                    continue
                uf, nm = l[ix["SG_UF"]], l[ix["NM_MUNICIPIO"]]
                cod = casar(idx, uf, nm)
                if not cod:
                    nao_casados.add(f"{uf}/{nm}")
                    continue
                cargo = l[ix["DS_CARGO"]]
                turno = int(l[ix["NR_TURNO"]])
                k = (cod, turno, cargo, l[ix["SQ_CANDIDATO"]])
                v = max(0, int(l[ix["QT_VOTOS_NOMINAIS_VALIDOS"]] or 0))
                if k not in votos:
                    votos[k] = [nome_proprio(l[ix["NM_URNA_CANDIDATO"]]), l[ix["SG_PARTIDO"]], 0]
                votos[k][2] += v
                sit[k] = l[ix["DS_SIT_TOT_TURNO"]]
                valid[(cod, turno, cargo)] = valid.get((cod, turno, cargo), 0) + v
    out: dict = {}
    for (cod, turno, cargo, sq), (nome, part, v) in votos.items():
        d = out.setdefault(cod, {})
        s = sit[(cod, turno, cargo, sq)]
        if cargo == "Prefeito":
            d.setdefault("p", {}).setdefault(str(turno), []).append([nome, part, v, s])
        elif cargo == "Vereador" and s in ("ELEITO POR QP", "ELEITO POR MÉDIA", "ELEITO"):
            d.setdefault("v", []).append([nome, part, v])
    for cod, d in out.items():
        for t, l in d.get("p", {}).items():
            l.sort(key=lambda x: -x[2])
            d.setdefault("pv", {})[t] = valid.get((cod, int(t), "Prefeito"), 0)
            d["p"][t] = l[:6]
        if "v" in d:
            d["v"].sort(key=lambda x: -x[2])
            cad: dict = {}
            for _, part, _v in d["v"]:
                cad[part] = cad.get(part, 0) + 1
            d["vc"] = sorted(cad.items(), key=lambda kv: (-kv[1], kv[0]))
            d["vn"] = len(d["v"])
            d["v"] = d["v"][:5]
    grava("tse2024.json.gz", {"gerado": HOJE.isoformat(), "fonte": "TSE, votação por candidato e município, eleições municipais de 2024 (eleição ordinária)", "mun": out})
    return {"municipios": len(out), "nao_casados": sorted(nao_casados)}


# ---------------------------------------------------------------- Ideb
def _sessao_inep() -> requests.Session:
    """O servidor do Inep não envia o certificado intermediário. Completa a cadeia com o intermediário indicado
    no próprio certificado (AIA) e mantém a verificação ligada. Certificados raiz baixados assim não entram."""
    import certifi
    from cryptography import x509
    from cryptography.hazmat.primitives.serialization import Encoding
    from cryptography.hazmat.primitives.serialization.pkcs7 import load_der_pkcs7_certificates
    from cryptography.x509.oid import AuthorityInformationAccessOID, ExtensionOID
    host = "download.inep.gov.br"
    der = None
    for t in range(5):
        try:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE  # só para ler o certificado do site; o download abaixo é verificado
            with socket.create_connection((host, 443), timeout=60) as s, ctx.wrap_socket(s, server_hostname=host) as tls:
                der = tls.getpeercert(binary_form=True)
            break
        except Exception:  # noqa: BLE001
            time.sleep(10 * (t + 1))
    if der is None:
        raise RuntimeError("não consegui ler o certificado do Inep")
    pems, cert = [], x509.load_der_x509_certificate(der)
    for _ in range(3):
        try:
            aia = cert.extensions.get_extension_for_oid(ExtensionOID.AUTHORITY_INFORMATION_ACCESS).value
        except x509.ExtensionNotFound:
            break
        url = next((d.access_location.value for d in aia if d.access_method == AuthorityInformationAccessOID.CA_ISSUERS), None)
        if not url:
            break
        b = get(url, timeout=60).content
        try:
            prox = x509.load_der_x509_certificate(b)
        except ValueError:
            try:
                prox = x509.load_pem_x509_certificate(b)
            except ValueError:
                prox = load_der_pkcs7_certificates(b)[0]
        if prox.subject == prox.issuer:
            break
        pems.append(prox.public_bytes(Encoding.PEM).decode())
        cert = prox
    pacote = Path("/tmp/ca-inep.pem")
    pacote.write_text(Path(certifi.where()).read_text() + "\n" + "\n".join(pems))
    s = requests.Session()
    s.verify = str(pacote)
    return s


def parte_ideb():
    import openpyxl
    s = _sessao_inep()
    out: dict = {}
    meta = {}
    for et, curto in (("anos_iniciais", "ai"), ("anos_finais", "af"), ("ensino_medio", "em")):
        conteudo, ano = None, None
        for a in range(HOJE.year, HOJE.year - 5, -1):
            r = get(f"https://download.inep.gov.br/ideb/resultados/divulgacao_{et}_municipios_{a}.zip", sessao=s, timeout=600)
            if r.status_code == 200 and r.content[:2] == b"PK":
                conteudo, ano = r.content, a
                break
        if not conteudo:
            raise RuntimeError(f"Ideb {et}: arquivo não encontrado")
        z = zipfile.ZipFile(io.BytesIO(conteudo))
        nome = next(n for n in z.namelist() if n.lower().endswith(".xlsx"))
        ws = openpyxl.load_workbook(io.BytesIO(z.read(nome)), read_only=True).worksheets[0]
        linhas = [["" if c is None else str(c) for c in l] for l in ws.iter_rows(values_only=True)]
        hi = next(i for i, l in enumerate(linhas) if l and l[0] == "SG_UF")
        cab = linhas[hi]
        ix = {c: i for i, c in enumerate(cab)}
        anos = [int(c[-4:]) for c in cab if c.startswith("VL_OBSERVADO_")]
        meta[curto] = {"anos": anos, "arquivo": nome}
        uf_mun: dict = {}
        for l in linhas[hi + 1:]:
            if len(l) < len(cab) or not l[1].isdigit():
                continue
            cod, rede = l[1], l[3]
            serie = [num(l[ix[f"VL_OBSERVADO_{a}"]]) for a in anos]
            if all(v is None for v in serie):
                continue
            d = out.setdefault(cod, {}).setdefault(curto, {"r": {}})
            d["r"][rede] = serie
            if rede == "Municipal":
                d["s"], d["p"] = num(l[ix[f"VL_NOTA_MEDIA_{anos[-1]}"]]), num(l[ix[f"VL_INDICADOR_REND_{anos[-1]}"]])
                if serie[-1] is not None:
                    uf_mun.setdefault(l[0], []).append((serie[-1], cod))
        for uf, vs in uf_mun.items():
            ord_ = sorted(v for v, _ in vs)
            med = ord_[len(ord_) // 2] if len(ord_) % 2 else (ord_[len(ord_) // 2 - 1] + ord_[len(ord_) // 2]) / 2
            for v0, cod in vs:
                out[cod][curto]["uf"] = [sum(1 for v, _ in vs if v > v0), sum(1 for v, _ in vs if v < v0), len(vs), round(med, 2)]
    grava("ideb.json.gz", {"gerado": HOJE.isoformat(), "fonte": "Inep, Ideb: resultados por município e rede", "meta": meta, "mun": out})
    return {"municipios": len(out), "anos": {k: v["anos"][-1] for k, v in meta.items()}}


# ---------------------------------------------------------------- clima (Inmet)
def _dist_km(a, b):
    (lo1, la1), (lo2, la2) = a, b
    p1, p2 = math.radians(la1), math.radians(la2)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


BASE_NORMAIS = "https://portal.inmet.gov.br/uploads/normais/"


def coordenadas_estacoes(linhas) -> dict:
    """Lista oficial das estações das normais: Nº, Código, Nome, UF, Latitude, Longitude, ... -> {código: (lon, lat)}."""
    out = {}
    for l in linhas:
        l = list(l or [])
        if len(l) >= 6 and isinstance(l[1], (int, float)) and isinstance(l[4], (int, float)) and isinstance(l[5], (int, float)):
            out[str(int(l[1]))] = (float(l[5]), float(l[4]))
    return out


def parte_clima():
    import openpyxl
    cont = le("contornos.json.gz")
    if not cont:
        raise RuntimeError("rode a parte 'malhas' primeiro (centro de cada município)")
    norm_: dict = {}
    for v in ("PREC", "TMAX", "TMIN"):
        r = get(f"{BASE_NORMAIS}Normal-Climatologica-{v}.xlsx", timeout=300)
        ws = openpyxl.load_workbook(io.BytesIO(r.content), read_only=True).worksheets[0]
        for l in ws.iter_rows(values_only=True):
            if not l or l[0] is None:
                continue
            cod = str(int(l[0])) if isinstance(l[0], (int, float)) else str(l[0]).strip()
            if not re.fullmatch(r"[A-Z]?\d{3,6}", cod):   # cabeçalhos ficam de fora
                continue
            vals = [num(x) for x in l[3:16]]
            if vals[12] is None and all(v is not None for v in vals[:12]) and v == "PREC":
                vals[12] = round(sum(vals[:12]), 1)   # total do ano = soma dos 12 meses
            norm_.setdefault(cod, {"nome": str(l[1]).strip(), "uf": str(l[2]).strip()})[v] = vals
    # Coordenadas: a lista oficial das estações das normais 1991-2020 (a API do Inmet só traz as estações em operação)
    r = get(BASE_NORMAIS + urllib.parse.quote("Normal-Climatologica-ESTAÇÕES.xlsx"), timeout=300)
    coords = coordenadas_estacoes(openpyxl.load_workbook(io.BytesIO(r.content), read_only=True).worksheets[0].iter_rows(values_only=True))
    est = {}
    for c, d in norm_.items():
        if d.get("PREC") and d["PREC"][12] is not None and c in coords:
            xy = coords[c]
            est[c] = {"n": d["nome"], "uf": d["uf"], "xy": [round(xy[0], 4), round(xy[1], 4)], "p": d["PREC"], "tx": d.get("TMAX"), "tn": d.get("TMIN")}
    LOG["clima_diag"] = {"normais": len(norm_), "com_chuva": sum(1 for d in norm_.values() if d.get("PREC") and d["PREC"][12] is not None),
                         "coordenadas": len(coords), "usadas": len(est),
                         "com_chuva_sem_coordenada": [f"{c} {d['nome']}/{d['uf']}" for c, d in norm_.items()
                                                      if d.get("PREC") and d["PREC"][12] is not None and c not in coords][:15]}
    if len(est) < 100:
        raise RuntimeError(f"só {len(est)} estações com coordenada e chuva")
    mun = {}
    for cod, c in cont["mun"].items():
        melhor = min(((_dist_km(c["c"], e["xy"]), k) for k, e in est.items()), default=None)
        if melhor and melhor[0] <= 50:
            mun[cod] = [melhor[1], round(melhor[0])]
    grava("clima.json.gz", {"gerado": HOJE.isoformat(), "fonte": "Inmet, Normais Climatológicas do Brasil 1991-2020", "raio_km": 50,
                             "est": est, "mun": mun})
    return {"estacoes": len(est), "municipios_com_estacao": len(mun)}


# ---------------------------------------------------------------- clima estimado (cidades sem estação do Inmet a até 50 km)
CLIMATESERV = "https://climateserv.servirglobal.net/api/"
POWER_DIARIO = ("https://power.larc.nasa.gov/api/temporal/daily/point?parameters=T2M_MAX,T2M_MIN&community=AG"
                "&longitude={x}&latitude={y}&start=19910101&end=20201231&format=JSON")


def _desdelta(r, esc):
    pts, x, y = [], 0, 0
    for i in range(0, len(r), 2):
        x += r[i]
        y += r[i + 1]
        pts.append([x / esc, y / esc])
    return pts


def poligono_municipio(ct: dict, esc: int = 10000, max_pts: int = 40) -> list:
    """Maior anel do contorno do município, simplificado até max_pts pontos (o pedido ao ClimateSERV vai no endereço)."""
    anel = max((_desdelta(r, esc) for r in ct["g"]), key=len)
    if anel[0] != anel[-1]:
        anel.append(anel[0])
    xs, ys = [p[0] for p in anel], [p[1] for p in anel]
    tol = max(max(xs) - min(xs), max(ys) - min(ys)) / 400
    simp = _dp(anel, tol)
    while len(simp) > max_pts:
        tol *= 1.5
        simp = _dp(anel, tol)
    simp = [[round(x, 4), round(y, 4)] for x, y in simp]
    if simp[0] != simp[-1]:
        simp.append(simp[0])
    return simp


def _quadrado(xy, d=0.03):
    x, y = xy
    return [[x - d, y - d], [x + d, y - d], [x + d, y + d], [x - d, y + d], [x - d, y - d]]


def chuva_por_mes(dados: list):
    """Média de cada mês (mm) a partir da série diária do ClimateSERV; None se faltar muito dado."""
    soma, anos, dias = [0.0] * 12, set(), 0
    for it in dados:
        v = (it.get("value") or {}).get("avg")
        if v is None or (isinstance(v, float) and math.isnan(v)) or v < 0:
            continue
        soma[int(it["month"]) - 1] += v
        anos.add(int(it["year"]))
        dias += 1
    if dias < 365 * 25:
        return None
    meses = [round(x / len(anos), 1) for x in soma]
    return meses + [round(sum(meses), 1)]


def _chirps(poligono: list, sessao) -> list:
    geo = json.dumps({"type": "Polygon", "coordinates": [poligono]}, separators=(",", ":"))
    dados = []
    for ini, fim in (("01/01/1991", "12/31/2010"), ("01/01/2011", "12/31/2020")):   # a API aceita até 20 anos por pedido
        r = get(CLIMATESERV + "submitDataRequest/", sessao=sessao, timeout=120,
                params={"datatype": 0, "begintime": ini, "endtime": fim, "intervaltype": 0, "operationtype": 5, "geometry": geo})
        resp = r.json()
        if not isinstance(resp, list) or len(resp) != 1:
            raise RuntimeError(f"ClimateSERV recusou o pedido: {str(resp)[:150]}")
        jid = resp[0]
        for _ in range(150):
            time.sleep(4)
            pr = get(CLIMATESERV + "getDataRequestProgress/", sessao=sessao, timeout=60, params={"id": jid}).json()
            if pr and (pr[0] >= 100 or pr[0] == -1):
                break
        d = get(CLIMATESERV + "getDataFromRequest/", sessao=sessao, timeout=300, params={"id": jid}).json()
        if "data" not in d:
            raise RuntimeError(f"ClimateSERV sem dados: {str(d)[:150]}")
        dados += d["data"]
    return dados


def _temperatura_nasa(xy, sessao) -> dict:
    p = get(POWER_DIARIO.format(x=round(xy[0], 4), y=round(xy[1], 4)), sessao=sessao, timeout=180).json()["properties"]["parameter"]
    out = {}
    for k, nome in (("T2M_MAX", "tx"), ("T2M_MIN", "tn")):
        soma = [[0.0, 0] for _ in range(12)]
        for d, v in p[k].items():
            if v is not None and v > -900:
                soma[int(d[4:6]) - 1][0] += v
                soma[int(d[4:6]) - 1][1] += 1
        meses = [round(a / n, 1) if n else None for a, n in soma]
        out[nome] = meses + ([round(sum(meses) / 12, 1)] if all(m is not None for m in meses) else [None])
    return out


def clima_sat_cidade(cod: str, ct: dict, sessao) -> dict:
    out = {"atualizado": HOJE.isoformat(), "periodo": "1991-2020"}
    p = chuva_por_mes(_chirps(poligono_municipio(ct), sessao))
    out["area"] = "municipio"
    if p is None:   # município menor que um pixel do CHIRPS (~5 km): quadrado em volta do centro
        p = chuva_por_mes(_chirps(_quadrado(ct["c"]), sessao))
        out["area"] = "centro"
    if p is None:
        raise RuntimeError(f"{cod}: CHIRPS sem dados")
    out["p"] = p
    out.update(_temperatura_nasa(ct["c"], sessao))
    return out


def parte_clima_sat(minutos: float):
    """Chuva (CHIRPS, média 1991-2020 no território do município) e temperatura (NASA POWER, 1991-2020) para as cidades
    sem estação do Inmet a até 50 km. Aos poucos, dentro do tempo dado; cada cidade é baixada uma vez por ano."""
    clima = le("clima.json.gz")
    cont = le("contornos.json.gz")
    if not clima or not cont:
        raise RuntimeError("faltam clima.json.gz ou contornos.json.gz")
    fila = []
    for cod in prioridade():
        if cod in clima["mun"] or cod not in cont["mun"]:
            continue
        d = le(f"clima_sat/{cod}.json")
        if d and (HOJE - dt.date.fromisoformat(d["atualizado"])).days < 365:
            continue
        fila.append(cod)
    fim = time.time() + minutos * 60
    n = 6
    sessoes = [requests.Session() for _ in range(n)]
    feitos, erros = 0, []

    def um(args):
        i, cod = args
        return cod, clima_sat_cidade(cod, cont["mun"][cod], sessoes[i % n])
    with cf.ThreadPoolExecutor(n) as ex:
        it = iter(enumerate(fila))
        rodando = set()
        while True:
            while len(rodando) < n and time.time() < fim:
                try:
                    rodando.add(ex.submit(um, next(it)))
                except StopIteration:
                    break
            if not rodando:
                break
            pronto, rodando = cf.wait(rodando, return_when=cf.FIRST_COMPLETED)
            for f in pronto:
                try:
                    cod, d = f.result()
                    grava(f"clima_sat/{cod}.json", d)
                    feitos += 1
                except Exception as e:  # noqa: BLE001
                    erros.append(str(e)[:150])
    return {"baixadas_agora": feitos, "na_fila": len(fila) - feitos, "erros": len(erros), "exemplos_erro": erros[:5]}


# ---------------------------------------------------------------- emendas (CGU)
def parte_emendas():
    r = get("https://portaldatransparencia.gov.br/download-de-dados/emendas-parlamentares/UNICO", timeout=600, allow_redirects=True)
    if r.content[:2] != b"PK":
        raise RuntimeError(f"emendas: resposta inesperada {r.status_code} {r.headers.get('content-type')}")
    z = zipfile.ZipFile(io.BytesIO(r.content))
    nome = next(n for n in z.namelist() if n == "EmendasParlamentares.csv")
    out: dict = {}
    ano_max = 0
    with z.open(nome) as f:
        rd = csv.reader(io.TextIOWrapper(f, encoding="latin-1"), delimiter=";")
        cab = next(rd)
        ix = {c: i for i, c in enumerate(cab)}
        for l in rd:
            cod = l[ix["Código Município IBGE"]].strip()
            if not cod.isdigit() or len(cod) != 7:
                continue
            a = int(l[ix["Ano da Emenda"]])
            ano_max = max(ano_max, a)
            pago = br(l[ix["Valor Pago"]]) + br(l[ix["Valor Restos A Pagar Pagos"]])
            d = out.setdefault(cod, {"a": {}, "f": {}})
            x = d["a"].setdefault(str(a), [0.0, 0.0])
            x[0] += pago
            x[1] += br(l[ix["Valor Empenhado"]])
            d["f"].setdefault(str(a), {})
            fn = l[ix["Nome Função"]].strip()
            d["f"][str(a)][fn] = d["f"][str(a)].get(fn, 0) + pago
    for d in out.values():
        for a in d["a"]:
            d["a"][a] = [round(v, 2) for v in d["a"][a]]
        d["f"] = {a: {k: round(v, 2) for k, v in fs.items() if v} for a, fs in d["f"].items()}
    grava("emendas.json.gz", {"gerado": HOJE.isoformat(), "fonte": "CGU, Portal da Transparência, emendas parlamentares (arquivo único)",
                               "ano_max": ano_max, "mun": out})
    return {"municipios": len(out), "ano_max": ano_max}


# ---------------------------------------------------------------- comércio exterior (Comex em Números)
def parte_comex():
    base = base_municipios()
    idx = {(uf, norm(nome)): c for c, (nome, uf, *_r) in base.items()}
    out: dict = {}
    ate, falta = None, set()
    for fl, k in (("export", "x"), ("import", "m")):
        for a in range(2015, HOJE.year + 1):
            r = get(f"https://raw.githubusercontent.com/oleoemnumeros/comex-em-numeros/main/data/municipios/{fl}_serie_{a}.json.gz", timeout=120)
            if r.status_code != 200:
                continue
            d = json.loads(gzip.decompress(r.content))
            if a == HOJE.year or not ate:
                ate = d.get("ate") or ate
            for nome, val in d["dados"].items():
                meses = val[1] if isinstance(val, list) and len(val) == 2 and isinstance(val[1], list) else val
                m = re.match(r"^(.*) - ([A-Z]{2})$", nome)
                cod = casar(idx, m[2], m[1]) if m else None
                if not cod:
                    falta.add(nome)
                    continue
                out.setdefault(cod, {}).setdefault(k, {})[str(a)] = sum(v for v in meses if isinstance(v, (int, float)))
    grava("comex.json.gz", {"gerado": HOJE.isoformat(), "fonte": "MDIC/Secex, Comex Stat (via Comex em Números), US$ FOB por domicílio fiscal da empresa",
                             "ate": ate, "mun": out})
    return {"municipios": len(out), "nao_casados": sorted(falta)[:40], "ate": ate}


# ---------------------------------------------------------------- Siconfi (cidade a cidade)
def receitas_dca(itens: list) -> dict:
    """Receitas brutas realizadas (DCA Anexo I-C): totais e principais impostos e cotas."""
    r: dict = {}
    for i in itens:
        if i.get("coluna") != "Receitas Brutas Realizadas":
            continue
        m = re.match(r"^([\d.]+)\s*-?\s*(.*)", i["conta"])
        if not m:
            continue
        cod, nome, v = m[1], m[2].lower(), i["valor"]
        if cod.startswith("1.0.0.0"):
            r["co"] = v
        elif cod.startswith("1.1.0.0"):
            r["tr"] = v
        elif cod.startswith("1.7.0.0"):
            r["tf"] = v
        elif "serviços de qualquer natureza" in nome or (cod.startswith("1.1.1.4.51.0") and "serviços" in nome):
            r["iss"] = max(r.get("iss", 0), v)
        elif "propriedade predial" in nome:
            r["iptu"] = max(r.get("iptu", 0), v)
        elif "inter vivos" in nome:
            r["itbi"] = max(r.get("itbi", 0), v)
        elif ("retido na fonte" in nome or ("proventos de qualquer natureza" in nome and "imposto sobre a renda" in nome)) \
                and re.match(r"^1\.1\.1\.(2\.04|3\.03)\.0", cod):
            r["irrf"] = v
        elif "fundo de participação dos municípios" in nome and cod.count(".") >= 6 and \
                re.match(r"^1\.7\.1\.1\.51\.0|^1\.7\.2\.1\.01\.02|^1\.7\.1\.8\.01\.2", cod):
            r["fpm"] = max(r.get("fpm", 0), v)
        elif (nome.startswith("cota-parte do icms") or "cota-parte do imposto sobre operações relativas à circulação" in nome) and \
                re.match(r"^1\.7\.2\.1\.50\.0|^1\.7\.2\.2\.01\.01|^1\.7\.2\.8\.01\.1", cod):
            r["icms"] = max(r.get("icms", 0), v)
        elif (nome.startswith("cota-parte do ipva") or "propriedade de veículos" in nome) and \
                re.match(r"^1\.7\.2\.1\.51\.0|^1\.7\.2\.2\.01\.02|^1\.7\.2\.8\.01\.2", cod):
            r["ipva"] = max(r.get("ipva", 0), v)
    return {k: round(v, 2) for k, v in r.items()}


def despesas_dca(itens: list) -> dict:
    f, tot = {}, None
    for i in itens:
        if i.get("coluna") != "Despesas Liquidadas":
            continue
        m = re.match(r"^(\d\d) - (.*)", i["conta"])
        if m:
            f[m[2].strip()] = round(i["valor"], 2)
        elif i["conta"].startswith("Despesas Exceto"):
            tot = round(i["valor"], 2)
    return {"t": tot, "f": f} if f else {}


def pessoal_rgf(itens: list):
    p = next((i["valor"] for i in itens if i.get("cod_conta") == "DespesaComPessoalTotal" and "%" in (i.get("coluna") or "")), None)
    lim = {i["cod_conta"]: i["valor"] for i in itens if "%" in (i.get("coluna") or "") and i.get("cod_conta", "").startswith("Limite")}
    return p, lim


def _sic(caminho: str, sessao) -> list:
    r = get(f"{SIC}/{caminho}", sessao=sessao, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"Siconfi {r.status_code}")
    return r.json().get("items", [])


def siconfi_cidade(cod: str, sessao, ano_fim: int) -> dict:
    out = {"atualizado": HOJE.isoformat(), "rec": {}, "pes": []}
    for a in range(2015, ano_fim + 1):
        it = _sic(f"dca?an_exercicio={a}&no_anexo=DCA-Anexo%20I-C&id_ente={cod}", sessao)
        rec = receitas_dca(it)
        if rec:
            out["rec"][str(a)] = rec
    for a in range(ano_fim, ano_fim - 3, -1):
        des = despesas_dca(_sic(f"dca?an_exercicio={a}&no_anexo=DCA-Anexo%20I-E&id_ente={cod}", sessao))
        if des:
            out["des"] = {"ano": a, **des}
            break
    lim_ult, pref = {}, "Q"
    base_rgf = "rgf?co_tipo_demonstrativo=RGF&no_anexo=RGF-Anexo%2001&co_esfera=M&co_poder=E"
    for a in range(2015, ano_fim + 2):
        periodos = [("Q", 3), ("S", 2)] if a <= ano_fim else [("Q", 2), ("Q", 1), ("S", 1)]
        periodos.sort(key=lambda x: x[0] != pref)  # quem publica por semestre costuma manter o semestre
        for per, n in periodos:
            p, lim = pessoal_rgf(_sic(f"{base_rgf}&an_exercicio={a}&in_periodicidade={per}&nr_periodo={n}&id_ente={cod}", sessao))
            if p is not None:
                rot = str(a) if a <= ano_fim else f"{a}-{per}{n}"
                out["pes"].append([rot, round(p, 2)])
                lim_ult, pref = lim or lim_ult, per
                break
    if lim_ult:
        out["lim"] = [round(lim_ult.get(k), 2) for k in ("LimiteMaximoDespesaComPessoalTotal", "LimitePrudencialDespesaComPessoalTotal",
                                                         "LimiteDeAlertaDespesaComPessoalTotal") if lim_ult.get(k) is not None]
    return out


def prioridade() -> list[str]:
    """Capitais primeiro, depois por população estimada (maior antes)."""
    base = base_municipios()
    ib = (le("ibge.json.gz") or {}).get("mun", {})
    capitais = {"1100205", "1200401", "1302603", "1400100", "1501402", "1600303", "1721000", "2111300", "2211001", "2304400", "2408102",
                "2507507", "2611606", "2704302", "2800308", "2927408", "3106200", "3205309", "3304557", "3550308", "4106902", "4205407",
                "4314902", "5002704", "5103403", "5208707", "5300108"}
    def pop(c):
        pe = ib.get(c, {}).get("pe") or [[0, ib.get(c, {}).get("pc") or 0]]
        return pe[-1][1]
    return sorted(base, key=lambda c: (c not in capitais, -pop(c)))


def parte_siconfi(minutos: float, forcar=False):
    """Baixa as contas das prefeituras aos poucos, dentro do tempo dado. Cidade já baixada só volta depois de 60 dias
    (ou quando o ano mais recente ainda não tinha DCA e já passou maio)."""
    ano_fim = HOJE.year - 1 if HOJE.month >= 5 else HOJE.year - 2
    fila = []
    for cod in prioridade():
        d = le(f"siconfi/{cod}.json")
        if d and not forcar:
            idade = (HOJE - dt.date.fromisoformat(d["atualizado"])).days
            if idade < 60 and (str(ano_fim) in d["rec"] or idade < 15):
                continue
        fila.append(cod)
    fim = time.time() + minutos * 60
    feitos, erros = 0, []
    n = 3   # com 4 em paralelo o Siconfi começa a responder 429 (pedidos demais)
    sessoes = [requests.Session() for _ in range(n)]

    def um(args):
        i, cod = args
        return cod, siconfi_cidade(cod, sessoes[i % n], ano_fim)
    with cf.ThreadPoolExecutor(n) as ex:
        it = iter(enumerate(fila))
        rodando = set()
        while True:
            while len(rodando) < n and time.time() < fim:
                try:
                    rodando.add(ex.submit(um, next(it)))
                except StopIteration:
                    break
            if not rodando:
                break
            pronto, rodando = cf.wait(rodando, return_when=cf.FIRST_COMPLETED)
            for f in pronto:
                try:
                    cod, d = f.result()
                    grava(f"siconfi/{cod}.json", d)
                    feitos += 1
                except Exception as e:  # noqa: BLE001
                    erros.append(str(e)[:120])
    return {"baixadas_agora": feitos, "na_fila": len(fila) - feitos, "erros": len(erros), "exemplos_erro": erros[:5], "ano_fim": ano_fim}


PARTES = {"base": parte_base, "ibge": parte_ibge, "malhas": parte_malhas, "tse": parte_tse, "ideb": parte_ideb,
          "clima": parte_clima, "emendas": parte_emendas, "comex": parte_comex}


def vencida(p: str) -> bool:
    d = le(ARQ[p])
    if not d or "gerado" not in d:
        return True
    return (HOJE - dt.date.fromisoformat(d["gerado"])).days >= VALIDADE[p]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("partes", nargs="*")
    ap.add_argument("--minutos", type=float, default=30)
    ap.add_argument("--forcar", action="store_true")
    ap.add_argument("--log", default="_log.json", help="arquivo de log (cada workflow usa o seu, para não conflitar)")
    a = ap.parse_args()
    partes = a.partes or [p for p in PARTES if vencida(p)] + ["siconfi"]
    t0 = time.time()
    falhou = False
    for p in partes:
        t = time.time()
        try:
            if p in ("siconfi", "clima_sat"):
                resta = max(a.minutos - (time.time() - t0) / 60, 3)
                LOG[p] = parte_siconfi(resta, a.forcar) if p == "siconfi" else parte_clima_sat(resta)
            else:
                LOG[p] = PARTES[p]()
            LOG[p]["s"] = round(time.time() - t)
        except Exception as e:  # noqa: BLE001
            falhou = True
            LOG[p] = {"erro": f"{type(e).__name__}: {e}"[:400], "tb": traceback.format_exc()[-1200:]}
        log(p, json.dumps(LOG[p], ensure_ascii=False)[:1500])
    PASTA.mkdir(parents=True, exist_ok=True)
    (PASTA / a.log).write_text(json.dumps({"rodou": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), **LOG},
                                                ensure_ascii=False, indent=1), encoding="utf-8")
    if falhou:
        print("::warning::alguma parte do relatório falhou; veja data/relatorio/_log.json")


if __name__ == "__main__":
    sys.exit(main())
