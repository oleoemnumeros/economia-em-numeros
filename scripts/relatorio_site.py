"""Relatório do município: monta os dados de cada cidade e a página que o navegador transforma em relatório (e PDF).

Os dados que mudam pouco vêm de data/relatorio/ (scripts/relatorio_dados.py); os mensais (Caged, salários,
Bolsa Família, repasses) vêm dos arquivos que o site já usa. Cada página leva só os números da cidade
(uns 6 KB); o desenho é feito por assets/relatorio.js, igual para todas.
"""
from __future__ import annotations

import collections
import gzip
import html
import json
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
REL_URL = "relatorio/"
# As 50 cidades com PDF pronto: as 27 capitais e as maiores pela população estimada
CAPITAIS = {"1100205", "1200401", "1302603", "1400100", "1501402", "1600303", "1721000", "2111300", "2211001", "2304400", "2408102",
            "2507507", "2611606", "2704302", "2800308", "2927408", "3106200", "3205309", "3304557", "3550308", "4106902", "4205407",
            "4314902", "5002704", "5103403", "5208707", "5300108"}
N_PDF = 50


def _le(p: Path):
    if not p.exists():
        return None
    if p.suffix == ".gz":
        return json.load(gzip.open(p, "rt", encoding="utf-8"))
    return json.loads(p.read_text(encoding="utf-8"))


class Fontes:
    """Carrega uma vez os arquivos nacionais."""

    def __init__(self, dados: Path = RAIZ / "data"):
        r = dados / "relatorio"
        self.ok = (r / "base.json").exists()
        if not self.ok:
            return
        self.base = _le(r / "base.json")
        self.ibge = _le(r / "ibge.json.gz") or {"mun": {}}
        self.cont = _le(r / "contornos.json.gz") or {"mun": {}}
        self.tse = _le(r / "tse2024.json.gz") or {"mun": {}}
        self.ideb = _le(r / "ideb.json.gz") or {"mun": {}, "meta": {}}
        self.clima = _le(r / "clima.json.gz") or {"mun": {}, "est": {}}
        self.emendas = _le(r / "emendas.json.gz") or {"mun": {}}
        self.comex = _le(r / "comex.json.gz") or {"mun": {}}
        self.pasta_sic = r / "siconfi"
        self.pasta_clima_sat = r / "clima_sat"
        self.pasta_malhas = r / "malhas"
        self.emp = _le(dados / "emprego_mun.json")
        self.sal = _le(dados / "salarios.json")
        self.bf = _le(dados / "bolsa_familia.json")
        self.transf = self._transf(dados / "transferencias")

    @staticmethod
    def _transf(pasta: Path):
        arqs = sorted(p for p in pasta.glob("20*.json.gz"))[-12:] if pasta.exists() else []
        if not arqs:
            return None
        tot: dict = collections.defaultdict(collections.Counter)
        for a in arqs:
            d = json.load(gzip.open(a))
            for cod, itens in (d.get("mun") or {}).items():
                for k, v in itens.items():
                    tot[cod][k] += v[3]
        return {"per": [arqs[0].name[:7], arqs[-1].name[:7]], "mun": tot}

    def sic(self, cod: str):
        return _le(self.pasta_sic / f"{cod}.json")


def _grupos_transf(itens: collections.Counter) -> list:
    g = collections.Counter()
    for k, v in itens.items():
        if k.startswith(("FPM/", "FPM 1%")):
            g["FPM (inclui os adicionais de 1%)"] += v
        elif k in ("Royalties/ANP", "Royalties/FEP", "Royalties/PEA"):
            g["Royalties do petróleo (ANP e Fundo Especial)"] += v
        elif k == "Royalties/CFEM":
            g["Royalties da mineração (CFEM)"] += v
        elif k.startswith("LC 176"):
            g["Lei Kandir (LC 176)"] += v
        elif k.startswith("ITR"):
            g["ITR"] += v
    return [[n, round(v, 2)] for n, v in g.most_common() if v > 0]


def _r(v, d=2):
    return round(v, d) if isinstance(v, float) else v


def dados_cidade(F: Fontes, cod: str, url: str) -> dict:
    nome, uf, ufn, reg, imed, inter = F.base["mun"][cod]
    c6 = cod[:6]
    R: dict = {"c": cod, "n": nome, "uf": uf, "ufn": ufn, "rg": reg, "im": imed, "it": inter, "url": url}
    ib = F.ibge["mun"].get(cod) or {}
    R["g"] = {k: ib.get(k) for k in ("a", "pc", "d", "al") if ib.get(k) is not None}
    if ib.get("pe"):
        R["g"]["pe"] = ib["pe"]
    if ib.get("pib"):
        R["pib"] = {"s": [[a, round(v)] for a, v in ib["pib"]], "puf": ib.get("puf"), "pbr": ib.get("pbr"),
                    "vab": [ib["vab"][0]] + [round(v) for v in ib["vab"][1:]] if ib.get("vab") else None}
    if ib.get("cem"):
        cem = ib["cem"]
        anos = sorted({a for v in cem.values() for a in v})
        R["cem"] = {"anos": anos, **{k: [cem.get(c, {}).get(a) for a in anos] for k, c in (("emp", "367"), ("po", "707"), ("as", "708"), ("sal", "10143"))}}
    if ib.get("pam") or ib.get("ppm"):
        R["agro"] = {"pam": ib.get("pam"), "ppm": [ib["ppm"][0], ib["ppm"][1][:6]] if ib.get("ppm") else None}
    ct = F.cont["mun"].get(cod)
    if ct:
        R["geo"] = {"esc": F.cont.get("esc", 10000), "g": ct["g"]}
    # emprego (Caged) e salários de contratação
    if F.emp and (e := F.emp["mun"].get(c6)):
        R["cag"] = {"m": F.emp["meses"], "v": e["m"],
                    "set": sorted(([F.emp["secoes"].get(k, k), a, d] for k, (a, d) in e.get("s", {}).items()), key=lambda t: -(t[1] - t[2]))[:7]}
    if F.sal and (s := F.sal["mun"].get(c6)):
        top = sorted(s.get("c", {}).items(), key=lambda kv: -kv[1][0])[:10]
        R["sal"] = {"t": s["t"][0], "med": s["t"][1], "top": [[F.sal["cbo"].get(c, c), n, p] for c, (n, p) in top]}
    # Bolsa Família (13 meses)
    if F.bf:
        serie = [[m, v[c6][0], round(v[c6][2] or 0)] for m, v in sorted(F.bf["meses"].items()) if v.get(c6) and v[c6][0]]
        if serie:
            R["bf"] = serie[-13:]
    cx = F.comex["mun"].get(cod)
    R["cx"] = {"x": (cx or {}).get("x", {}), "m": (cx or {}).get("m", {}), "ate": F.comex.get("ate")}
    if (ide := F.ideb["mun"].get(cod)):
        R["ideb"] = {"anos": {k: v["anos"] for k, v in F.ideb.get("meta", {}).items()}, **ide}
    if (t := F.tse["mun"].get(cod)):
        R["tse"] = t
    if (cl := F.clima["mun"].get(cod)):
        e = F.clima["est"][cl[0]]
        R["cl"] = {"cod": cl[0], "km": cl[1], "n": e["n"], "uf": e["uf"], "p": e["p"], "tx": e.get("tx"), "tn": e.get("tn")}
    elif (sat := _le(F.pasta_clima_sat / f"{cod}.json")):
        # sem estação do Inmet a até 50 km: chuva do CHIRPS e temperatura da NASA, com o erro medido no texto
        R["cl"] = {"sat": 1, "area": sat.get("area"), "p": sat["p"], "tx": sat.get("tx"), "tn": sat.get("tn")}
    sic = F.sic(cod)
    R["sic"] = sic if sic else None
    if F.transf and (t := F.transf["mun"].get(cod)):
        R["tr"] = {"per": F.transf["per"], "i": _grupos_transf(t)}
    if (em := F.emendas["mun"].get(cod)):
        anos = sorted(em["a"], key=int)
        R["em"] = {"a": [[int(a), *em["a"][a]] for a in anos if int(a) >= 2016],
                   "f": sorted(collections.Counter({k: v for a in anos[-3:] for k, v in em["f"].get(a, {}).items()}).items(), key=lambda kv: -kv[1])[:6],
                   "fa": [int(anos[-3]) if len(anos) >= 3 else int(anos[0]), int(anos[-1])], "ate": F.emendas.get("ano_max")}
    return R


def cidades_pdf(F: Fontes) -> list[str]:
    def pop(c):
        ib = F.ibge["mun"].get(c) or {}
        return (ib.get("pe") or [[0, ib.get("pc") or 0]])[-1][1]
    ordem = sorted(F.base["mun"], key=lambda c: -pop(c))
    out = [c for c in ordem if c in CAPITAIS]
    for c in ordem:
        if len(out) >= N_PDF:
            break
        if c not in out:
            out.append(c)
    return out


def nome_pdf(R: dict, slug: str, uf_sigla: str) -> str:
    return f"relatorio-{slug}-{uf_sigla.lower()}.pdf"


def pagina(R: dict, v: str, goat: str, pdf: str | None, fontes_css: str, base_url: str) -> str:
    """Página do relatório: dados embutidos + desenho no navegador. Sem anúncios, para imprimir limpo."""
    nome = f'{R["n"]} ({R["uf"]})'
    titulo = f"Relatório de {nome}: população, economia, eleição, educação e contas da prefeitura"
    pop = (R["g"].get("pe") or [[None, R["g"].get("pc")]])[-1]
    desc = (f"Relatório gratuito de {nome} em PDF, com dados oficiais: "
            + (f"{_milhar(pop[1])} habitantes, " if pop[1] else "")
            + "PIB, emprego, salários, Bolsa Família, Ideb, eleição de 2024, receitas e despesas da prefeitura e repasses da União.")
    dados = json.dumps(R, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    botao = (f'<a class="rel-btn" href="{pdf}" download data-goatcounter-click="relatorio/pdf/{R["c"]}">Baixar PDF</a>' if pdf else
             f'<button class="rel-btn" type="button" id="rel-imprimir" data-goatcounter-click="relatorio/imprimir/{R["c"]}">Baixar PDF</button>')
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(titulo)}</title>
<meta name="description" content="{html.escape(desc)}">
<meta name="robots" content="noindex">
<link rel="canonical" href="{base_url}{R['url']}{REL_URL}">
<meta property="og:title" content="{html.escape(titulo)}">
<meta property="og:description" content="{html.escape(desc)}">
<meta property="og:image" content="{base_url}/assets/og.png">
<meta name="theme-color" content="#B58900">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
{fontes_css}
<link rel="stylesheet" href="/assets/relatorio.css?v={v}">
</head>
<body>
<div class="rel-barra"><a href="{R['url']}">← {html.escape(R['n'])} no Economia em Números</a>{botao}</div>
<main id="rel" aria-live="polite"><section class="pg carregando"><p class="kick">Relatório do município</p><h1>{html.escape(nome)}</h1>
<p>Montando o relatório… Se nada aparecer, ative o JavaScript do navegador.</p></section></main>
<script type="application/json" id="rel-dados">{dados}</script>
<script src="/assets/relatorio.js?v={v}" defer></script>
{goat}
</body>
</html>"""


def _milhar(v) -> str:
    return f"{v:,.0f}".replace(",", ".")


def gerar(saida: Path, municipios: dict, url_de, v: str, goat: str, fontes_css: str, base_url: str, dados: Path = RAIZ / "data"):
    """Escreve /municipios/<uf>/<cidade>/relatorio/ de cada cidade com página no site. Devolve (endereços, lista de PDFs a gerar)."""
    F = Fontes(dados)
    if not F.ok:
        return [], []
    meses = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
    ger = f"{int(v[8:10])} de {meses[int(v[5:7]) - 1]} de {v[:4]}"
    pdfs = set(cidades_pdf(F))
    urls, fila_pdf = [], []
    for cod, m in municipios.items():
        if cod not in F.base["mun"]:
            continue
        url = url_de(m)
        R = dados_cidade(F, cod, url)
        R["ger"] = ger
        pdf = nome_pdf(R, m["slug"], R["uf"]) if cod in pdfs else None
        destino = saida / url.strip("/") / REL_URL.strip("/")
        destino.mkdir(parents=True, exist_ok=True)
        (destino / "index.html").write_text(pagina(R, v, goat, pdf, fontes_css, base_url), encoding="utf-8")
        urls.append(url + REL_URL)
        if pdf:
            fila_pdf.append([url + REL_URL, pdf, cod])
    # mapas das UFs (um arquivo por estado, usado por todas as cidades dele)
    (saida / "assets" / "malhas").mkdir(parents=True, exist_ok=True)
    for p in sorted(F.pasta_malhas.glob("*.json")):
        (saida / "assets" / "malhas" / p.name).write_bytes(p.read_bytes())
    (saida / "assets" / "relatorio-pdfs.json").write_text(json.dumps(fila_pdf, ensure_ascii=False), encoding="utf-8")
    return urls, fila_pdf


def card_link(m: dict, url: str, tem_pdf: bool, origem: str = "ficha") -> str:
    """Chamada para o relatório. origem (ficha, fpm) entra no evento do GoatCounter, para saber de onde vêm as aberturas."""
    return ('<div class="card rel-chamada"><span class="eyebrow">Novo · grátis</span>'
            f'<h2>Relatório completo de {html.escape(m["nome"])}</h2>'
            '<p>População, clima, eleição de 2024, PIB, emprego e salários, Bolsa Família, Ideb, receitas e despesas da prefeitura, '
            'repasses da União e emendas, com a fonte oficial de cada número.</p>'
            f'<p><a class="ir" href="{url}{REL_URL}" data-goatcounter-click="relatorio/abrir/{origem}/{m["cod"]}">'
            f'{"Ver e baixar o PDF" if tem_pdf else "Ver o relatório e salvar em PDF"}</a></p></div>')   # a seta vem do CSS de .ir


def slug_txt(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
