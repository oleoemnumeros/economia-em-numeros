#!/usr/bin/env python3
"""Gerador do site Economia em Números.

Lê data/dados.json (feito por scripts/atualizar.py) e data/copom_calendario.json e escreve as páginas
estáticas em docs/. Uso:
    python scripts/gerar_site.py                     # site de verdade
    python scripts/gerar_site.py --dados X --saida Y # outro dado/pasta (testes)
"""
import argparse
import datetime as dt
import gzip
import html
import json
import math
import re
import shutil
import statistics
import sys
import unicodedata
from urllib.parse import quote as urllib_quote
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from familia_card import TEXTO_COMPARTILHE, bloco_imagem, gera_card, sem_imagem, seta  # noqa: E402  imagem do resumo, igual nos portais

RAIZ = Path(__file__).resolve().parent.parent
SITE = RAIZ / "site"
DOMINIO = "economiaemnumeros.com.br"
BASE = f"https://{DOMINIO}"
# Contador de visitas (GoatCounter: sem cookies, não precisa de aviso de LGPD)
GOAT = '<script data-goatcounter="https://economiaemnumeros.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>'
FONTES_GOOGLE = ('<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
                 '<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Condensed:wght@500;600;700&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet">')

# Família em Números: para incluir um novo portal, acrescente uma linha nesta lista
FAMILIA = [
    ("Óleo em Números", "Petróleo e gás", "https://oleoemnumeros.com.br/", "#17758C"),
    ("Comex em Números", "Exportações e importações", "https://comexemnumeros.com.br/", "#1F85D0"),
    ("Voo em Números", "Pontualidade aérea", "https://vooemnumeros.com.br/", "#4FB8EE"),
    ("Economia em Números", "Macroeconomia", "https://economiaemnumeros.com.br/", "var(--eco)"),
    ("Imóveis em Números", "Preço real dos imóveis", "https://imoveisemnumeros.com.br/", "#7A52C7"),
    ("Investimento em Números", "Ações, FIIs e BDRs", "https://investimentoemnumeros.com.br/", "#3FB37F"),
]
# Ordem de leitura do analista (menu, rodapé, início, /dados/ e fontes seguem a mesma lógica):
# atividade → trabalho e renda → preços → juros → crédito → câmbio → setor externo → fiscal.
# Ordem padrão da Família em Números: Início, Resumos, temas do portal, lugares, ferramentas, Como funciona

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
MES_CURTO = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
MUNICIPIOS = {"brasilia", "goiania", "campo-grande", "rio-branco", "sao-luis", "aracaju"}  # as outras 10 áreas são regiões metropolitanas
NFSP_POSITIVO_E_DEFICIT = True  # convenção das séries de necessidades de financiamento (NFSP) do Banco Central: valor positivo = déficit
F_SELIC = "Banco Central do Brasil (SGS 432)"
F_PNAD_BR = "IBGE, PNAD Contínua (SIDRA, tabela 6381)"
F_PNAD_UF = "IBGE, PNAD Contínua (SIDRA, tabela 4099)"
F_CAGED = "Novo Caged (Ministério do Trabalho e Emprego), via Banco Central (SGS 28763)"
F_IPCA = "IBGE, via Banco Central do Brasil (SGS 433 e 13522)"
F_COMP = "IBGE (SIDRA, tabela 7060: variação e peso mensal de cada grupo e item do IPCA)"
F_IPCA_AREA = "IBGE (SIDRA, tabela 7060); série do Brasil: SGS 13522 do Banco Central"
F_PIB = "IBGE, Contas Nacionais Trimestrais (SIDRA, tabela 5932)"
F_IBC = "Banco Central do Brasil (SGS 24364 e 24363)"
F_CAMBIO = "Banco Central do Brasil (SGS 1, dólar venda)"
F_CRED_JUROS = "Banco Central do Brasil (SGS 20716 e 20740; Selic: SGS 432)"
F_CRED_INAD = "Banco Central do Brasil (SGS 21084 e 21112)"
F_CRED_ENDIV = "Banco Central do Brasil (SGS 29037)"
F_CRED_COMP = "Banco Central do Brasil (SGS 29034)"
F_PIM = "IBGE, Pesquisa Industrial Mensal - Produção Física (SIDRA, tabela 8888)"
F_PMC = "IBGE, Pesquisa Mensal de Comércio (SIDRA, tabela 8880)"
F_PMC_AMP = "IBGE, Pesquisa Mensal de Comércio, varejo ampliado (SIDRA, tabela 8881)"
F_EXT_CA = "Banco Central do Brasil, balanço de pagamentos (SGS 22701, 24419 e 23079)"
F_EXT_IDP = "Banco Central do Brasil, investimento direto no país (SGS 22885)"
F_EXT_RES = "Banco Central do Brasil, reservas internacionais (SGS 13621)"
F_EXT_ACOES = "Banco Central do Brasil, balanço de pagamentos: investimento em carteira, ações, passivos, líquido (SGS 22927)"
F_EXT_BAL = "Secex/MDIC (Comex Stat), via Comex em Números"
F_BF = "MDS, Matriz de Informação Social (MI Social); população: IBGE (SIDRA, tabela 6579)"
F_BF_PORTAL = "Portal da Transparência (CGU), pagamentos do Novo Bolsa Família; população: IBGE (SIDRA, tabela 6579)"
F_BF_MISTO = "MDS (MI Social) e Portal da Transparência (CGU); população: IBGE (SIDRA, tabela 6579)"
CRED_CHAVES = ("inad_pf", "inad_livre_pf", "juros_pf", "juros_livre_pf", "endividamento", "comprometimento")
NUM_PRIMEIRA_REUNIAO = 260  # 30–31/01/2024; mesma regra do robô (conferida com as atas 266, 268, 274 e 276 a 281)
ATAS_LISTA = "https://www.bcb.gov.br/publicacoes/atascopom/cronologicos"
UFS = {  # código IBGE -> (endereço, nome, sigla)
    "11": ("rondonia", "Rondônia", "RO"), "12": ("acre", "Acre", "AC"), "13": ("amazonas", "Amazonas", "AM"), "14": ("roraima", "Roraima", "RR"),
    "15": ("para", "Pará", "PA"), "16": ("amapa", "Amapá", "AP"), "17": ("tocantins", "Tocantins", "TO"), "21": ("maranhao", "Maranhão", "MA"),
    "22": ("piaui", "Piauí", "PI"), "23": ("ceara", "Ceará", "CE"), "24": ("rio-grande-do-norte", "Rio Grande do Norte", "RN"),
    "25": ("paraiba", "Paraíba", "PB"), "26": ("pernambuco", "Pernambuco", "PE"), "27": ("alagoas", "Alagoas", "AL"), "28": ("sergipe", "Sergipe", "SE"),
    "29": ("bahia", "Bahia", "BA"), "31": ("minas-gerais", "Minas Gerais", "MG"), "32": ("espirito-santo", "Espírito Santo", "ES"),
    "33": ("rio-de-janeiro", "Rio de Janeiro", "RJ"), "35": ("sao-paulo", "São Paulo", "SP"), "41": ("parana", "Paraná", "PR"),
    "42": ("santa-catarina", "Santa Catarina", "SC"), "43": ("rio-grande-do-sul", "Rio Grande do Sul", "RS"), "50": ("mato-grosso-do-sul", "Mato Grosso do Sul", "MS"),
    "51": ("mato-grosso", "Mato Grosso", "MT"), "52": ("goias", "Goiás", "GO"), "53": ("distrito-federal", "Distrito Federal", "DF"),
}


# ------------------------------------------------------------------ formatação
def esc(s) -> str:
    return html.escape(str(s), quote=True)


def nf(v, d=1) -> str:
    s = f"{v:,.{d}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".").replace("-", "−")  # sinal de menos de verdade


def pct(v, d=2) -> str:
    return nf(v, d) + "%"


def sinal(v, d=2) -> str:
    return ("+" if v > 0 else "−" if v < 0 else "") + nf(abs(v), d)


def mes_nome(p: str) -> str:
    return f"{MESES[int(p[5:]) - 1]} de {p[:4]}"


def mes_curto(p: str) -> str:
    return f"{MES_CURTO[int(p[5:]) - 1]}/{p[:4]}"


def mes_curtinho(p: str) -> str:
    return f"{MES_CURTO[int(p[5:]) - 1]}/{p[2:4]}"


def data_br(d: dt.date) -> str:
    return d.strftime("%d/%m/%Y")


def periodo_reuniao(ini: dt.date, fim: dt.date) -> str:
    if ini.month == fim.month:
        return f"{ini.day} e {fim.day} de {MESES[fim.month - 1]}"
    return f"{ini.day} de {MESES[ini.month - 1]} e {fim.day} de {MESES[fim.month - 1]}"


def periodo_curto(ini: dt.date, fim: dt.date) -> str:
    return f"{ini.day} e {fim.day} {MES_CURTO[fim.month - 1]}"


def periodo_tabela(ini: dt.date, fim: dt.date) -> str:
    """Versão compacta para tabelas estreitas: '3 e 4 nov 2026' ou '31 jul e 1 ago 2026'."""
    if ini.month == fim.month:
        return f"{ini.day} e {fim.day} {MES_CURTO[fim.month - 1]} {fim.year}"
    return f"{ini.day} {MES_CURTO[ini.month - 1]} e {fim.day} {MES_CURTO[fim.month - 1]} {fim.year}"


def ordinal_f(n: int) -> str:
    return f"{n}ª"


EM = {  # "em" + artigo: "na Bahia", "no Ceará", "em São Paulo"
    "RO": "em Rondônia", "AC": "no Acre", "AM": "no Amazonas", "RR": "em Roraima", "PA": "no Pará", "AP": "no Amapá", "TO": "no Tocantins",
    "MA": "no Maranhão", "PI": "no Piauí", "CE": "no Ceará", "RN": "no Rio Grande do Norte", "PB": "na Paraíba", "PE": "em Pernambuco",
    "AL": "em Alagoas", "SE": "em Sergipe", "BA": "na Bahia", "MG": "em Minas Gerais", "ES": "no Espírito Santo", "RJ": "no Rio de Janeiro",
    "SP": "em São Paulo", "PR": "no Paraná", "SC": "em Santa Catarina", "RS": "no Rio Grande do Sul", "MS": "no Mato Grosso do Sul",
    "MT": "no Mato Grosso", "GO": "em Goiás", "DF": "no Distrito Federal",
}


def rot_tri(cod: str, longo: bool = False) -> str:
    """'202602' -> '2º tri/26' (curto) ou '2º trimestre de 2026'."""
    q, ano = int(cod[4:]), cod[:4]
    return f"{q}º trimestre de {ano}" if longo else f"{q}º tri/{ano[2:]}"


def rot_movel(cod: str) -> str:
    """Trimestre móvel pelo mês final: '202606' -> 'abr-mai-jun de 2026'."""
    m, ano = int(cod[4:]), cod[:4]
    nomes = [MES_CURTO[(m - 3 + i) % 12] for i in range(3)]
    return "-".join(nomes) + f" de {ano}"


def rot_movel_curto(cod: str) -> str:
    """'202606' -> 'abr-jun/2026' (para tabelas estreitas)."""
    m, ano = int(cod[4:]), cod[:4]
    return f"{MES_CURTO[(m - 3) % 12]}-{MES_CURTO[m - 1]}/{ano}"


def mes_antes(m: str, n: int) -> str:
    """'2026-09', 12 -> '2025-09'."""
    k = int(m[:4]) * 12 + int(m[5:]) - 1 - n
    return f"{k // 12}-{k % 12 + 1:02d}"


def resultado_txt(v: float) -> str:
    """Resultado fiscal em % do PIB com sinal natural: positivo = superávit, negativo = déficit."""
    if round(abs(v), 1) == 0:
        return "resultado próximo de zero"
    return f"{'superávit' if v > 0 else 'déficit'} de {pct(abs(v), 1)} do PIB"


def var_pct(v, ref):
    return (v / ref - 1) * 100 if ref else None


def verbo_var(v, d=1, pos="cresceu", neg="recuou") -> str:
    """'cresceu 0,4%', 'recuou 0,3%' ou 'ficou estável' (quando arredonda para zero)."""
    if round(abs(v), d) == 0:
        return "ficou estável"
    return f"{pos if v > 0 else neg} {nf(abs(v), d)}%"


def pct_sinal(v, d=1) -> str:
    return "–" if v is None else f"{sinal(v, d)}%"


def saldo_txt(v: float) -> str:
    return ("+" if v > 0 else "−" if v < 0 else "") + nf(abs(v), 0)


# ------------------------------------------------------------------ dados
class Base:
    def __init__(self, dados: dict, calendario: dict, hoje: dt.date, resumos: dict | None = None, bf: dict | None = None, mun: dict | None = None):
        self.d = dados
        self.hoje = hoje
        self.mud = [(dt.date.fromisoformat(a), float(v)) for a, v in dados["selic"]["meta"]]
        self.ipca_m = {k: float(v) for k, v in dados["ipca"]["mensal"]}
        self.igpm_m = {k: float(v) for k, v in (dados.get("igpm") or {}).get("mensal", [])}
        self.inpc_m = {k: float(v) for k, v in (dados.get("inpc") or {}).get("mensal", [])}
        self.igpdi_m = {k: float(v) for k, v in (dados.get("igpdi") or {}).get("mensal", [])}
        self.cdi_m = {k: float(v) for k, v in (dados.get("cdi") or {}).get("mensal", [])}
        self.ipca_12 = {k: float(v) for k, v in dados["ipca"]["acum12"]}
        self.ref = max(self.ipca_12)
        self.areas = {}
        for slug, a in (dados.get("areas") or {}).items():
            self.areas[slug] = {"slug": slug, "nome": a["nome"], "uf": a["uf"],
                                "mensal": {k: float(v) for k, v in a["mensal"]}, "acum12": {k: float(v) for k, v in a["acum12"]}}
        self.comp = self._composicao(dados.get("composicao"))
        # a referência das áreas pode estar um mês atrás do Brasil; usamos o último mês comum
        meses_areas = [max(a["acum12"]) for a in self.areas.values() if a["acum12"]]
        self.ref_areas = min(meses_areas) if meses_areas else None
        self.reunioes = []
        for idx, (ini, fim) in enumerate(calendario["reunioes"]):
            i, f = dt.date.fromisoformat(ini), dt.date.fromisoformat(fim)
            ata = f + dt.timedelta(days=(1 - f.weekday()) % 7 or 7)  # primeira terça-feira depois da reunião
            self.reunioes.append({"ini": i, "fim": f, "ata": ata, "num": NUM_PRIMEIRA_REUNIAO + idx})
        self.focus = dados.get("focus")
        self.focus_hist = dados.get("focus_hist") or None
        self.atas = dados.get("atas") or {}
        self.resumos = (resumos or {}).get("atas", {})
        self.des = dados.get("desocupacao") or None
        self.caged = dados.get("caged") or None
        self.cambio = dados.get("cambio") or None
        self.pib = (dados.get("pib") or {}).get("trimestral") or None
        self.ibc = dados.get("ibc") or None
        self.fiscal = dados.get("fiscal") or None
        self.credito = dados.get("credito") or None
        self.industria = dados.get("industria") or None
        self.varejo = dados.get("varejo") or None
        self.externo = dados.get("externo") or None
        self.balanca = dados.get("balanca") or None
        self.bf = bf_prepara(bf) if bf else None
        self.mun = mun_prepara(mun) if mun else None
        self.pop_br = (sum(v for v in (mun.get("pop") or {}).values() if isinstance(v, (int, float))), mun.get("pop_ano")) if mun else (0, None)
        self.csvs = {}  # slug -> dados de cada gráfico (viram os arquivos /dados/<slug>.csv)

    # Atas, emprego ----------------------------------------------------------
    def ata_pdf(self, n: int):
        return (self.resumos.get(str(n)) or {}).get("pdf") or (self.atas.get(str(n)) or {}).get("pdf")

    @property
    def tem_emprego(self) -> bool:
        return bool(self.des and "1" in (self.des.get("trimestral") or {}) and self.des.get("movel"))

    @property
    def tem_cambio(self) -> bool:
        return bool(self.cambio and len(self.cambio.get("diario") or []) > 30)

    @property
    def tem_pib(self) -> bool:
        return bool(self.pib and any(r.get("qoq") is not None for r in self.pib))

    @property
    def tem_ibc(self) -> bool:
        return bool(self.ibc and len(self.ibc.get("sa") or []) >= 14 and len(self.ibc.get("nsa") or []) >= 25)

    @property
    def tem_fiscal(self) -> bool:
        return bool(self.fiscal and all(len(self.fiscal.get(k) or []) >= 14 for k in ("dbgg", "dlsp", "primario", "nominal")))

    @property
    def tem_credito(self) -> bool:
        return bool(self.credito and all(len(self.credito.get(k) or []) >= 14 for k in CRED_CHAVES))

    def cred_stats(self) -> dict:
        """Última leitura de cada série de crédito e a diferença para 12 meses antes."""
        res = {}
        for chave in CRED_CHAVES:
            serie = [(m, float(v)) for m, v in self.credito[chave]]
            m, v = serie[-1]
            ant = dict(serie).get(mes_antes(m, 12))
            res[chave] = {"mes": m, "v": v, "dif12": v - ant if ant is not None else None, "serie": serie}
        return res

    def ibge_series(self) -> dict:
        """Indicadores mensais do IBGE que chegaram (indústria, varejo, varejo ampliado), cada um com sa, mm, yoy e (se houver) a12."""
        def ok(med):
            return bool(med) and all(len(med.get(k) or []) >= 14 for k in ("sa", "mm", "yoy"))
        v = self.varejo or {}
        cand = [("ind", "Produção industrial", "A produção industrial", "Indústria", F_PIM, self.industria),
                ("var", "Vendas no varejo", "O volume de vendas do varejo", "Varejo", F_PMC, v.get("restrito")),
                ("amp", "Varejo ampliado", "O volume de vendas do varejo ampliado", "Varejo ampliado", F_PMC_AMP, v.get("ampliado"))]
        return {k: {"nome": nome, "sujeito": suj, "curto": curto, "fonte": fonte, "med": med} for k, nome, suj, curto, fonte, med in cand if ok(med)}

    @property
    def tem_ibge(self) -> bool:
        return bool(self.ibge_series())

    @staticmethod
    def ibge_ult(med) -> dict:
        """Última leitura de um indicador do IBGE: mês, índice com ajuste sazonal e as variações desse mês."""
        mm, yoy, a12 = (dict((m, float(x)) for m, x in med.get(k) or []) for k in ("mm", "yoy", "a12"))
        m = max(mm)
        sa = dict((k, float(x)) for k, x in med["sa"])
        return {"mes": m, "sa": sa.get(m), "mm": mm[m], "yoy": yoy.get(m), "a12": a12.get(m)}

    def fis(self, chave: str) -> list:
        return [(m, float(v)) for m, v in self.fiscal[chave]]

    def fis_stats(self) -> dict:
        """Última leitura de cada série fiscal e a diferença para 12 meses antes (em p.p. do PIB)."""
        out = {}
        for chave in ("dbgg", "dlsp"):
            out[chave] = self.fis(chave)
        for chave in ("primario", "nominal"):
            out[chave] = self.fis_resultado(chave)
        res = {}
        for chave, serie in out.items():
            d = dict(serie)
            m, v = serie[-1]
            ant = d.get(mes_antes(m, 12))
            res[chave] = {"mes": m, "v": v, "dif12": v - ant if ant is not None else None, "serie": serie}
        return res

    def fis_reais(self) -> dict | None:
        """A conta em reais por trás do % do PIB (R$ trilhões), no último mês com dívida bruta e PIB de 12 meses.
        Juros em 12 meses = (nominal - primário), em % do PIB, vezes o PIB de 12 meses do mesmo mês."""
        r = (self.fiscal or {}).get("reais") or {}
        if not r.get("dbgg") or not r.get("pib12"):
            return None
        pib, dbgg, dlsp = dict(r["pib12"]), dict(r["dbgg"]), dict(r.get("dlsp") or [])
        m = max(set(dbgg) & set(pib), default=None)
        if not m:
            return None
        nom, pri = dict(self.fis("nominal")), dict(self.fis("primario"))
        juros = (nom[m] - pri[m]) / 100 * pib[m] if m in nom and m in pri else None
        pop, pop_ano = self.pop_br
        return {"mes": m, "dbgg": dbgg[m] / 1e6, "pib": pib[m] / 1e6, "rel": dbgg[m] / pib[m] * 100,
                "dlsp": dlsp[m] / 1e6 if m in dlsp else None, "juros": juros / 1e6 if juros is not None else None,
                "juros_pct": (nom[m] - pri[m]) if juros is not None else None,
                "hab": dbgg[m] * 1e6 / pop if pop > 150e6 else None, "pop_ano": pop_ano}

    def fis_resultado(self, chave: str) -> list:
        """Resultado fiscal com sinal 'natural': positivo = superávit, negativo = déficit."""
        return [(m, -v if NFSP_POSITIVO_E_DEFICIT else v) for m, v in self.fis(chave)]

    @property
    def tem_atividade(self) -> bool:
        return self.tem_pib or self.tem_ibc

    @property
    def tem_externo(self) -> bool:
        e = self.externo
        return bool(e and e.get("reservas_ultima") and all(len(e.get(k) or []) >= 14 for k in ("ca_mensal", "ca_12m", "ca_pib", "reservas")))

    @property
    def tem_balanca(self) -> bool:
        b = self.balanca
        return bool(b and len(b.get("export") or []) >= 14 and len(b.get("import") or []) >= 14)

    @property
    def tem_bf(self) -> bool:
        return bool(self.bf)

    @property
    def fontes_txt(self) -> str:
        """Lista de fontes dos rodapés: o Bolsa Família vem do MDS, da CGU (Portal da Transparência) ou dos dois."""
        tipo = self.bf["tipo_fonte"] if self.bf else "mds"
        return {"portal": "Banco Central, IBGE, MDIC e CGU", "misto": "Banco Central, IBGE, MDIC, MDS e CGU"}.get(tipo, "Banco Central, IBGE, MDIC e MDS")

    @property
    def tem_mun(self) -> bool:
        return bool(self.mun)

    def ext_stats(self) -> dict:
        """Última leitura do setor externo: reservas (US$ bi), conta corrente em 12 meses (US$ bi e % do PIB), investimento direto em 12 meses e balança comercial."""
        e = self.externo

        def serie(k):
            return [(m, float(v)) for m, v in e[k]]

        def ult(s, escala=1.0):
            m, v = s[-1]
            ant = dict(s).get(mes_antes(m, 12))
            return {"mes": m, "v": v / escala, "dif12": (v - ant) / escala if ant is not None else None, "serie": [(a, b / escala) for a, b in s]}

        def soma12(d, m):
            ms = [mes_antes(m, k) for k in range(12)]
            return sum(d[x] for x in ms) / 1000.0 if all(x in d for x in ms) else None

        res_s = serie("reservas")
        data_iso, res_v = e["reservas_ultima"]
        m_res = data_iso[:7]
        ant = dict(res_s).get(mes_antes(m_res, 12))
        res = {"v": float(res_v) / 1000.0, "data": dt.date.fromisoformat(data_iso), "mes": m_res,
               "dif12": (float(res_v) - ant) / 1000.0 if ant is not None else None, "serie": [(m, v / 1000.0) for m, v in res_s]}
        ca12 = ult(serie("ca_12m"), 1000.0)
        pib = ult(serie("ca_pib"))
        idp = dict(serie("idp_mensal")) if e.get("idp_mensal") else {}
        idp12 = None
        if idp:
            m = max(idp)
            v = soma12(idp, m)
            if v is not None:
                a = soma12(idp, mes_antes(m, 12))
                idp12 = {"mes": m, "v": v, "dif12": v - a if a is not None else None}
        ac = dict(serie("acoes_mensal")) if e.get("acoes_mensal") else {}
        acoes, idp_acoes = None, []
        if len(ac) >= 24:
            m = max(ac)
            v = soma12(ac, m)
            if v is not None:
                a = soma12(ac, mes_antes(m, 12))
                ano = [x for x in ac if x[:4] == m[:4]]
                acoes = {"mes": m, "v": v, "dif12": v - a if a is not None else None, "mes_v": ac[m] / 1000.0, "ano": sum(ac[x] for x in ano) / 1000.0, "ano_n": len(ano),
                         "mensal": [(x, ac[x] / 1000.0) for x in sorted(ac)]}
                for x in sorted(ac)[-60:]:
                    i, s12 = soma12(idp, x) if idp else None, soma12(ac, x)
                    if i is not None and s12 is not None:
                        idp_acoes.append((x, i, s12))
        ca_idp = []
        for m, v in ca12["serie"][-60:]:
            i = soma12(idp, m) if idp else None
            if i is not None:
                ca_idp.append((m, v, i))
        out = {"res": res, "ca12": ca12, "pib": pib, "idp12": idp12, "ca_idp": ca_idp, "acoes": acoes, "idp_acoes": idp_acoes, "ca_mensal": [(m, v / 1000.0) for m, v in serie("ca_mensal")], "bal": None}
        if self.tem_balanca:
            ex, im = dict(self.balanca["export"]), dict(self.balanca["import"])
            ms = sorted(set(ex) & set(im))
            ex, im = {m: float(ex[m]) for m in ms}, {m: float(im[m]) for m in ms}
            s12 = []
            for m in ms:
                a, b = soma12(ex, m), soma12(im, m)
                if a is not None and b is not None:
                    s12.append((m, a, b, a - b))
            if s12:
                m = s12[-1][0]
                d12 = {k: (x, y, z) for k, x, y, z in s12}
                ant12 = d12.get(mes_antes(m, 12))
                mensal = [(k, ex[k] / 1000.0, im[k] / 1000.0, (ex[k] - im[k]) / 1000.0) for k in ms]
                dm = {k: sd for k, _, _, sd in mensal}
                out["bal"] = {"mes": m, "sal12": s12[-1][3], "exp12": s12[-1][1], "imp12": s12[-1][2],
                              "dif12": s12[-1][3] - ant12[2] if ant12 else None,
                              "exp12_ant": ant12[0] if ant12 else None, "imp12_ant": ant12[1] if ant12 else None,
                              "saldo": dm[m], "saldo_ant": dm.get(mes_antes(m, 12)), "serie12": s12, "mensal": mensal}
        return out

    @staticmethod
    def _composicao(c):
        """Composição do IPCA. Impacto mensal de uma categoria = peso x variação / 100 (p.p.). A contribuição em 12 meses encadeia os meses:
        o impacto de cada mês vale mais ou menos conforme o índice acumulado até o mês anterior, e a soma dos grupos reproduz o IPCA em 12 meses."""
        if not c:
            return None
        try:
            meses = list(c["meses"])
            geral = [float(v) for v in c["geral"]["v"]]
            if len(meses) != 12 or len(geral) != 12 or len(c["grupos"]) < 8:
                return None
            fator, idx = [], 1.0
            for v in geral:
                fator.append(idx)
                idx *= 1 + v / 100
            grupos = []
            for g in c["grupos"]:
                v, w = [float(x) for x in g["v"]], [float(x) for x in g["w"]]
                imp = [a * b / 100 for a, b in zip(v, w)]
                grupos.append({"cod": g["cod"], "nome": g["nome"], "v": v, "w": w, "imp": imp, "acum12": g.get("acum12"),
                               "c12": sum(i * f for i, f in zip(imp, fator))})
            nome_grupo = {g["cod"]: g["nome"] for g in grupos}
            subs = [{"cod": s["cod"], "nome": s["nome"], "grupo": nome_grupo.get(s["grupo"], ""), "v": float(s["v"]), "w": float(s["w"]),
                     "imp": float(s["w"]) * float(s["v"]) / 100, "acum12": s.get("acum12")} for s in c.get("subitens", [])]
        except (KeyError, TypeError, ValueError):
            return None
        return {"mes": c["mes"], "meses": meses, "geral": geral, "acum12": c["geral"].get("acum12"), "ipca12_calc": (idx - 1) * 100,
                "grupos": grupos, "subs": subs}

    def nav(self) -> list:
        # Início, Resumos e Sumário primeiro (o Sumário explica cada aba); depois o que o público mais procura no dia a dia
        # (sua cidade, inflação, juros, dólar, emprego); por fim os temas de analista. No celular só cabem 4 ou 5 itens na tela.
        itens = [("/", "Início"), ("/resumo/", "Resumos"), ("/sumario/", "Sumário")]
        if self.tem_mun:
            itens.append(("/municipios/", "Sua cidade"))
        itens += [("/inflacao/", "Inflação"), ("/juros/", "Selic e Copom")]
        if getattr(self, "juros", None):
            itens.append(("/juros-dos-bancos/", "Juros dos bancos"))
        if self.tem_cambio:
            itens.append(("/cambio/", "Dólar"))
        if self.tem_bf:
            itens.append(("/bolsa-familia/", "Bolsa Família"))
        if self.tem_emprego:
            itens.append(("/emprego/", "Emprego"))
        if getattr(self, "sal", None):
            itens.append(("/salarios/", "Salários"))
        itens.append(("/calculadora/", "Calculadoras"))
        if self.tem_atividade:
            itens.append(("/atividade/", "PIB"))
        if self.tem_ibge:
            itens.append(("/industria-e-varejo/", "Indústria e varejo"))
        if self.tem_credito:
            itens.append(("/credito/", "Crédito"))
        if self.tem_externo:
            itens.append(("/setor-externo/", "Setor externo"))
        if self.tem_fiscal:
            itens.append(("/contas-publicas/", "Contas públicas"))
        if getattr(self, "paises", None):
            itens.append((PAISES_URL, "Países"))
        return itens + [("/sobre/", "Como funciona")]

    # Câmbio ---------------------------------------------------------------
    def cambio_stats(self) -> dict:
        d = [(dt.date.fromisoformat(a), float(v)) for a, v in self.cambio["diario"]]
        mensal = {m: (med, fim) for m, med, fim in self.cambio.get("mensal", [])}
        data, ult = d[-1]

        def ate(dia):
            vs = [v for x, v in d if x <= dia]
            return vs[-1] if vs else None

        def var(ref):
            return (ult / ref - 1) * 100 if ref else None

        fim_mes_ant = ate(data.replace(day=1) - dt.timedelta(days=1))
        fim_ano_ant = (mensal.get(f"{data.year - 1}-12") or (None, None))[1]
        ult12 = [(x, v) for x, v in d if x > data - dt.timedelta(days=365)]
        linhas = []
        for k in range(len(d) - 1, max(len(d) - 11, 0), -1):
            linhas.append((d[k][0], d[k][1], var_pct(d[k][1], d[k - 1][1])))
        return {"data": data, "ult": ult, "dia": var(d[-2][1]) if len(d) > 1 else None, "mes": var(fim_mes_ant), "ano": var(fim_ano_ant),
                "a12": var(ate(data - dt.timedelta(days=365))), "min12": min(v for _, v in ult12), "max12": max(v for _, v in ult12),
                "serie12": ult12, "linhas": linhas, "mensal": [(m, med) for m, med, _ in self.cambio.get("mensal", [])]}

    # Atividade ------------------------------------------------------------
    def pib_ref(self):
        return next((r for r in reversed(self.pib) if r.get("qoq") is not None), None)

    def ibc_stats(self) -> dict:
        sa = [(m, float(v)) for m, v in self.ibc["sa"]]
        nsa = [(m, float(v)) for m, v in self.ibc["nsa"]]
        linhas = [(sa[k][0], sa[k][1], var_pct(sa[k][1], sa[k - 1][1])) for k in range(len(sa) - 1, max(len(sa) - 13, 0), -1)]
        return {"mes": sa[-1][0], "mm": var_pct(sa[-1][1], sa[-2][1]), "mes_nsa": nsa[-1][0], "yoy": var_pct(nsa[-1][1], nsa[-13][1]),
                "a12": var_pct(sum(v for _, v in nsa[-12:]), sum(v for _, v in nsa[-24:-12])), "sa": sa, "linhas": linhas}

    def uf_lista(self) -> list:
        """UFs com a taxa do último trimestre, ordenadas da maior para a menor taxa de desocupação."""
        if not self.tem_emprego:
            return []
        tri = self.des["trimestral"]
        ult = max(c for c, _, _ in tri["1"]["serie"])
        out = []
        for cod, t in tri.items():
            if cod not in UFS:
                continue
            serie = {c: v for c, _, v in t["serie"]}
            if ult not in serie:
                continue
            ant = sorted(serie)[sorted(serie).index(ult) - 1] if sorted(serie).index(ult) > 0 else None
            ano = f"{int(ult[:4]) - 1}{ult[4:]}"
            slug, nome, sigla = UFS[cod]
            out.append({"cod": cod, "slug": slug, "nome": nome, "sigla": sigla, "serie": serie, "ult": ult, "taxa": serie[ult],
                        "dif_tri": serie[ult] - serie[ant] if ant else None, "dif_ano": serie[ult] - serie[ano] if ano in serie else None})
        return sorted(out, key=lambda u: -u["taxa"])

    def caged_serie(self) -> list:
        return [(m, float(v)) for m, v in (self.caged or {}).get("saldo", [])]

    # Selic -------------------------------------------------------------
    def selic_em(self, dia: dt.date) -> float:
        v = self.mud[0][1]
        for d, x in self.mud:
            if d <= dia:
                v = x
        return v

    @property
    def selic(self) -> float:
        return self.mud[-1][1]

    @property
    def selic_desde(self) -> dt.date:
        return self.mud[-1][0]

    def decisoes(self) -> list:
        out = []
        for r in self.reunioes:
            if r["fim"] + dt.timedelta(days=3) > self.hoje:
                continue
            antes, depois = self.selic_em(r["fim"] - dt.timedelta(days=1)), self.selic_em(r["fim"] + dt.timedelta(days=3))
            out.append({**r, "antes": antes, "depois": depois, "delta": round(depois - antes, 4)})
        return out[::-1]  # mais recentes primeiro

    def proxima(self):
        return next((r for r in self.reunioes if r["fim"] >= self.hoje), None)

    # IPCA --------------------------------------------------------------
    def meses_ipca(self, n: int) -> list:
        return sorted(self.ipca_12)[-n:]

    def ytd(self, mensal: dict, ref: str):
        ms = [m for m in sorted(mensal) if m[:4] == ref[:4] and m <= ref]
        if not ms or ms[0][5:] != "01":
            return None
        f = 1.0
        for m in ms:
            f *= 1 + mensal[m] / 100
        return (f - 1) * 100

    def ranking(self) -> list:
        if not self.ref_areas:
            return []
        lst = [a for a in self.areas.values() if self.ref_areas in a["acum12"]]
        return sorted(lst, key=lambda a: -a["acum12"][self.ref_areas])


# ------------------------------------------------------------------ peças de HTML
def chg(v, d=2, un=" p.p.", sufixo="") -> str:
    k = "up" if v > 0 else "down" if v < 0 else "flat"
    seta = "▲" if v > 0 else "▼" if v < 0 else "●"
    return f'<span class="chg {k}">{seta} {nf(abs(v), d)}{un}{sufixo}</span>'


def tile(rotulo, valor, unidade="", extra="", cor="a", href=None) -> str:
    u = f"<small> {unidade}</small>" if unidade else ""
    corpo = f'<span class="lbl">{rotulo}</span><span class="val">{valor}{u}</span>{extra}'
    if href:
        return f'<a class="tile {cor}" href="{href}">{corpo}</a>'
    return f'<div class="tile {cor}">{corpo}</div>'


def card(inner: str, extra_cls="") -> str:
    return f'<div class="card {extra_cls}">{inner}</div>'


def cab(titulo: str, direita: str = "") -> str:
    return f'<div class="row-head"><h2>{titulo}</h2>{direita}</div>'


def tabela(cabs, linhas, alinh) -> str:
    th = "".join(f'<th class="{"r" if a == "r" else ""}">{h}</th>' for h, a in zip(cabs, alinh))
    trs = "".join("<tr>" + "".join(f'<td class="{"r" if a == "r" else ""}">{c}</td>' for c, a in zip(l, alinh)) + "</tr>" for l in linhas)
    return f'<div class="scroll"><table><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table></div>'


def hbarras(linhas, unidade="") -> str:
    """linhas: (rótulo html, valor, valor formatado, meta html). A unidade vem escrita acima das barras, como nos gráficos."""
    mx = max((abs(v) for _, v, _, _ in linhas), default=1) or 1
    out = []
    for rot, v, fmt, meta in linhas:
        w = max(2, int(abs(v) / mx * 100))
        m = f'<span class="meta">{meta}</span>' if meta else ""
        out.append(f'<div class="hbar"><span class="t">{rot}</span><span class="v">{fmt}</span>'
                   f'<span class="track"><span style="width:{w}%;background:var(--eco)"></span></span>{m}</div>')
    legenda = f'<div class="ul">{esc(unidade)}</div>' if unidade else ""
    return f'<div class="hbars">{legenda}{"".join(out)}</div>'


def dbarras(linhas, unidade="") -> str:
    """Barras horizontais que aceitam valores negativos (partem de uma linha de zero). linhas: (rótulo html, valor, valor formatado, meta html)."""
    vals = [v for _, v, _, _ in linhas]
    lo, hi = min(0, min(vals, default=0)), max(0, max(vals, default=0))
    span = (hi - lo) or 1
    pos = lambda v: (v - lo) / span * 100
    out = []
    for rot, v, fmt, meta in linhas:
        esq, larg = pos(min(v, 0)), max(1.2, abs(v) / span * 100)
        cor = "var(--eco2)" if v < 0 else "var(--eco)"
        m = f'<span class="meta">{meta}</span>' if meta else ""
        out.append(f'<div class="hbar"><span class="t">{rot}</span><span class="v">{fmt}</span>'
                   f'<span class="track div"><span class="zero" style="left:{pos(0):.2f}%"></span><span style="left:{esq:.2f}%;width:{larg:.2f}%;background:{cor}"></span></span>{m}</div>')
    legenda = f'<div class="ul">{esc(unidade)}</div>' if unidade else ""
    return f'<div class="hbars">{legenda}{"".join(out)}</div>'


def lista_links(itens) -> str:
    return '<ul class="list">' + "".join(f'<li><a href="{h}"><span>{t}</span><span>{d}</span></a></li>' for h, t, d in itens) + "</ul>"


# ------------------------------------------------------------------ gráficos SVG (estáticos)
W, H, PL, PR, PT, PB = 640, 240, 58, 16, 42, 34


def _eixo(vals, zero=False, margem=0.12):
    """Escala 'redonda' para o eixo vertical: devolve (mínimo, máximo, marcas, casas decimais)."""
    mn, mx = min(vals), max(vals)
    if zero:
        mn, mx = min(mn, 0), max(mx, 0)
    pad = (mx - mn) * margem or 1
    mn, mx = (mn if zero and mn == 0 else mn - pad), mx + pad
    bruto = (mx - mn) / 3
    mag = 10 ** math.floor(math.log10(bruto))
    passo = next(m * mag for m in (1, 2, 2.5, 5, 10) if bruto <= m * mag)
    lo, hi = math.floor(mn / passo) * passo, math.ceil(mx / passo) * passo
    marcas = [round(lo + i * passo, 6) for i in range(int(round((hi - lo) / passo)) + 1)]
    d = 0 if abs(passo - round(passo)) < 1e-9 else 1 if abs(passo * 10 - round(passo * 10)) < 1e-9 else 2
    return lo, hi, marcas, d


def _rotulo_y(texto: str) -> str:
    """Unidade do eixo vertical, escrita no alto à esquerda (horizontal, para ler sem inclinar a cabeça)."""
    return f'<text class="yl" x="4" y="21" text-anchor="start">{esc(texto)}</text>' if texto else ""


def _grade(lo, hi, marcas, d) -> str:
    y = lambda v: PT + (H - PT - PB) * (1 - (v - lo) / (hi - lo))
    g = ""
    for t in marcas:
        cor = "var(--muted)" if abs(t) < 1e-9 and lo < 0 else "var(--line)"   # o zero fica mais marcado quando há valores negativos
        g += (f'<line x1="{PL}" x2="{W - PR}" y1="{y(t):.1f}" y2="{y(t):.1f}" style="stroke:{cor}"/>'
              f'<text x="{PL - 6}" y="{y(t) + 4:.1f}" text-anchor="end">{nf(t, d)}</text>')
    return g


def _rotulos_x(rotulos, x) -> str:
    n = len(rotulos)
    passo = math.ceil(n / 5)
    pos = [k for k in range(0, n, passo) if (n - 1 - k) >= passo] + [n - 1]
    g = ""
    for k in pos:
        ancora = "start" if k == 0 else "end" if k == n - 1 else "middle"
        g += f'<text x="{x(k):.1f}" y="{H - 8}" text-anchor="{ancora}">{rotulos[k]}</text>'
    return g


class Svg(str):
    """SVG de reserva (o que aparece sem JavaScript) com os dados que o desenhista interativo usa (familia-graficos.js)."""
    fam = None


def svg_linhas(series, rotulos, aria, zero=False, unidade="") -> str:
    """series: lista de dicts {vals, cor ('a'|'b'|'m'), tracejada}; todas com o mesmo tamanho que rotulos."""
    lo, hi, marcas, d = _eixo([v for s in series for v in s["vals"]], zero=zero)
    n = len(rotulos)
    x = lambda i: PL + (W - PL - PR) * (i / (n - 1) if n > 1 else 0.5)
    y = lambda v: PT + (H - PT - PB) * (1 - (v - lo) / (hi - lo))
    g = _rotulo_y(unidade) + _grade(lo, hi, marcas, d) + _rotulos_x(rotulos, x)
    cores = {"a": "var(--eco)", "b": "var(--eco2)", "m": "var(--muted)"}
    for s in series:
        c = cores[s.get("cor", "a")]
        tr = "".join(("L" if k else "M") + f"{x(k):.1f} {y(v):.1f}" for k, v in enumerate(s["vals"]))
        dash = ' stroke-dasharray="5 4"' if s.get("tracejada") else ""
        if len(series) == 1:
            g += f'<path d="{tr}L{x(n - 1):.1f} {H - PB}L{x(0):.1f} {H - PB}Z" style="fill:{c}" opacity=".12"/>'
        g += f'<path d="{tr}" fill="none" style="stroke:{c}" stroke-width="2.5" stroke-linejoin="round"{dash}/>'
        g += f'<circle cx="{x(n - 1):.1f}" cy="{y(s["vals"][-1]):.1f}" r="4.5" style="fill:{c}"/>'
    out = Svg(f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{esc(aria)}">{g}</svg>')
    out.fam = {"t": "l", "z": bool(zero), "u": unidade, "a": aria, "rot": list(rotulos),
               "s": [{"v": list(s["vals"]), "c": cores[s.get("cor", "a")], "d": 1 if s.get("tracejada") else 0} for s in series]}
    return out


def svg_degraus(pontos, ate: dt.date, aria, unidade="") -> str:
    """Gráfico em degraus no tempo. pontos: [(data, valor)] ordenados, o valor vale até o próximo ponto."""
    lo, hi, marcas, d = _eixo([v for _, v in pontos], zero=True)
    t0, t1 = pontos[0][0].toordinal(), ate.toordinal()
    x = lambda dia: PL + (W - PL - PR) * (dia.toordinal() - t0) / max(1, t1 - t0)
    y = lambda v: PT + (H - PT - PB) * (1 - (v - lo) / (hi - lo))
    g = _rotulo_y(unidade) + _grade(lo, hi, marcas, d)
    anos = list(range(pontos[0][0].year + 1, ate.year + 1))
    passo = 2 if len(anos) > 5 else 1
    for ano in anos[::passo]:
        g += f'<text x="{x(dt.date(ano, 1, 1)):.1f}" y="{H - 8}" text-anchor="middle">{ano}</text>'
    tr = f"M{x(pontos[0][0]):.1f} {y(pontos[0][1]):.1f}"
    for k in range(1, len(pontos)):
        tr += f"L{x(pontos[k][0]):.1f} {y(pontos[k - 1][1]):.1f}L{x(pontos[k][0]):.1f} {y(pontos[k][1]):.1f}"
    tr += f"L{x(ate):.1f} {y(pontos[-1][1]):.1f}"
    g += (f'<path d="{tr}L{x(ate):.1f} {H - PB}L{x(pontos[0][0]):.1f} {H - PB}Z" style="fill:var(--eco)" opacity=".12"/>'
          f'<path d="{tr}" fill="none" style="stroke:var(--eco)" stroke-width="2.5" stroke-linejoin="round"/>'
          f'<circle cx="{x(ate):.1f}" cy="{y(pontos[-1][1]):.1f}" r="4.5" style="fill:var(--eco)"/>')
    out = Svg(f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{esc(aria)}">{g}</svg>')
    out.fam = {"t": "d", "z": True, "u": unidade, "a": aria, "p": [d.isoformat() for d, _ in pontos], "ate": ate.isoformat(),
               "s": [{"v": [v for _, v in pontos], "c": "var(--eco)"}]}
    return out


def svg_barras(vals, rotulos, aria, unidade="") -> str:
    lo, hi, marcas, d = _eixo(vals, zero=True, margem=0.08)
    y = lambda v: PT + (H - PT - PB) * (1 - (v - lo) / (hi - lo))
    n = len(vals)
    bw = (W - PL - PR) / n
    x = lambda k: PL + bw * k + bw / 2
    g = _rotulo_y(unidade) + _grade(lo, hi, marcas, d) + _rotulos_x(rotulos, x)
    for k, v in enumerate(vals):
        y0, y1 = y(max(v, 0)), y(min(v, 0))
        cor = "var(--eco2)" if v < 0 else "var(--eco)"
        g += f'<rect x="{PL + bw * k + bw * 0.15:.1f}" y="{y0:.1f}" width="{bw * 0.7:.1f}" height="{max(1.0, y1 - y0):.1f}" rx="2" style="fill:{cor}"/>'
    out = Svg(f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{esc(aria)}">{g}</svg>')
    out.fam = {"t": "b", "z": True, "u": unidade, "a": aria, "rot": list(rotulos),
               "s": [{"v": list(vals), "c": "var(--eco)", "cn": "var(--eco2)"}]}
    return out


# ------------------------------------------------------------------ cartão de gráfico: fonte, data, dados e CSV
def chave_tri(cod: str) -> str:
    return f"{cod[:4]}-T{int(cod[4:])}"


def rot_periodo(p) -> str:
    p = str(p)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p):
        return f"{p[8:]}/{p[5:7]}/{p[:4]}"
    if re.fullmatch(r"\d{4}-\d{2}", p):
        return mes_curto(p)
    if re.fullmatch(r"\d{4}-T[1-4]", p):
        return f"{p[6]}º tri/{p[:4]}"
    return p


def csv_texto(cabecalho, linhas) -> str:
    """CSV para abrir direto no Excel em português: ponto e vírgula, vírgula decimal, UTF-8 com BOM."""
    def cel(v):
        if v is None:
            return ""
        if isinstance(v, float):
            return f"{v:.6f}".rstrip("0").rstrip(".").replace(".", ",")
        v = str(v)
        return '"' + v.replace('"', '""') + '"' if any(c in v for c in ';"\r\n') else v
    return "\ufeff" + "\r\n".join([";".join(cel(c) for c in cabecalho)] + [";".join(cel(c) for c in l) for l in linhas]) + "\r\n"



def fam_gr(fam, svg, cabecalho, linhas, casas) -> str:
    """Contêiner do gráfico interativo: os dados vão no atributo e o SVG de reserva fica dentro (sem JavaScript continua valendo)."""
    s = fam["s"]
    n = len(s[0]["v"])
    cfg = {"t": fam["t"], "d": casas, "a": fam["a"], "lg": 1 if len(s) > 1 else 0}
    if fam.get("u"):
        cfg["u"] = fam["u"]
        if fam["u"].lstrip().startswith("%"):
            cfg["suf"] = "%"
    if fam.get("z"):
        cfg["z"] = 1
    if fam["t"] == "d":
        cfg["p"], cfg["ate"] = fam["p"], fam["ate"]
    else:
        per = [str(l[0]) for l in linhas] if len(linhas) == n else []
        cfg["p"] = per if per else list(fam["rot"])
    nomes = [html.unescape(c) for c in cabecalho[1:1 + len(s)]] if len(cabecalho) >= len(s) + 1 else []
    cfg["s"] = [{**{k: v for k, v in x.items() if v not in (0, None)}, "n": nomes[i] if nomes else f"Série {i + 1}"} for i, x in enumerate(s)]
    dados = html.escape(json.dumps(cfg, ensure_ascii=False, separators=(",", ":")), quote=True)
    return f'<div class="fam-gr" data-fam-gr="{dados}"><div class="chart">{svg}</div></div>'


def grafico(B, slug, titulo, fonte, svg, cabecalho, linhas, grupo, nota="", legenda="", ultimo="", casas=2, csv_linhas=None, csv_cab=None, csv_href=None, csv_rotulo="Baixar CSV") -> str:
    """Cartão de gráfico: título, gráfico (clicável: abre a tabela de dados), rodapé com fonte, último dado e data de atualização,
    link para o CSV e a tabela dos números. A primeira coluna é o período (texto); as demais, valores."""
    if not csv_href:   # com csv_href o gráfico aponta para um arquivo que já existe (painel com vários municípios) e não cria um CSV próprio
        B.csvs[slug] = {"titulo": html.unescape(re.sub(r"<[^>]+>", "", titulo)), "fonte": fonte, "ultimo": ultimo, "grupo": grupo,
                        "cab": [html.unescape(c) for c in (csv_cab or cabecalho)], "linhas": csv_linhas if csv_linhas is not None else linhas}

    def fmt(v):
        if v is None:
            return "–"
        if isinstance(v, (int, float)):
            return nf(v, casas)
        return esc(rot_periodo(v))

    tab = tabela([esc(c) for c in cabecalho], [[fmt(c) for c in l] for l in linhas[::-1]], ["l"] + ["r"] * (len(cabecalho) - 1))
    atual = data_br(dt.datetime.fromisoformat(B.d["gerado_em"]).date())
    ult = f" Último dado: {esc(ultimo)}." if ultimo else ""
    fam = getattr(svg, "fam", None)
    graf = (fam_gr(fam, svg, cabecalho, linhas, casas) if fam else
            f'<div class="chart" data-abre="d-{slug}" role="button" tabindex="0" title="Clique para ver os dados">{svg}</div>')
    return card(cab(titulo) +
                graf +
                legenda + nota +
                f'<div class="gfoot"><span class="src">Fonte: {esc(fonte)}.{ult} Atualizado em {atual}.</span>'
                f'<a class="csv" href="{csv_href or f"/dados/{slug}.csv"}" download>{esc(csv_rotulo)}</a></div>'
                f'<details class="dados" id="d-{slug}"><summary>Ver os dados do gráfico ({len(linhas)} linhas)</summary>{tab}</details>')


def pg_dados(B: Base) -> str:
    ordem = ["Atividade", "Indústria e varejo", "Emprego", "Emprego por estado", "Bolsa Família", "Bolsa Família por estado", "Inflação", "Inflação por área", "Juros e Copom", "Crédito", "Câmbio", "Setor externo", "Contas públicas", "Municípios"]
    grupos = {}
    for slug, c in B.csvs.items():
        grupos.setdefault(c["grupo"], []).append((slug, c))
    blocos = []
    for g in sorted(grupos, key=lambda x: ordem.index(x) if x in ordem else 99):
        itens = "".join(f'<li><a href="/dados/{slug}.csv" download>{esc(c["titulo"])}</a>'
                        f'<span class="small"> · {esc(c["fonte"])}{" · último dado: " + esc(c["ultimo"]) if c["ultimo"] else ""}</span></li>'
                        for slug, c in sorted(grupos[g], key=lambda x: x[1]["titulo"]))
        if " por " in g:
            blocos.append(card(f'<details><summary><strong>{esc(g)}</strong> ({len(grupos[g])} arquivos)</summary><ul class="plain">{itens}</ul></details>'))
        else:
            blocos.append(card(f'<h2>{esc(g)}</h2><ul class="plain">{itens}</ul>'))
    atual = data_br(dt.datetime.fromisoformat(B.d["gerado_em"]).date())
    hero = card('<span class="eyebrow">Dados abertos</span><h1>Baixe os números dos gráficos em CSV</h1>'
                '<p class="lede">Cada gráfico do portal tem um arquivo CSV com a série completa. Os arquivos abrem direto no Excel em português '
                '(separador ponto e vírgula, vírgula decimal, acentos corretos) e se atualizam sozinhos junto com o site.</p>')
    citar = card("<h2>Como citar</h2>"
                 "<p>Os números são públicos e vêm das fontes oficiais indicadas em cada gráfico e em cada arquivo. Ao publicar, cite a fonte original e este portal, por exemplo:</p>"
                 f'<p><em>Fonte: Banco Central do Brasil, via Economia em Números (economiaemnumeros.com.br), dados atualizados em {atual}.</em></p>'
                 '<p class="small">Cada arquivo traz a série completa disponível no portal; o período mais curto mostrado no gráfico é só um recorte para leitura.</p>')
    return pagina(B, "/dados/", "Dados em CSV: baixe as séries de juros, inflação, emprego, atividade, crédito, câmbio, setor externo, contas públicas e Bolsa Família",
                  "Arquivos CSV com os números de cada gráfico do Economia em Números: Selic, IPCA, desemprego, PIB, produção industrial, varejo, crédito, dólar, contas externas, dívida pública e Bolsa Família, com fonte e data.",
                  f"{hero}{''.join(blocos)}{citar}", "", [(None, "Dados em CSV")])


# ------------------------------------------------------------------ imagem de prévia
def desenhar_og(B, destino: Path) -> bool:
    """Imagem 1200x630 usada na prévia do link (WhatsApp, Instagram, X, LinkedIn).
    Com B, mostra Selic e IPCA em 12 meses do último dado; sem B, só a marca."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return False
    fontes = SITE / "fontes"

    def f(bold, n):
        return ImageFont.truetype(str(fontes / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")), n)
    ACC, ACC2, INK, MUT, BG = (42, 91, 196), (185, 102, 15), (16, 24, 40), (90, 100, 118), (238, 242, 247)
    W, H = 1200, 630
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 14], fill=ACC)
    # marca (mesmas três barras do logo do site)
    d.rounded_rectangle([60, 56, 180, 176], radius=24, fill=(16, 24, 40))
    for x0, y0, cor in ((84, 116, (126, 163, 255)), (110, 90, (126, 163, 255)), (136, 78, (240, 160, 74))):
        d.rounded_rectangle([x0, y0, x0 + 20, 152], radius=4, fill=cor)
    d.text((210, 116), "Economia ", font=f(True, 70), fill=INK, anchor="lm")
    d.text((210 + d.textlength("Economia ", font=f(True, 70)), 116), "em Números", font=f(True, 70), fill=ACC, anchor="lm")
    d.text((62, 232), "Selic, inflação, emprego, câmbio e contas públicas", font=f(False, 38), fill=INK)
    d.text((62, 286), "dados oficiais do Brasil, explicados em português simples", font=f(False, 30), fill=MUT)
    if B is not None:
        selic = B.mud[-1][1]
        ref = B.ref
        cards = (("Selic (meta, ao ano)", f"{nf(selic, 2)}%", ACC),
                 (f"IPCA em 12 meses · {mes_curto(ref)}", f"{nf(B.ipca_12[ref], 2)}%", ACC2))
        x = 62
        for rot, val, cor in cards:
            d.rounded_rectangle([x, 372, x + 520, 534], radius=20, fill=(255, 255, 255))
            d.rectangle([x, 392, x + 8, 514], fill=cor)
            d.text((x + 36, 410), rot, font=f(False, 28), fill=MUT)
            d.text((x + 36, 452), val, font=f(True, 60), fill=INK)
            x += 556
    d.text((62, H - 52), f"{B.fontes_txt} · economiaemnumeros.com.br", font=f(False, 24), fill=MUT, anchor="lm")
    destino.parent.mkdir(parents=True, exist_ok=True)
    im.save(destino, optimize=True)
    return True


# ------------------------------------------------------------------ moldura
def familia_html(atual="Economia em Números") -> str:
    itens = []
    for nome, tema, url, cor in FAMILIA:
        miolo = f'<span class="ponto" style="background:{cor}"></span><span><b>{nome}</b> {tema}</span>'
        itens.append(f'<li>{miolo} <em>você está aqui</em></li>' if nome == atual else f'<li><a href="{url}">{miolo}</a></li>')
    return ('<div class="familia"><p><b>Família em Números</b> · portais independentes que organizam dados públicos do Brasil · <a href="https://x.com/familianumeros" rel="noopener" target="_blank">Siga no X</a> · Instagram: <a href="https://www.instagram.com/familiaemnumeros/" rel="noopener" target="_blank"><b>@familiaemnumeros</b></a> · <a href="https://www.linkedin.com/company/familiaemnumeros/" rel="noopener" target="_blank">Siga no LinkedIn</a> · <a href="https://apoia.se/familiaemnumeros" rel="noopener" target="_blank" data-goatcounter-click="apoio/rodape-economia"><b>Apoie a Família em Números</b></a></p>'
            f'<ul>{"".join(itens)}</ul></div>')


# ---------------------------------------------------------------- Continue explorando (entre os portais)
# Para incluir um novo portal, acrescente uma linha aqui e em FAMILIA.
PORTAIS = {
    "oleo": ("Óleo em Números", "https://oleoemnumeros.com.br", "#17758C"),
    "comex": ("Comex em Números", "https://comexemnumeros.com.br", "#1F85D0"),
    "voo": ("Voo em Números", "https://vooemnumeros.com.br", "#4FB8EE"),
    "economia": ("Economia em Números", BASE, "#D9A514"),
    "imoveis": ("Imóveis em Números", "https://imoveisemnumeros.com.br", "#7A52C7"),
    "investimento": ("Investimento em Números", "https://investimentoemnumeros.com.br", "#3FB37F"),
}
ESTE = "economia"
# páginas do próprio site: caminho -> (título, descrição); só entram se a página existe (ver B.nav())
NO_SITE = {
    "/atividade/": ("PIB e atividade econômica", "O PIB trimestral e o IBC-Br, mês a mês"),
    "/industria-e-varejo/": ("Indústria e varejo", "Produção industrial e vendas do comércio"),
    "/emprego/": ("Emprego e desemprego", "Taxa de desocupação e vagas formais"),
    "/inflacao/": ("Inflação: IPCA", "No Brasil e em 16 áreas do IBGE, com o peso de cada grupo"),
    "/juros/": ("Selic, Copom e Boletim Focus", "Calendário, atas e o que o mercado espera"),
    "/credito/": ("Crédito e inadimplência", "Juros, endividamento e comprometimento da renda das famílias"),
    "/cambio/": ("Dólar", "A cotação, o histórico e as projeções do mercado"),
    "/setor-externo/": ("Setor externo", "Balança comercial, reservas e contas externas"),
    "/contas-publicas/": ("Contas públicas", "Resultado fiscal e dívida do governo"),
    "/municipios/": ("PIB e contas da sua cidade", "População, PIB e de onde vem o dinheiro da prefeitura"),
    "/calculadora/": ("Calculadora do IPCA", "Corrija um valor pela inflação, mês a mês"),
    "/salarios/": ("Salário por profissão", "Quanto paga cada emprego, por estado e cidade"),
}
# assunto da página -> páginas do próprio site e de outros portais que continuam a leitura
CONTINUA = {
    "/": [("investimento", "/", "A bolsa hoje", "Ibovespa, maiores altas e baixas e dividendos das ações"),
          ("comex", "/", "Para onde vai o que o Brasil vende", "Exportações e importações por produto, país e estado"),
          ("oleo", "/royalties/", "Quanto cada cidade recebe de royalties", "Petróleo e gás que viram receita das prefeituras"),
          "/municipios/", "/calculadora/"],
    "/atividade/": ["/industria-e-varejo/", "/emprego/", ("comex", "/produtos/", "O que o Brasil vende ao mundo", "Os produtos mais exportados e importados"), "/setor-externo/"],
    "/industria-e-varejo/": ["/atividade/", ("oleo", "/", "Produção de petróleo e gás", "A indústria extrativa, campo a campo"),
                             ("comex", "/produtos/", "O que o Brasil vende ao mundo", "Os produtos mais exportados e importados"), "/emprego/"],
    "/salarios/": ["/emprego/", "/municipios/", "/inflacao/", "/calculadora/"],
    "/emprego/": [("economia", "/emprego/cidades/", "Cidades que mais criaram empregos", "Saldo de vagas com carteira em cada município, em 12 meses"), "/salarios/", "/atividade/", "/municipios/", ("comex", "/estados/", "Comércio exterior por estado", "O que cada estado vende e compra do exterior"), "/inflacao/"],
    "/inflacao/": [("economia", "/calculadora/reajuste-de-aluguel/", "Reajuste de aluguel", "Quanto sobe o seu aluguel no aniversário do contrato"), "/juros/", "/calculadora/", ("oleo", "/precos/", "Preço da gasolina e do diesel", "Preços nos postos, por estado e município"), "/cambio/"],
    "/juros/": ["/inflacao/", ("investimento", "/fiis/", "Fundos imobiliários", "Rendimentos, DY e P/VP dos FIIs da B3"), "/credito/", ("investimento", "/", "A bolsa hoje", "Ibovespa, maiores altas e baixas e dividendos das ações")],
    "/credito/": ["/juros/", "/inflacao/", "/emprego/", ("voo", "/", "Voos no horário?", "Pontualidade e cancelamentos por companhia e aeroporto")],
    "/cambio/": [("comex", "/exportacao/", "O que o Brasil exporta", "Os produtos que rendem dólares ao país"), ("investimento", "/bdrs/", "BDRs: ações estrangeiras na B3", "Apple, Nvidia, Microsoft e outras, cotadas em reais"), "/setor-externo/", "/juros/"],
    "/setor-externo/": [("comex", "/", "Exportações e importações em detalhe", "Por produto, país, estado e porto, mês a mês"),
                        ("comex", "/paises/", "Para quais países o Brasil vende", "Principais destinos e origens do comércio"), "/cambio/", "/contas-publicas/"],
    "/contas-publicas/": ["/juros/", "/setor-externo/", ("oleo", "/royalties/", "Royalties que viram receita pública", "Quanto estados e municípios recebem do petróleo"), "/municipios/"],
    "/municipios/": [("oleo", "/royalties/", "Royalties de petróleo por cidade", "Quanto cada município recebe da produção de petróleo e gás"),
                     ("comex", "/municipios/", "Comércio exterior por cidade", "O que cada município exporta e importa"),
                     ("voo", "/aeroportos/", "Aeroportos e voos por cidade", "Atrasos e cancelamentos no aeroporto de cada cidade"), "/emprego/"],
    "/calculadora/": [("economia", "/calculadora/", "Calculadora de correção monetária", "Corrija qualquer valor pela inflação, mês a mês"),
                      ("economia", "/calculadora/reajuste-de-aluguel/", "Reajuste de aluguel", "Quanto sobe o seu aluguel no aniversário do contrato"), "/inflacao/", "/juros/", ("comex", "/", "O comércio exterior do Brasil", "Quanto o país exporta e importa, mês a mês"),
                      ("voo", "/", "Voos no horário?", "Pontualidade e cancelamentos por companhia e aeroporto")],
    "/bolsa-familia/": ["/municipios/", "/emprego/", "/inflacao/", ("comex", "/", "O comércio exterior do Brasil", "Quanto o país exporta e importa, mês a mês")],
}


def continue_html(B: Base, caminho: str, extra=None) -> str:
    """Cartões no fim da página. Cada clique é contado no GoatCounter como evento continue/<origem>-<destino>."""
    existentes = {h for h, _ in B.nav()}
    chave = "/" if caminho == "/" else "/" + caminho.strip("/").split("/")[0] + "/"
    base = CONTINUA.get(chave, [])
    if re.fullmatch(r"/municipios/[^/]+/[^/]+/", caminho):
        # ficha de cidade: só links de outros portais que têm página dessa cidade (vêm em `extra`), nunca os índices gerais
        base = ["/municipios/", "/emprego/", "/inflacao/", "/cambio/"]
    itens = list(extra or []) + list(base)
    cartoes, vistos = [], {caminho}
    for it in itens:
        if isinstance(it, str):
            if it not in existentes or it not in NO_SITE:
                continue
            portal, cam, titulo, desc = ESTE, it, *NO_SITE[it]
        else:
            portal, cam, titulo, desc = it
        nome, base, cor = PORTAIS[portal]
        href = cam if portal == ESTE else base + cam
        if href in vistos:
            continue
        vistos.add(href)
        cartoes.append(f'<li><a href="{esc(href)}" data-goatcounter-click="continue/{ESTE}-{portal}" '
                       f'data-goatcounter-title="Continue explorando: {esc(titulo)}"><span class="cont-tag"><i style="background:{cor}"></i>{nome}</span>'
                       f'<b>{esc(titulo)}</b><span class="cont-d">{esc(desc)}</span></a></li>')
        if len(cartoes) == 4:
            break
    if not cartoes:
        return ""
    return ('<section class="continue" aria-labelledby="continue-t"><h2 id="continue-t">Continue explorando</h2>'
            f'<ul class="cont-grid">{"".join(cartoes)}</ul></section>')


def com_atalhos(corpo: str, caminho: str, prefixos, atalhos) -> str:
    """Páginas longas ganham, logo depois do topo, uma fila de atalhos para as seções ("Nesta página")."""
    if not caminho.startswith(tuple(prefixos)) or caminho.count("/") < 3:
        return corpo
    itens, usados, n = [], set(), [0]

    def troca(m):
        txt = re.sub(r"<[^>]+>", "", m.group(2))
        for chave, rot in atalhos:
            if txt.lower().startswith(chave.lower()) and rot not in usados:
                usados.add(rot)
                n[0] += 1
                ide = f"s{n[0]}"
                itens.append(f'<a href="#{ide}">{rot}</a>')
                return f'<h2{m.group(1)} id="{ide}">{m.group(2)}</h2>'
        return m.group(0)
    novo = re.sub(r'<h2((?:(?!id=)[^>])*)>(.*?)</h2>', troca, corpo)
    if len(itens) < 4:
        return corpo
    fila = f'<nav class="atalhos" aria-label="Nesta página"><span>Nesta página</span>{"".join(itens)}</nav>'
    i = novo.find("</section>")
    if i < 0:
        i = novo.find("</div>")
    return novo[:i + len("</section>" if novo[i:i + 10] == "</section>" else "</div>")] + "\n" + fila + novo[i + len("</section>" if novo[i:i + 10] == "</section>" else "</div>"):] if i >= 0 else novo


ATALHOS = [("De onde vem o PIB", "PIB"), ("Para onde vai o dinheiro", "Gastos"), ("Comparação", "Comparação"), ("Principais tributos", "Receitas"),
           ("Cidades", "Cidades parecidas"), ("Como ler", "Como ler")]
PREF_ATALHOS = ("/municipios/",)


CITAR_BTN = ('<button type="button" class="btn" onclick="var t=document.getElementById(\'citar-txt\').textContent,m=this.nextElementSibling;'
             'try{navigator.clipboard.writeText(t).then(function(){m.textContent=\'Fonte copiada.\'},function(){m.textContent=\'Selecione o texto e copie.\'})}'
             'catch(e){m.textContent=\'Selecione o texto e copie.\'}">Copiar fonte</button> <span class="small" aria-live="polite"></span>')


def citar_caixa(texto: str) -> str:
    """Caixa "Como citar": a fonte pronta para copiar, com o endereço da página escrito por extenso
    (o endereço como texto sobrevive quando alguém, ou uma IA, resume a página e cola o texto em outro lugar)."""
    return (f'<section class="card citar"><h2>Como citar</h2><p class="small">Usou algum número desta página? Copie a fonte com o link:</p>'
            f'<p class="citar-txt" id="citar-txt">{esc(texto)}</p><p>{CITAR_BTN}</p></section>')


SEM_CITAR = ("/sobre/", "/contato/", "/privacidade/", "/sugestoes/", "/404", "/busca/")


def citar_html(B, caminho, titulo) -> str:
    if caminho.startswith(SEM_CITAR):
        return ""
    nome = titulo.split(" | Economia em Números")[0]
    d = B.d.get("gerado_em", "")[:10]
    quando = f"{d[8:10]}/{d[5:7]}/{d[:4]}" if len(d) == 10 else ""
    fonte = next((f for pre, f in FONTE_CITAR if caminho.startswith(pre)), "dados oficiais (IBGE, Banco Central e outros)")
    return citar_caixa(f"Fonte: {fonte}, via Economia em Números. {nome}. Atualizado em {quando}. {BASE}{caminho}")


FONTE_CITAR = [("/salarios/", "Ministério do Trabalho e Emprego, Novo Caged"), ("/emprego/", "IBGE (PNAD Contínua) e Ministério do Trabalho (Novo Caged)"),
               ("/bolsa-familia/", "MDS e Portal da Transparência"), ("/municipios/", "IBGE e Tesouro Nacional (Siconfi)"),
               ("/juros-dos-bancos/", "Banco Central do Brasil"), ("/juros/", "Banco Central do Brasil"), ("/cambio/", "Banco Central do Brasil"),
               ("/credito/", "Banco Central do Brasil"), ("/setor-externo/", "Banco Central do Brasil"), ("/inflacao/", "IBGE (IPCA)"),
               ("/calculadora/", "IBGE, FGV e Banco Central"), ("/atividade/", "IBGE e Banco Central"), ("/industria-e-varejo/", "IBGE"),
               ("/contas-publicas/", "Banco Central e Tesouro Nacional"), ("/fpm/", "Tesouro Nacional"), ("/paises/", "Banco Mundial")]


def pagina(B: Base, caminho, titulo, descricao, corpo, ativo="", migalhas=None, noindex=False, continuar=None, imagem=None) -> str:
    url = BASE + caminho
    if caminho.count("/") >= 4:
        corpo = com_atalhos(corpo, caminho, PREF_ATALHOS, ATALHOS)
    nav = "".join(f'<a href="{h}"' + (' aria-current="page"' if h == ativo else "") + f">{t}</a>" for h, t in B.nav())
    bc = ""
    ld = ""
    if migalhas:
        partes = ['<a href="/">Início</a>'] + [f'<a href="{h}">{esc(t)}</a>' if h else esc(t) for h, t in migalhas]
        bc = '<nav class="bc" aria-label="Você está em">' + " › ".join(partes) + "</nav>"
        itens = [{"@type": "ListItem", "position": 1, "name": "Início", "item": BASE + "/"}]
        for i, (h, t_) in enumerate(migalhas, 2):
            itens.append({"@type": "ListItem", "position": i, "name": t_, "item": BASE + (h or caminho)})
        ld = '<script type="application/ld+json">' + json.dumps({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": itens}, ensure_ascii=False) + "</script>\n"
    gerado = data_br(dt.datetime.fromisoformat(B.d["gerado_em"]).date())
    v = B.d["gerado_em"][:10]
    robots = '<meta name="robots" content="noindex">\n' if noindex else ""
    rodape = " · ".join(f'<a href="{h}">{t}</a>' for h, t in B.nav() if h != "/") + ' · <a href="/dados/">Dados em CSV</a> · <a href="/sugestoes/">Sugestões e críticas</a> · <a href="/contato/">Contato</a> · <a href="/privacidade/">Privacidade</a>'
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(titulo)}</title>
<meta name="description" content="{esc(descricao)}">
{robots}<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Economia em Números">
<meta property="og:title" content="{esc(titulo)}">
<meta property="og:description" content="{esc(descricao)}">
<meta property="og:url" content="{url}">
<meta property="og:locale" content="pt_BR">
<meta property="og:image" content="{imagem or BASE + "/assets/og.png"}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Economia em Números: Selic, inflação e dados oficiais da economia brasileira">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#B58900">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Condensed:wght@500;600;700&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/estilo.css?v={v}">
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={ADSENSE_CLIENT}" crossorigin="anonymous"></script>
{ld}</head>
<body>
<header class="top"><div class="top-in">
<a class="brand" href="/" aria-label="Economia em Números, início"><svg width="28" height="28" viewBox="0 0 28 28" aria-hidden="true"><rect x="1" y="1" width="26" height="26" rx="6" fill="none" stroke="currentColor" stroke-width="1.5" opacity=".35"/><rect x="6" y="14" width="4" height="8" rx="1" fill="var(--eco)"/><rect x="12" y="9" width="4" height="13" rx="1" fill="var(--eco)"/><rect x="18" y="6" width="4" height="16" rx="1" fill="var(--eco2)"/></svg><b>Economia <span>em Números</span></b></a>
<nav class="main" aria-label="Seções">{nav}</nav>
</div></header>
<div class="info-bar"><div><strong>Dados de {mes_nome(B.ref)}.</strong> Fontes: {B.fontes_txt}, atualizado automaticamente em {gerado}.</div></div>
<main>
{bc}
{corpo}
{citar_html(B, caminho, titulo) if not noindex else ""}
{continue_html(B, caminho, continuar) if not noindex else ""}
</main>
<footer><div>
<span><strong>Economia em Números</strong> · versão beta</span>
<span>Portal independente, sem ligação com o governo. Os números vêm de fontes públicas ({B.fontes_txt}) e não são recomendação de investimento nem aconselhamento financeiro.</span>
<span>{rodape}</span>
</div>{familia_html()}</footer>
<script src="/assets/graficos.js?v={v}" defer></script>
<script src="/assets/familia.js?v={v}" defer></script>
<script src="/assets/familia-graficos.js?v={v}" defer></script>
<script src="/assets/familia-compartilhar.js?v={v}" defer></script>
<script src="/assets/familia-busca.js?v={v}" data-indice="/busca-geral.json?v={v}" data-dica="Cidade, Selic, inflação, dólar…" defer></script>
{GOAT}
</body>
</html>
"""


# ------------------------------------------------------------------ páginas
FOCUS_PRINCIPAL = {"Selic": ("Selic ao fim do ano", lambda v: pct(v, 2)), "IPCA": ("IPCA (inflação)", lambda v: pct(v, 2)),
                   "PIB Total": ("PIB (crescimento)", lambda v: pct(v, 2)), "Câmbio": ("Câmbio (R$ por US$)", lambda v: nf(v, 2))}
FOCUS_FISCAL = {"Resultado primário": ("Resultado primário", lambda v: pct(v, 2)), "Resultado nominal": ("Resultado nominal", lambda v: pct(v, 2)),
                "Dívida bruta do governo geral": ("Dívida bruta", lambda v: pct(v, 1)), "Dívida líquida do setor público": ("Dívida líquida", lambda v: pct(v, 1))}


def blocos_focus(B: Base, nomes=None, titulo="Expectativas do mercado (Boletim Focus)", complemento="") -> str:
    f = B.focus
    if not f or not f.get("itens"):
        return ""
    nomes = nomes or FOCUS_PRINCIPAL
    itens = [it for it in f["itens"] if it["indicador"] in nomes]
    if not itens:
        return ""
    por = {}
    for it in itens:
        por.setdefault(it["indicador"], {})[it["ano"]] = it
    anos = sorted({it["ano"] for it in itens})
    linhas = []
    for ind, (rot, fm) in nomes.items():
        if ind not in por:
            continue
        cels = [rot]
        var = ""
        for a in anos:
            it = por[ind].get(a)
            cels.append(fm(it["mediana"]) if it else "–")
        a0 = por[ind].get(anos[0])
        if a0 and a0.get("semana_anterior") is not None:
            var = chg(a0["mediana"] - a0["semana_anterior"], 2, "")
        cels.append(var or "–")
        linhas.append(cels)
    dia = data_br(dt.date.fromisoformat(f["data"]))
    return card(cab(titulo) +
                tabela(["Indicador"] + [str(a) for a in anos] + ["Semana"], linhas, ["l"] + ["r"] * (len(anos) + 1)) +
                f'<span class="src">Mediana das projeções do mercado, Boletim Focus (posição de {dia}). \"Semana\" é a variação da projeção para {anos[0]} desde o boletim anterior.{complemento} Fonte: Banco Central do Brasil.</span>' + link_focus_hist(B))


# ------------------------------------------------------------------ histórico do Boletim Focus: como o mercado mudou de ideia
FOCUS_HIST_ROT = {**FOCUS_PRINCIPAL, **FOCUS_FISCAL}
FOCUS_HIST_GRAF = [("IPCA", "focus-ipca", "o IPCA", "% no ano"), ("Selic", "focus-selic", "a Selic ao fim do ano", "% ao ano"),
                   ("PIB Total", "focus-pib", "o crescimento do PIB", "% no ano"), ("Câmbio", "focus-cambio", "o dólar ao fim do ano", "R$ por US$")]


def focus_hist_valor(fh: dict, ind: str, ano: int, semanas_atras: int):
    """Mediana para `ano` no boletim de `semanas_atras` semanas antes do último (None se não houver)."""
    serie = (fh.get("ind", {}).get(ind) or {}).get(str(ano)) or []
    i = len(serie) - 1 - semanas_atras
    return serie[i] if 0 <= i < len(serie) else None


def link_focus_hist(B: Base) -> str:
    return ('<p class="ir-p"><a class="ir" href="/juros/focus/" data-goatcounter-click="focus-historico">Histórico das projeções</a></p>'
            if B.focus_hist else "")


def focus_chamada(B: Base) -> str:
    """Card na página de Juros que leva ao histórico do Focus, com a mudança da projeção do IPCA em 4 semanas."""
    fh = B.focus_hist
    if not fh:
        return ""
    ano = B.hoje.year
    agora, m4 = focus_hist_valor(fh, "IPCA", ano, 0), focus_hist_valor(fh, "IPCA", ano, 4)
    txt = (f"Há quatro semanas o mercado esperava IPCA de {pct(m4, 2)} para {ano}; no último boletim, {pct(agora, 2)}. "
           if agora is not None and m4 is not None else "")
    return card(cab("Histórico do Boletim Focus") +
                f"<p>{txt}Veja semana a semana como mudaram as projeções para inflação, Selic, PIB, dólar e contas públicas.</p>" +
                link_focus_hist(B))


def pg_focus_hist(B: Base) -> str:
    fh = B.focus_hist
    sem = fh["semanas"]
    ano = B.hoje.year
    ultimo = dt.date.fromisoformat(sem[-1])
    # manchete: IPCA do ano, agora x 4 semanas x 1 ano
    agora, m4, a1 = (focus_hist_valor(fh, "IPCA", ano, k) for k in (0, 4, 52))
    lede = ""
    if agora is not None and m4 is not None:
        direcao = "subiu" if agora > m4 + 0.005 else ("caiu" if agora < m4 - 0.005 else "ficou estável")
        lede = (f"A projeção do mercado para o IPCA de {ano} {direcao} nas últimas quatro semanas: de {pct(m4, 2)} para "
                f"<strong>{pct(agora, 2)}</strong>")
        lede += f", e há um ano era {pct(a1, 2)}." if a1 is not None else "."
    hero = card(f'<span class="eyebrow">Boletim Focus · histórico</span>'
                f'<h1>Como o mercado mudou de ideia: histórico do Boletim Focus</h1>'
                f'<p class="lede">{lede} Abaixo, a mediana das projeções semana a semana para inflação, juros, PIB, dólar e contas públicas.</p>'
                f'<p class="small">Último boletim: posição de {data_br(ultimo)}.</p>')
    # tabela antes e agora, para o ano atual e o próximo
    tabs = []
    for a in (ano, ano + 1):
        linhas = []
        for ind, (rot, fm) in FOCUS_HIST_ROT.items():
            vals = [focus_hist_valor(fh, ind, a, k) for k in (0, 4, 13, 52)]
            if vals[0] is None:
                continue
            linhas.append([rot] + [fm(v) if v is not None else "–" for v in vals])
        if linhas:
            tabs.append(card(cab(f"Projeções para {a}: agora e antes") +
                             tabela(["Indicador", "Agora", "4 semanas atrás", "3 meses atrás", "1 ano atrás"], linhas, ["l", "r", "r", "r", "r"]) +
                             '<span class="src">Mediana das projeções das instituições ouvidas pelo Banco Central. Resultados fiscais em % do PIB; negativo é déficit. Fonte: Banco Central do Brasil (Expectativas de Mercado).</span>'))
    # gráficos: ano atual e próximo, nas semanas em que os dois existem
    grafs = []
    for ind, slug, nome, unidade in FOCUS_HIST_GRAF:
        s1 = (fh["ind"].get(ind) or {}).get(str(ano)) or []
        s2 = (fh["ind"].get(ind) or {}).get(str(ano + 1)) or []
        idx = [i for i in range(len(sem)) if i < len(s1) and i < len(s2) and s1[i] is not None and s2[i] is not None]
        if len(idx) < 8:
            continue
        rot = [mes_curto(sem[i][:7]) for i in idx]
        svg = svg_linhas([{"vals": [s1[i] for i in idx], "cor": "a"}, {"vals": [s2[i] for i in idx], "cor": "b", "tracejada": True}],
                         rot, f"Projeção do mercado para {nome} de {ano} e {ano + 1}, semana a semana", unidade=unidade)
        linhas = [[sem[i], s1[i], s2[i]] for i in idx]
        casas = 2
        grafs.append(grafico(B, slug, f"Projeção para {nome}: {ano} e {ano + 1}", "Banco Central do Brasil, Boletim Focus",
                             svg, ["Boletim (posição)", f"Projeção para {ano}", f"Projeção para {ano + 1}"], linhas, "Juros e Copom",
                             ultimo=data_br(ultimo), casas=casas))
    texto = card("<h2>Como ler</h2>"
                 "<p>Toda semana o Banco Central pergunta a cerca de cem bancos, gestoras e consultorias o que esperam para a inflação, os juros, o PIB, "
                 "o dólar e as contas públicas, e publica a mediana na segunda-feira, no Boletim Focus. Cada ponto dos gráficos é um boletim.</p>"
                 "<p>Quando a linha sobe, o mercado passou a esperar um número maior. Mudanças rápidas costumam vir depois de uma surpresa: um IPCA acima do esperado, "
                 "uma decisão do Copom, uma mudança nas contas do governo. Projeção não é previsão garantida: o histórico mostra justamente quanto ela muda.</p>"
                 '<p>Veja também a <a href="/juros/">Selic e o calendário do Copom</a> e a <a href="/inflacao/">inflação mês a mês</a>.</p>')
    corpo = hero + "".join(tabs) + "".join(grafs) + texto
    desc = (f"Histórico do Boletim Focus semana a semana: como mudaram as projeções do mercado para IPCA, Selic, PIB, dólar e contas públicas "
            f"de {ano} e {ano + 1}. Agora, há 4 semanas, 3 meses e 1 ano. Dados do Banco Central.")
    return pagina(B, "/juros/focus/", f"Histórico do Boletim Focus: projeções para IPCA, Selic, PIB e dólar semana a semana", desc,
                  corpo, "/juros/", [("/juros/", "Juros e Copom"), (None, "Histórico do Focus")])


def card_copom(B: Base) -> str:
    p = B.proxima()
    dec = B.decisoes()
    partes = [f'<span class="eyebrow">Próxima reunião do Copom</span>']
    if p:
        dias = (p["fim"] - B.hoje).days
        quando = "hoje" if dias <= 0 else "amanhã" if dias == 1 else f"faltam {dias} dias"
        partes.append(f'<h2>{periodo_reuniao(p["ini"], p["fim"])}</h2>')
        partes.append(f'<p class="small">A decisão sai no fim do dia {p["fim"].day:02d}/{p["fim"].month:02d} ({quando}). A ata, na terça-feira, {data_br(p["ata"])}, às 8h.</p>')
    if dec:
        u = dec[0]
        verbo = "manteve" if u["delta"] == 0 else "reduziu" if u["delta"] < 0 else "elevou"
        txt = (f'Na última reunião ({periodo_reuniao(u["ini"], u["fim"])}), o Copom {verbo} a meta da Selic'
               + ("" if u["delta"] == 0 else f' em {nf(abs(u["delta"]), 2)} ponto percentual') + f', para {pct(u["depois"], 2)} ao ano.')
        partes.append(f'<p>{txt}</p>')
        if u["ata"] <= B.hoje:
            partes.append(f'<p class="small">A ata saiu em {data_br(u["ata"])}: <a href="/juros/#ata-{u["num"]}">ver o resumo e o link</a>.</p>')
    partes.append('<p><a href="/juros/">Calendário, decisões e expectativas →</a></p>')
    return card("".join(partes))


def pg_inicio(B: Base) -> str:
    ref = B.ref
    m_ant = sorted(B.ipca_12)[-2]
    sel_prev = B.mud[-2][1] if len(B.mud) > 1 else B.selic
    p = B.proxima()
    tiles = []
    ex = chg(B.selic - sel_prev, 2, " p.p.", " na última mudança") if B.selic != sel_prev else '<span class="chg flat">● sem mudança recente</span>'
    tiles.append(tile("Meta da Selic", nf(B.selic, 2), "% ao ano", ex, "a", "/juros/"))
    tiles.append(tile("IPCA em 12 meses", nf(B.ipca_12[ref], 2), "%", chg(B.ipca_12[ref] - B.ipca_12[m_ant], 2, " p.p.", " no mês"), "b", "/inflacao/"))
    tiles.append(tile(f"IPCA em {MESES[int(ref[5:]) - 1]}", nf(B.ipca_m[ref], 2), "%", chg(B.ipca_m[ref] - B.ipca_m[m_ant], 2, " p.p.", " vs. mês anterior"), "k", "/inflacao/"))
    if p:
        dias = (p["fim"] - B.hoje).days
        tiles.append(tile("Próximo Copom", periodo_curto(p["ini"], p["fim"]), "", f'<span class="chg flat">● {"hoje" if dias <= 0 else f"em {dias} dias"}</span>', "g", "/juros/"))
    hero = card('<span class="eyebrow">O Brasil em números</span>'
                "<h1>Juros, inflação e expectativas da economia, em números simples</h1>"
                '<p class="lede">Os principais indicadores da economia brasileira em um só lugar, direto das fontes oficiais: '
                f"a <strong>Selic está em {pct(B.selic, 2)} ao ano</strong> e a inflação em 12 meses é de <strong>{pct(B.ipca_12[ref], 2)}</strong> ({mes_nome(ref)}). "
                "Sem cadastro e sem opinião: só o número, a fonte e a data.</p>"
                '<p><a class="ir" href="/sumario/">Não sabe por onde começar? Veja o que tem em cada aba</a></p>')
    sel19 = [(d, v) for d, v in B.mud if d >= dt.date(2019, 1, 1)] or B.mud
    selic = grafico(B, "selic-meta", "Taxa Selic (meta do Copom) desde 2019", F_SELIC,
                    svg_degraus(sel19, B.hoje, "Gráfico em degraus da meta da taxa Selic desde 2019", unidade="% ao ano"),
                    ["Em vigor desde", "Meta da Selic (% ao ano)"], [(d.isoformat(), v) for d, v in sel19], "Juros e Copom",
                    nota='<p class="small">Meta da taxa Selic definida pelo Copom, em % ao ano. Cada degrau é uma decisão do comitê.</p>',
                    ultimo=f"{pct(B.selic, 2)} ao ano, em vigor desde {data_br(B.selic_desde)}", csv_linhas=[(d.isoformat(), v) for d, v in B.mud])
    rk = B.ranking()
    infl = card(cab("Inflação por região", '<a class="small" href="/inflacao/">ver as 16 áreas →</a>') +
                hbarras([(f'<a href="/inflacao/{a["slug"]}/">{esc(a["nome"])}</a>', a["acum12"][B.ref_areas], pct(a["acum12"][B.ref_areas], 2), "") for a in rk[:8]], "IPCA acumulado em 12 meses (%)") +
                f'<span class="src">IPCA acumulado em 12 meses até {mes_nome(B.ref_areas)}. As 8 maiores de 16 áreas. Fonte: IBGE.</span>') if rk else ""
    focus = blocos_focus(B)
    linha2 = f'<div class="cols">{infl}{focus}</div>' if infl and focus else (infl or focus)
    calc = card('<span class="eyebrow">Ferramenta</span><h2>Calculadora de correção pelo IPCA</h2>'
                '<p class="small">Quanto R$ 1.000 de alguns anos atrás valem hoje? Corrija qualquer valor pela inflação oficial, mês a mês, desde 2000.</p>'
                '<p><a href="/calculadora/">Abrir a calculadora →</a></p>')
    mais = [x for x in (card_comp_inicio(B), card_atividade_inicio(B), card_ibge_inicio(B), card_emprego_inicio(B), card_bf_inicio(B), card_credito_inicio(B), card_externo_inicio(B), card_fiscal_inicio(B), card_mun_inicio(B)) if x]
    mais_html = "".join(f'<div class="cols">{"".join(mais[k:k + 2])}</div>' if len(mais[k:k + 2]) == 2 else mais[k] for k in range(0, len(mais), 2))
    corpo = f'{hero}<div class="tiles">{"".join(tiles)}</div>{bloco_procurados(B)}{resumos_home(B)}<div class="two">{selic}{card_copom(B)}</div>{linha2}{mais_html}{calc}'
    return pagina(B, "/", "Economia em Números: Selic, inflação (IPCA) e Copom em dados oficiais",
                  f"Selic em {pct(B.selic, 2)} ao ano e IPCA de {pct(B.ipca_12[ref], 2)} em 12 meses. Juros, inflação por região, calendário do Copom e expectativas do Focus, com fonte e data.",
                  corpo)


def bloco_procurados(B: Base) -> str:
    """Os quatro temas mais buscados do portal logo no topo da home, cada um com o número principal e o link."""
    cards = []
    F = getattr(B, "fpm", None)
    if F and F.get("ult"):
        ult = F["ult"]
        prox = next(iter(fpm_datas(B.hoje, 1)), None)
        cards.append(card(f'<span class="eyebrow">FPM · {mes_curto(ult)}</span><h2>Quanto sua cidade recebe de FPM</h2>'
                          f'<p>Em {mes_nome(ult)}, a União repassou <strong>{brl_abrev(F["br"][ult])}</strong> do Fundo de Participação dos Municípios às prefeituras.'
                          + (f' O próximo crédito está previsto para <strong>{data_br(prox)}</strong>.' if prox else "") + '</p>'
                          f'<p><a href="{FPM_URL}">Buscar sua cidade e ver os repasses →</a></p>'))
    if B.tem_cambio:
        c = B.cambio_stats()
        txt = f'No fechamento de {data_br(c["data"])}, o dólar comercial fechou em <strong>R$ {nf(c["ult"], 2)}</strong> na venda.'
        if c["a12"] is not None:
            txt += f' Em 12 meses, {verbo_var(c["a12"], 1, "subiu", "caiu")}.'
        cards.append(card(f'<span class="eyebrow">Câmbio</span><h2>Dólar hoje em reais</h2><p>{txt}</p>'
                          '<p><a href="/cambio/">Ver o histórico e as projeções do mercado →</a></p>'))
    S = getattr(B, "sal", None)
    if S and S.get("br"):
        br = S["br"]
        top = sorted(br, key=lambda c: -br[c][0])[:3]
        itens = "".join(f'<li><a href="{sal_url(S, c)}">{esc(sal_nome(S, c))}</a>: R$ {nf(br[c][2], 0)}</li>' for c in top)
        cards.append(card(f'<span class="eyebrow">Salários · Novo Caged</span><h2>Quanto paga cada profissão</h2>'
                          f'<p>Salário de contratação de <strong>{nf(len(br), 0)} profissões</strong>, por estado e cidade. As que mais contratam (salário mediano):</p>'
                          f'<ul class="plain">{itens}</ul><p><a href="{SAL_URL}">Buscar uma profissão →</a></p>'))
    J = getattr(B, "juros", None)
    if J:
        ep = J["mods"].get("emprestimo-pessoal")
        g = sorted(_grandes_da(ep), key=lambda x: x["am"]) if ep else []
        txt = (f'No empréstimo pessoal, o mais barato entre os grandes bancos é o <strong>{esc(g[0]["banco"])}</strong> ({_pct(g[0]["am"])} ao mês) '
               f'e o mais caro, o <strong>{esc(g[-1]["banco"])}</strong> ({_pct(g[-1]["am"])}).') if len(g) > 1 else \
              "Quanto cada banco cobra no empréstimo pessoal, consignado, cartão, cheque especial e financiamento."
        chips = "".join(f'<a class="chip" href="{JUROS_URL}{s_}/">{esc(J["mods"][s_]["nome"])}</a>'
                        for s_ in ("consignado-inss", "financiamento-de-veiculos") if s_ in J["mods"])
        cards.append(card(f'<span class="eyebrow">Juros dos bancos · {esc(J["periodo"])}</span><h2>Qual banco cobra menos juros</h2><p>{txt}</p>'
                          + (f'<div class="chips">{chips}</div>' if chips else "")
                          + f'<p><a href="{JUROS_URL}">Comparar os bancos →</a></p>'))
    if not cards:
        return ""
    pares = "".join(f'<div class="cols">{"".join(cards[k:k + 2])}</div>' if len(cards[k:k + 2]) == 2 else cards[k] for k in range(0, len(cards), 2))
    return f'<h2 class="secao-titulo">Os mais procurados</h2>{pares}'


def decisao_frase(u: dict) -> str:
    verbo = "manteve" if u["delta"] == 0 else "reduziu" if u["delta"] < 0 else "elevou"
    return (f"O Copom {verbo} a meta da Selic" + ("" if u["delta"] == 0 else f' em {nf(abs(u["delta"]), 2)} ponto percentual') +
            f', para {pct(u["depois"], 2)} ao ano')


def atas_mostradas(B: Base) -> list:
    """A ata mais recente (com ou sem resumo) e as anteriores que têm resumo, até 4 no total."""
    cand = [u for u in B.decisoes() if u["ata"] <= B.hoje]
    if not cand:
        return []
    return ([cand[0]] + [u for u in cand[1:] if str(u["num"]) in B.resumos])[:4]


def cards_atas(B: Base) -> str:
    mostrar = atas_mostradas(B)
    if not mostrar:
        return ""
    out = [card(cab("Atas do Copom, resumidas") +
                '<p class="small">A ata é publicada na terça-feira seguinte à decisão e explica o raciocínio do comitê. Abaixo, um resumo curto de cada uma, com o link para o documento original no Banco Central.</p>')]
    for u in mostrar:
        n = u["num"]
        r = B.resumos.get(str(n))
        pdf = B.ata_pdf(n)
        frase = decisao_frase(u) + (f', por {r["votacao"]}' if r and r.get("votacao") else "")
        corpo = (f'<h3 id="ata-{n}">{n}ª reunião do Copom · {periodo_reuniao(u["ini"], u["fim"])} de {u["fim"].year}</h3>'
                 f'<p><strong>{frase}.</strong> <span class="small">Ata publicada em {data_br(u["ata"])}.</span></p>')
        nota = ""
        if r:
            corpo += '<ul class="plain">' + "".join(f'<li><strong>{esc(x["t"])}.</strong> {esc(x["x"])}</li>' for x in r["pontos"]) + "</ul>"
            nota = (f'<span class="src">Resumo do Economia em Números, escrito a partir da ata oficial; não a substitui. '
                    f'Publicado em {data_br(dt.date.fromisoformat(r["publicado_em"]))}.</span>')
        else:
            corpo += "<p>O resumo desta ata ainda está em preparação.</p>"
        link = (f'<a href="{pdf}" rel="noopener">Ler a ata completa (PDF, Banco Central) →</a>' if pdf
                else f'<a href="{ATAS_LISTA}" rel="noopener">Ver as atas no site do Banco Central →</a>')
        out.append(card(corpo + f'<p class="small">{link}</p>' + nota))
    return "".join(out)


def pg_juros(B: Base) -> str:
    p = B.proxima()
    dec = B.decisoes()
    hero = card('<span class="eyebrow">Política monetária</span><h1>Selic e reuniões do Copom</h1>'
                f'<p class="lede">A meta da Selic está em <strong>{pct(B.selic, 2)} ao ano</strong> desde {data_br(B.selic_desde)}. '
                "Veja o histórico de decisões, o calendário das próximas reuniões e o que o mercado espera para os juros.</p>")
    graf = grafico(B, "selic-meta", "Taxa Selic (meta do Copom) desde 2016", F_SELIC, svg_degraus(B.mud, B.hoje, "Gráfico em degraus da meta da taxa Selic desde 2016", unidade="% ao ano"),
                   ["Em vigor desde", "Meta da Selic (% ao ano)"], [(d.isoformat(), v) for d, v in B.mud], "Juros e Copom",
                   ultimo=f"{pct(B.selic, 2)} ao ano, em vigor desde {data_br(B.selic_desde)}")
    fut = [r for r in B.reunioes if r["fim"] >= B.hoje][:8]
    cal = card(cab("Próximas reuniões do Copom") +
               tabela(["Reunião", "Datas", "Ata"], [[f"{r['num']}ª", periodo_reuniao(r["ini"], r["fim"]) + f" de {r['fim'].year}", data_br(r["ata"])] for r in fut], ["l", "l", "r"]) +
               '<span class="src">Calendário oficial do Banco Central. A decisão sai no fim da segunda sessão; a ata, na terça-feira seguinte, às 8h.</span>')
    linhas = []
    mostradas = {u["num"] for u in atas_mostradas(B)}
    for u in dec[:10]:
        sel = chg(u["delta"], 2, "") if u["delta"] else '<span class="chg flat">● mantida</span>'
        links = []
        if u["ata"] <= B.hoje:
            if u["num"] in mostradas:
                links.append(f'<a href="#ata-{u["num"]}">resumo</a>')
            if B.ata_pdf(u["num"]):
                links.append(f'<a href="{B.ata_pdf(u["num"])}" rel="noopener">PDF</a>')
        linhas.append([periodo_tabela(u["ini"], u["fim"]), sel, pct(u["depois"], 2), " · ".join(links) or "–"])
    decs = card(cab("Decisões recentes") + tabela(["Reunião", "Decisão (p.p.)", "Selic", "Ata"], linhas, ["l", "r", "r", "r"]) +
                '<span class="src">Calculado a partir da meta da Selic registrada pelo Banco Central.</span>')
    focus = blocos_focus(B)
    texto = card("<h2>O que é a Selic</h2>"
                 "<p>A Selic é a taxa básica de juros da economia brasileira. O Comitê de Política Monetária (Copom), do Banco Central, define a <strong>meta</strong> da Selic em oito reuniões por ano. "
                 "Essa meta serve de referência para os juros de financiamentos e de aplicações de renda fixa: quando ela sobe, o crédito tende a ficar mais caro e a inflação perde força; quando cai, ocorre o contrário.</p>"
                 "<p>Em cada reunião, o comitê pode elevar, reduzir ou manter a meta. O comunicado com a decisão sai no fim do segundo dia, e a ata, com a análise do comitê, "
                 "é publicada na terça-feira seguinte. Os números desta página vêm do Banco Central do Brasil.</p>"
                 '<p>A Selic também serve de régua para outros investimentos: o rendimento dos <a href="https://investimentoemnumeros.com.br/fiis/" data-goatcounter-click="continue/economia-investimento">fundos imobiliários</a> '
                 'e os <a href="https://investimentoemnumeros.com.br/proventos/" data-goatcounter-click="continue/economia-investimento">dividendos das ações</a> costumam ser comparados com ela. '
                 'Esses dados estão no <a href="https://investimentoemnumeros.com.br/" data-goatcounter-click="continue/economia-investimento">Investimento em Números</a>.</p>')
    corpo = f'{hero}{graf}{juros_chamada(B)}{focus_chamada(B)}<div class="cols">{cal}{decs}</div>{cards_atas(B)}{focus}{texto}'
    return pagina(B, "/juros/", "Selic e Copom: meta atual, calendário e decisões das reuniões",
                  f"Meta da Selic em {pct(B.selic, 2)} ao ano. Histórico de decisões do Copom, calendário das próximas reuniões e expectativas do Boletim Focus.",
                  corpo, "/juros/", [(None, "Juros e Copom")])


def card_emprego_inicio(B: Base) -> str:
    if not B.tem_emprego:
        return ""
    m = B.des["movel"][-1]
    txt = f'A taxa de desocupação no Brasil é de <strong>{pct(m[2], 1)}</strong> no trimestre {rot_movel(m[0])}.'
    cg = B.caged_serie()
    if cg:
        mes, v = cg[-1]
        txt += f' O Novo Caged registrou saldo de <strong>{saldo_txt(v)}</strong> vagas formais em {mes_nome(mes)}.'
    return card('<span class="eyebrow">Mercado de trabalho</span><h2>Desemprego e vagas formais</h2>'
                f'<p>{txt}</p><p><a href="/emprego/">Ver a taxa em cada estado e o saldo de vagas →</a></p>')


def pg_emprego(B: Base) -> str:
    mov = B.des["movel"]
    ult, ant = mov[-1], mov[-2]
    ano = next((x for x in mov if x[0] == f"{int(ult[0][:4]) - 1}{ult[0][4:]}"), None)
    ufs = B.uf_lista()
    cg = B.caged_serie()
    lede = f'A taxa de desocupação no Brasil foi de <strong>{pct(ult[2], 1)}</strong> no trimestre {rot_movel(ult[0])}'
    if ano:
        rel = "abaixo do" if ult[2] < ano[2] else "acima do" if ult[2] > ano[2] else "igual ao"
        lede += f", {rel} mesmo período de um ano antes ({pct(ano[2], 1)})."
    else:
        lede += "."
    if cg:
        mes, v = cg[-1]
        lede += f' O Novo Caged {"criou" if v > 0 else "fechou"} <strong>{nf(abs(v), 0)}</strong> vagas formais líquidas em {mes_nome(mes)}.'
    hero = card('<span class="eyebrow">Mercado de trabalho</span><h1>Desemprego e vagas formais no Brasil</h1>' f'<p class="lede">{lede}</p>' + link_emp(B))
    tiles = [tile("Desocupação (trim. móvel)", nf(ult[2], 1), "%", chg(ult[2] - ant[2], 1, " p.p.", " vs. trim. anterior"), "a")]
    if ano:
        tiles.append(tile("Um ano antes", nf(ano[2], 1), "%", "", "k"))
    if cg:
        tiles.append(tile(f"Vagas formais em {MES_CURTO[int(cg[-1][0][5:]) - 1]}", saldo_txt(cg[-1][1]), "", "", "b"))
        ult12 = sum(v for _, v in cg[-12:]) if len(cg) >= 12 else None
        if ult12 is not None:
            tiles.append(tile("Vagas em 12 meses", saldo_txt(ult12), "", "", "g"))
    elif ufs:
        tiles.append(tile("Menor taxa", nf(ufs[-1]["taxa"], 1), f'% · {ufs[-1]["sigla"]}', "", "b"))
        tiles.append(tile("Maior taxa", nf(ufs[0]["taxa"], 1), f'% · {ufs[0]["sigla"]}', "", "g"))
    ult36 = mov[-36:]
    g1 = grafico(B, "desocupacao-brasil", "Taxa de desocupação", F_PNAD_BR,
                 svg_linhas([{"vals": [x[2] for x in ult36], "cor": "a"}], [mes_curtinho(f"{x[0][:4]}-{x[0][4:]}") for x in ult36],
                            "Gráfico da taxa de desocupação no Brasil, em trimestres móveis, nos últimos 36 meses", unidade="% da força de trabalho"),
                 ["Trimestre móvel", "Taxa de desocupação (%)"], [(rot_movel_curto(x[0]), x[2]) for x in ult36], "Emprego", casas=1,
                 nota='<p class="small">Pessoas de 14 anos ou mais sem trabalho que procuraram emprego, em % da força de trabalho. Cada ponto é um trimestre móvel, identificado pelo mês final.</p>',
                 ultimo=f"trimestre {rot_movel(ult[0])} ({pct(ult[2], 1)})",
                 csv_cab=["Mês final do trimestre (AAAA-MM)", "Trimestre móvel", "Taxa de desocupação (%)"],
                 csv_linhas=[(f"{x[0][:4]}-{x[0][4:]}", rot_movel(x[0]), x[2]) for x in mov])
    g2 = ""
    if cg:
        c24 = cg[-24:]
        g2 = grafico(B, "caged-saldo", "Saldo mensal de vagas formais", F_CAGED,
                     svg_barras([v / 1000 for _, v in c24], [mes_curtinho(m) for m, _ in c24], "Gráfico de barras do saldo mensal de vagas formais do Novo Caged nos últimos 24 meses, em milhares", unidade="Milhares de vagas no mês"),
                     ["Mês", "Saldo (vagas)"], c24, "Emprego", casas=0, csv_linhas=cg,
                     nota='<p class="small">Em milhares de vagas. Admissões menos desligamentos de empregos com carteira assinada. Dezembro costuma ter saldo negativo.</p>',
                     ultimo=f"{mes_nome(cg[-1][0])}: {saldo_txt(cg[-1][1])} vagas")
    graficos = f'<div class="cols">{g1}{g2}</div>' if g2 else g1
    tab = ""
    if ufs:
        rows = []
        for u in ufs:
            rows.append([f'<a href="/emprego/{u["slug"]}/">{esc(u["nome"])} ({u["sigla"]})</a>', pct(u["taxa"], 1),
                         f'{sinal(u["dif_tri"], 1)} p.p.' if u["dif_tri"] is not None else "–",
                         f'{sinal(u["dif_ano"], 1)} p.p.' if u["dif_ano"] is not None else "–"])
        tab = card(cab(f'Por estado · {rot_tri(ufs[0]["ult"], True)}', '<span class="src">Fonte: IBGE (PNAD Contínua)</span>') +
                   tabela(["Estado", "Taxa", "Trim. ant.", "Ano ant."], rows, ["l", "r", "r", "r"]) +
                   '<span class="src">Dos maiores para os menores valores. As duas últimas colunas mostram a diferença para o trimestre anterior e para o mesmo trimestre do ano anterior, em pontos percentuais; variações pequenas podem estar dentro da margem de erro da pesquisa.</span>')
    texto = card("<h2>Como ler os números de emprego</h2>"
                 "<p>A <strong>taxa de desocupação</strong> vem da PNAD Contínua, pesquisa por amostra de domicílios do IBGE. Ela considera todos os tipos de trabalho, inclusive informal, "
                 "e mede a parcela da força de trabalho que está sem emprego e procurando uma vaga.</p>"
                 "<p>O <strong>saldo do Novo Caged</strong>, do Ministério do Trabalho e Emprego, conta só os empregos com carteira assinada: admissões menos desligamentos no mês. "
                 "As duas medidas respondem a perguntas diferentes e podem se mover em direções distintas.</p>")
    corpo = f'{hero}<div class="tiles">{"".join(tiles)}</div>{graficos}{tab}{texto}'
    return pagina(B, "/emprego/", f"Desemprego no Brasil: taxa de {pct(ult[2], 1)} ({rot_movel(ult[0])}) e vagas formais",
                  f"Taxa de desocupação de {pct(ult[2], 1)} no trimestre {rot_movel(ult[0])}, por estado, e saldo mensal de vagas formais do Novo Caged. Dados do IBGE e do Ministério do Trabalho.",
                  corpo, "/emprego/", [(None, "Emprego")])


def pg_uf(B: Base, u: dict) -> str:
    ufs = B.uf_lista()
    pos = next(i for i, x in enumerate(ufs) if x["cod"] == u["cod"]) + 1
    br = {c: v for c, _, v in B.des["trimestral"]["1"]["serie"]}
    ult = u["ult"]
    comuns = [c for c in sorted(u["serie"]) if c in br][-13:]
    rel = ""
    if ult in br:
        dif = u["taxa"] - br[ult]
        rel = f' Isso é {nf(abs(dif), 1)} p.p. {"acima" if dif > 0 else "abaixo"} da média do Brasil ({pct(br[ult], 1)}).' if dif else f" Igual à média do Brasil ({pct(br[ult], 1)})."
    rank = f" Foi a {ordinal_f(pos)} maior taxa entre as {len(ufs)} unidades da federação."
    hero = card(f'<span class="eyebrow">Desocupação · estado</span><h1>Desemprego {EM[u["sigla"]]}: taxa de {pct(u["taxa"], 1)} no {rot_tri(ult, True)}</h1>'
                f'<p class="lede">A taxa de desocupação {EM[u["sigla"]]} ({u["sigla"]}) foi de <strong>{pct(u["taxa"], 1)}</strong> no {rot_tri(ult, True)}.{rel}{rank}</p>')
    tiles = [tile("Taxa de desocupação", nf(u["taxa"], 1), "%", chg(u["dif_tri"], 1, " p.p.", " vs. trim. anterior") if u["dif_tri"] is not None else "", "a")]
    if u["dif_ano"] is not None:
        tiles.append(tile("Vs. ano anterior", sinal(u["dif_ano"], 1), "p.p.", "", "k"))
    if ult in br:
        tiles.append(tile("Brasil", nf(br[ult], 1), "%", "", "g"))
    tiles.append(tile("Posição", ordinal_f(pos), f"de {len(ufs)}", "", "b"))
    series = [{"vals": [u["serie"][c] for c in comuns], "cor": "b"}, {"vals": [br[c] for c in comuns], "cor": "m", "tracejada": True}]
    todos = [c for c in sorted(u["serie"]) if c in br]
    graf = grafico(B, f"desocupacao-{u['slug']}", f"Taxa de desocupação: {esc(u['nome'])} e Brasil", F_PNAD_UF,
                   svg_linhas(series, [rot_tri(c) for c in comuns], f"Gráfico da taxa de desocupação em {u['nome']} e no Brasil", unidade="% da força de trabalho"),
                   ["Trimestre", f'{u["nome"]} (%)', "Brasil (%)"], [(rot_tri(c, True), u["serie"][c], br[c]) for c in comuns], "Emprego por estado", casas=1,
                   legenda=f'<div class="leg"><span><i style="background:var(--eco2)"></i>{esc(u["nome"])}</span><span><i style="background:var(--muted)"></i>Brasil</span></div>',
                   ultimo=f"{rot_tri(ult, True)}: {pct(u['taxa'], 1)}",
                   csv_cab=["Trimestre", f"Desocupação {u['nome']} (%)", "Desocupação Brasil (%)"],
                   csv_linhas=[(chave_tri(c), u["serie"][c], br[c]) for c in todos])
    rows = [[rot_tri(c, True), pct(u["serie"][c], 1), pct(br[c], 1), f'{sinal(u["serie"][c] - br[c], 1)} p.p.'] for c in comuns[::-1]]
    tab = card(cab("Trimestre a trimestre") + tabela(["Trimestre", esc(u["nome"]), "Brasil", "Diferença"], rows, ["l", "r", "r", "r"]))
    outras = card(cab("Outros estados") + lista_links([(f'/emprego/{x["slug"]}/', f'{esc(x["nome"])} ({x["sigla"]})', pct(x["taxa"], 1)) for x in ufs if x["cod"] != u["cod"]]) +
                  '<p class="small"><a href="/emprego/">← Emprego no Brasil e nos estados</a></p>')
    texto = card("<h2>O que a taxa de desocupação mede</h2>"
                 "<p>A taxa de desocupação é a parcela da força de trabalho (pessoas de 14 anos ou mais que trabalham ou procuram trabalho) que está sem ocupação e procurando uma vaga. "
                 f"Os dados vêm da PNAD Contínua, pesquisa por amostra do IBGE, e as diferenças pequenas entre trimestres {EM[u['sigla']]} podem estar dentro da margem de erro.</p>")
    corpo = f'{hero}<div class="tiles">{"".join(tiles)}</div>{graf}{card_emp_uf(B, u)}<div class="cols">{tab}{outras}</div>{texto}'
    return pagina(B, f"/emprego/{u['slug']}/", f"Desemprego {EM[u['sigla']]} ({u['sigla']}): taxa de {pct(u['taxa'], 1)} no {rot_tri(ult, True)}",
                  f"Taxa de desocupação {EM[u['sigla']]} ({u['sigla']}): {pct(u['taxa'], 1)} no {rot_tri(ult, True)}, comparada ao Brasil. Série trimestral da PNAD Contínua do IBGE.",
                  corpo, "/emprego/", [("/emprego/", "Emprego"), (None, u["nome"])])


def focus_item(B: Base, ind: str, ano: int):
    return next((it for it in (B.focus or {}).get("itens", []) if it["indicador"] == ind and it["ano"] == ano), None)


def card_cambio_inicio(B: Base) -> str:
    if not B.tem_cambio:
        return ""
    c = B.cambio_stats()
    txt = f'No fechamento de {data_br(c["data"])}, a cotação de venda foi de <strong>R$ {nf(c["ult"], 2)}</strong>.'
    if c["a12"] is not None:
        txt += f' Em 12 meses, o dólar {verbo_var(c["a12"], 1, "subiu", "caiu")}.'
    return card('<span class="eyebrow">Câmbio</span><h2>Dólar em reais</h2>'
                f'<p>{txt}</p><p><a href="/cambio/">Ver o histórico e as projeções do mercado →</a></p>')


def card_atividade_inicio(B: Base) -> str:
    if not B.tem_atividade:
        return ""
    partes = []
    r = B.pib_ref() if B.tem_pib else None
    if r:
        partes.append(f'O PIB {verbo_var(r["qoq"], 1)} no {rot_tri(r["t"], True)} frente ao trimestre anterior.')
    if B.tem_ibc:
        i = B.ibc_stats()
        partes.append(f'O IBC-Br, termômetro mensal do Banco Central, {verbo_var(i["mm"], 1, "subiu", "caiu")} em {mes_nome(i["mes"])}.')
    return card('<span class="eyebrow">Atividade econômica</span><h2>PIB e IBC-Br</h2>'
                f'<p>{" ".join(partes)}</p><p><a href="/atividade/">Ver PIB trimestral e IBC-Br mensal →</a></p>')


def card_fiscal_inicio(B: Base) -> str:
    if not B.tem_fiscal:
        return ""
    f = B.fis_stats()
    txt = (f'A dívida bruta do governo geral ficou em <strong>{pct(f["dbgg"]["v"], 1)} do PIB</strong> em {mes_nome(f["dbgg"]["mes"])}. '
           f'O setor público teve {resultado_txt(f["primario"]["v"])} no resultado primário em 12 meses.')
    return card('<span class="eyebrow">Contas públicas</span><h2>Dívida e resultado fiscal</h2>'
                f'<p>{txt}</p><p><a href="/contas-publicas/">Ver dívida, resultado primário e nominal →</a></p>')


def pg_fiscal(B: Base) -> str:
    f = B.fis_stats()
    dbgg, dlsp, prim, nom = f["dbgg"], f["dlsp"], f["primario"], f["nominal"]
    lede = (f'A dívida bruta do governo geral ficou em <strong>{pct(dbgg["v"], 1)} do PIB</strong> em {mes_nome(dbgg["mes"])}'
            f' e a dívida líquida do setor público, em <strong>{pct(dlsp["v"], 1)}</strong>'
            + ("" if dlsp["mes"] == dbgg["mes"] else f' em {mes_nome(dlsp["mes"])}') + ". "
            f'No resultado primário, o setor público consolidado teve <strong>{resultado_txt(prim["v"])}</strong> em 12 meses até {mes_nome(prim["mes"])}; '
            f'no nominal, que inclui os juros, {resultado_txt(nom["v"])}.')
    R = B.fis_reais()
    if R:
        lede += (f' Em reais, a dívida bruta é de <strong>R$ {nf(R["dbgg"], 2)} trilhões</strong>, para um PIB de R$ {nf(R["pib"], 2)} trilhões '
                 f'nos 12 meses até {mes_nome(R["mes"])}.')
    hero = card('<span class="eyebrow">Contas públicas</span><h1>Dívida pública e resultado fiscal do Brasil</h1>' f'<p class="lede">{lede}</p>')
    conta = ""
    if R:
        ts = [tile(f'Dívida bruta · {mes_curtinho(R["mes"])}', f'R$ {nf(R["dbgg"], 2)}', "trilhões", "", "a"),
              tile("PIB em 12 meses", f'R$ {nf(R["pib"], 2)}', "trilhões", "", "g"),
              tile("Dívida ÷ PIB", nf(R["rel"], 1), "% do PIB", "", "b")]
        if R["hab"]:
            ts.append(tile("Por habitante", f'R$ {nf(R["hab"] / 1000, 1)}', "mil", "", "k"))
        extra = []
        if R["dlsp"] is not None:
            extra.append(f'a dívida líquida, que desconta ativos como as reservas internacionais, é de R$ {nf(R["dlsp"], 2)} trilhões')
        if R["juros"] is not None:
            extra.append(f'os juros da dívida somaram R$ {nf(R["juros"], 2)} trilhão' + ("" if R["juros"] < 2 else "ões")
                         + f' em 12 meses ({pct(R["juros_pct"], 1)} do PIB)')
        hab = (f' Dividida pela população estimada pelo IBGE para {R["pop_ano"]}, dá R$ {nf(R["hab"] / 1000, 1)} mil por habitante.'
               if R["hab"] and R["pop_ano"] else "")
        conta = card(cab("A dívida em reais", f'<span class="src">{mes_nome(R["mes"])}</span>') + f'<div class="tiles conta-reais">{"".join(ts)}</div>'   # classe extra: a caixa "Temas para postar" segue presa aos quadros de % do PIB
                     + f'<p>O percentual é esta conta: R$ {nf(R["dbgg"], 2)} trilhões de dívida bruta divididos por R$ {nf(R["pib"], 2)} trilhões de PIB '
                       f'(a soma dos últimos 12 meses) dão {pct(R["rel"], 1)}.{hab}'
                     + (" No mesmo mês, " + "; ".join(extra) + "." if extra else "") + "</p>"
                     + '<span class="src">Fonte: Banco Central do Brasil, saldos da dívida em reais (SGS 13761 e 4478) e PIB acumulado em 12 meses (SGS 4382); '
                       'juros: resultado nominal menos primário, em % do PIB, aplicado ao PIB de 12 meses; população: IBGE.</span>')

    def tl(rot, d, un, cor, resultado=False):
        extra = chg(d["dif12"], 1, " p.p.", " em 12 meses") if d["dif12"] is not None else ""
        if resultado:
            extra = f'<span class="chg flat">● {"superávit" if d["v"] > 0 else "déficit" if d["v"] < 0 else "equilíbrio"}</span>' + (" " + extra if extra else "")
        valor = sinal(d["v"], 1) if resultado else nf(d["v"], 1)
        return tile(f'{rot} · {mes_curtinho(d["mes"])}', valor, un, extra, cor)
    tiles = [tl("Dívida bruta", dbgg, "% do PIB", "a"), tl("Dívida líquida", dlsp, "% do PIB", "b"),
             tl("Primário, 12 meses", prim, "% do PIB", "k", True), tl("Nominal, 12 meses", nom, "% do PIB", "g", True)]

    def serie_dict(chave):
        return dict(f[chave]["serie"])
    d1, d2, d3, d4 = serie_dict("dbgg"), serie_dict("dlsp"), serie_dict("primario"), serie_dict("nominal")
    leg = lambda a, b: (f'<div class="leg"><span><i style="background:var(--eco)"></i>{a}</span>'
                        f'<span><i style="background:var(--eco2)"></i>{b}</span></div>')
    cm = sorted(set(d1) & set(d2))
    g1 = grafico(B, "divida-publica", "Dívida bruta e dívida líquida (% do PIB)", "Banco Central do Brasil (SGS 13762 e 4513)",
                 svg_linhas([{"vals": [d1[m] for m in cm], "cor": "a"}, {"vals": [d2[m] for m in cm], "cor": "b"}], [mes_curtinho(m) for m in cm],
                            "Gráfico da dívida bruta do governo geral e da dívida líquida do setor público, em % do PIB", unidade="% do PIB"),
                 ["Mês", "Dívida bruta (% do PIB)", "Dívida líquida (% do PIB)"], [(m, d1[m], d2[m]) for m in cm], "Contas públicas", casas=1,
                 legenda=leg("Dívida bruta (governo geral)", "Dívida líquida (setor público)"),
                 nota='<p class="small">A bruta soma o que o governo deve; a líquida desconta ativos do setor público, como as reservas internacionais.</p>',
                 ultimo=f"bruta {pct(dbgg['v'], 1)} ({mes_curto(dbgg['mes'])}); líquida {pct(dlsp['v'], 1)} ({mes_curto(dlsp['mes'])})",
                 csv_cab=["Mês", "Dívida bruta do governo geral (% do PIB)", "Dívida líquida do setor público (% do PIB)"],
                 csv_linhas=[(m, d1.get(m), d2.get(m)) for m in sorted(set(d1) | set(d2))])
    cr = sorted(set(d3) & set(d4))
    g2 = grafico(B, "resultado-fiscal", "Resultado primário e nominal em 12 meses (% do PIB)", "Banco Central do Brasil (SGS 5793 e 5727)",
                 svg_linhas([{"vals": [d3[m] for m in cr], "cor": "a"}, {"vals": [d4[m] for m in cr], "cor": "b"}], [mes_curtinho(m) for m in cr],
                            "Gráfico do resultado primário e do resultado nominal do setor público consolidado, acumulados em 12 meses, em % do PIB", zero=True, unidade="% do PIB (abaixo de zero = déficit)"),
                 ["Mês", "Primário (% do PIB)", "Nominal (% do PIB)"], [(m, d3[m], d4[m]) for m in cr], "Contas públicas",
                 legenda=leg("Resultado primário", "Resultado nominal (com juros)"),
                 nota='<p class="small">Soma dos últimos 12 meses, em % do PIB. Acima de zero é superávit; abaixo de zero, déficit.</p>',
                 ultimo=f"primário {sinal(prim['v'], 2)}% e nominal {sinal(nom['v'], 2)}% ({mes_curto(prim['mes'])})",
                 csv_cab=["Mês", "Resultado primário em 12 meses (% do PIB, negativo = déficit)", "Resultado nominal em 12 meses (% do PIB, negativo = déficit)"],
                 csv_linhas=[(m, d3.get(m), d4.get(m)) for m in sorted(set(d3) | set(d4))])
    rows = []
    for rot, d in (("Dívida bruta", dbgg), ("Dívida líquida", dlsp), ("Primário, 12 meses", prim), ("Nominal, 12 meses", nom)):
        rows.append([rot, mes_curtinho(d["mes"]), pct(d["v"], 2), f'{sinal(d["dif12"], 1)} p.p.' if d["dif12"] is not None else "–"])
    tab = card(cab("Últimas leituras", '<span class="src">Fonte: Banco Central</span>') +
               tabela(["Indicador", "Mês", "% do PIB", "Vs. 12m"], rows, ["l", "l", "r", "r"]) +
               '<span class="src">Os resultados fiscais usam sinal de saldo: negativo é déficit, positivo é superávit. Dívida bruta: governo geral; dívida líquida: setor público. A última coluna é a diferença, em pontos percentuais do PIB, para o mesmo mês um ano antes.</span>')
    foc = blocos_focus(B, FOCUS_FISCAL, "O que o mercado espera (Boletim Focus)", " Resultados fiscais: negativo é déficit. Em % do PIB.")
    linha = f'<div class="cols">{tab}{foc}</div>' if foc else tab
    texto = card("<h2>Como ler as contas públicas</h2>"
                 "<p>A <strong>dívida bruta do governo geral</strong> reúne o que o governo federal, o INSS e os governos estaduais e municipais devem. "
                 "A <strong>dívida líquida do setor público</strong> desconta desse total os ativos do setor público, como as reservas internacionais, e por isso costuma ser menor.</p>"
                 "<p>O <strong>resultado primário</strong> é a diferença entre o que o setor público arrecada e o que gasta, sem contar os juros da dívida. "
                 "O <strong>resultado nominal</strong> inclui os juros, e por isso mostra o quanto a dívida cresce por causa do saldo das contas. "
                 "Os dois são somados em 12 meses e divididos pelo PIB do mesmo período, para comparar anos diferentes.</p>"
                 "<p>Os números vêm do Banco Central, que divulga as estatísticas fiscais todo mês, com defasagem de cerca de um mês e meio a dois meses. "
                 "Este portal mostra dados e não opina sobre a política fiscal.</p>")
    reais = ""
    rr = (B.fiscal or {}).get("reais") or {}
    if R and rr.get("dbgg") and rr.get("pib12"):
        # Os dois em reais, lado a lado, com eixo a partir de zero: mostra se o % sobe porque a dívida acelera ou porque o PIB fraqueja.
        dr, pr = {m: v / 1e6 for m, v in rr["dbgg"]}, {m: v / 1e6 for m, v in rr["pib12"]}
        cm2 = sorted(set(dr) & set(pr))
        ult, ant = cm2[-1], mes_antes(cm2[-1], 12)
        g3 = grafico(B, "divida-bruta-reais", "Dívida bruta do governo geral (R$ trilhões)", "Banco Central do Brasil (SGS 13761)",
                     svg_linhas([{"vals": [dr[m] for m in cm2], "cor": "a"}], [mes_curtinho(m) for m in cm2],
                                "Gráfico da dívida bruta do governo geral em reais, em trilhões, mês a mês", zero=True, unidade="R$ trilhões"),
                     ["Mês", "Dívida bruta (R$ trilhões)"], [(m, dr[m]) for m in cm2], "Contas públicas",
                     ultimo=f"R$ {nf(dr[ult], 2)} trilhões ({mes_curto(ult)})",
                     csv_cab=["Mês", "Dívida bruta do governo geral (R$ trilhões, saldo no fim do mês)"], csv_linhas=[(m, round(dr[m], 4)) for m in sorted(dr)])
        g4 = grafico(B, "pib-12-meses-reais", "PIB em 12 meses (R$ trilhões)", "Banco Central do Brasil (SGS 4382)",
                     svg_linhas([{"vals": [pr[m] for m in cm2], "cor": "b"}], [mes_curtinho(m) for m in cm2],
                                "Gráfico do PIB acumulado em 12 meses em reais, em trilhões, mês a mês", zero=True, unidade="R$ trilhões"),
                     ["Mês", "PIB em 12 meses (R$ trilhões)"], [(m, pr[m]) for m in cm2], "Contas públicas",
                     ultimo=f"R$ {nf(pr[ult], 2)} trilhões ({mes_curto(ult)})",
                     csv_cab=["Mês", "PIB acumulado nos últimos 12 meses (R$ trilhões, valores correntes)"], csv_linhas=[(m, round(pr[m], 4)) for m in sorted(pr)])
        comp = ""
        if ant in dr and ant in pr:
            vd, vp = (dr[ult] / dr[ant] - 1) * 100, (pr[ult] / pr[ant] - 1) * 100
            comp = (f'<p>Nos 12 meses até {mes_nome(ult)}, a dívida bruta passou de R$ {nf(dr[ant], 2)} trilhões para R$ {nf(dr[ult], 2)} trilhões '
                    f'(<strong>{pct_sinal(vd, 1)}</strong>), e o PIB de 12 meses, de R$ {nf(pr[ant], 2)} trilhões para R$ {nf(pr[ult], 2)} trilhões '
                    f'(<strong>{pct_sinal(vp, 1)}</strong>). '
                    + ("Como a dívida cresceu mais rápido que o PIB, a relação subiu." if vd > vp + 0.05 else
                       "Como o PIB cresceu mais rápido que a dívida, a relação caiu." if vp > vd + 0.05 else
                       "Os dois cresceram no mesmo ritmo, e a relação ficou parada.") + "</p>")
        reais = (card("<h2>Dívida e PIB em reais, mês a mês</h2>" + comp +
                      '<p class="small">Os dois estão em valores correntes, sem descontar a inflação, por isso as duas linhas tendem a subir. '
                      'O que decide a relação dívida/PIB é qual das duas sobe mais rápido. O PIB de cada mês é a soma dos 12 meses anteriores, '
                      'o mesmo que o Banco Central usa para calcular o percentual.</p>')
                 + f'<div class="cols">{g3}{g4}</div>')
    corpo = f'{hero}{conta}<div class="tiles">{"".join(tiles)}</div><div class="cols">{g1}{g2}</div>{linha}{reais}{texto}'
    return pagina(B, "/contas-publicas/", f"Contas públicas: dívida bruta de {pct(dbgg['v'], 1)} do PIB e resultado fiscal em 12 meses",
                  f"Dívida bruta de {pct(dbgg['v'], 1)} do PIB em {mes_nome(dbgg['mes'])} e {resultado_txt(prim['v'])} no resultado primário em 12 meses. "
                  "Dívida líquida, resultado nominal e projeções do Focus, com dados do Banco Central.",
                  corpo, "/contas-publicas/", [(None, "Contas públicas")])


def legenda_linhas(*itens) -> str:
    """Legenda de gráfico de linhas: itens (cor 'a'|'b'|'m', texto), na mesma ordem das séries."""
    cores = {"a": "var(--eco)", "b": "var(--eco2)", "m": "var(--muted)"}
    return '<div class="leg">' + "".join(f'<span><i style="background:{cores[c]}"></i>{t}</span>' for c, t in itens) + "</div>"


def colunas(blocos) -> str:
    """Blocos em pares lado a lado (um bloco sobrando fica sozinho)."""
    blocos = [b for b in blocos if b]
    return "".join(f'<div class="cols">{"".join(blocos[k:k + 2])}</div>' if len(blocos[k:k + 2]) == 2 else blocos[k] for k in range(0, len(blocos), 2))


def fim_do_mes(m: str) -> dt.date:
    a, n = int(m[:4]), int(m[5:])
    return dt.date(a + n // 12, n % 12 + 1, 1) - dt.timedelta(days=1)


def card_credito_inicio(B: Base) -> str:
    if not B.tem_credito:
        return ""
    c = B.cred_stats()
    jl, ip = c["juros_livre_pf"], c["inad_pf"]
    return card('<span class="eyebrow">Crédito</span><h2>Juros e inadimplência das famílias</h2>'
                f'<p>O crédito livre para pessoas físicas custava <strong>{pct(jl["v"], 1)} ao ano</strong> em {mes_nome(jl["mes"])}, '
                f'e a inadimplência das pessoas físicas era de <strong>{pct(ip["v"], 1)}</strong> da carteira.</p>'
                '<p><a href="/credito/">Ver juros, inadimplência, endividamento e comprometimento da renda →</a></p>')


def card_ibge_inicio(B: Base) -> str:
    S = B.ibge_series()
    partes = []
    for k, verbos in (("ind", ("cresceu", "recuou")), ("var", ("cresceu", "recuou"))):
        if k in S:
            u = B.ibge_ult(S[k]["med"])
            partes.append(f'{S[k]["sujeito"]} {verbo_var(u["mm"], 1, *verbos)} em {mes_nome(u["mes"])} frente ao mês anterior.')
    if not partes:
        return ""
    return card('<span class="eyebrow">Indústria e varejo</span><h2>Os dados mensais que saem antes do PIB</h2>'
                f'<p>{" ".join(partes)}</p><p><a href="/industria-e-varejo/">Ver produção industrial e vendas no varejo →</a></p>')


def pg_credito(B: Base) -> str:
    c = B.cred_stats()
    jl, jp, ip, il, en, co = (c[k] for k in ("juros_livre_pf", "juros_pf", "inad_pf", "inad_livre_pf", "endividamento", "comprometimento"))
    lede = (f'A taxa média de juros do crédito livre para pessoas físicas ficou em <strong>{pct(jl["v"], 1)} ao ano</strong> em {mes_nome(jl["mes"])}, '
            f'e a inadimplência da carteira de pessoas físicas, em <strong>{pct(ip["v"], 1)}</strong>. '
            f'As famílias deviam ao sistema financeiro o equivalente a <strong>{pct(en["v"], 1)} da renda de 12 meses</strong> '
            f'e usavam <strong>{pct(co["v"], 1)} da renda mensal</strong> no pagamento de dívidas'
            + ("" if en["mes"] == jl["mes"] else f' (dados de {mes_nome(en["mes"])})') + ".")
    hero = card('<span class="eyebrow">Crédito</span><h1>Crédito e inadimplência das famílias brasileiras</h1>' f'<p class="lede">{lede}</p>')

    def tl(rot, d, un, cor):
        extra = chg(d["dif12"], 1, " p.p.", " em 12 meses") if d["dif12"] is not None else ""
        return tile(f'{rot} · {mes_curtinho(d["mes"])}', nf(d["v"], 1), un, extra, cor)
    tiles = [tl("Juros do crédito livre", jl, "% ao ano", "a"), tl("Inadimplência PF", ip, "% da carteira", "b"),
             tl("Endividamento", en, "% da renda", "k"), tl("Comprometimento", co, "% da renda", "g")]

    djl, djp, dip, dil = dict(jl["serie"]), dict(jp["serie"]), dict(ip["serie"]), dict(il["serie"])
    sel = lambda m: B.selic_em(fim_do_mes(m))
    cm = sorted(set(djl) & set(djp))[-60:]
    g1 = grafico(B, "juros-credito-familias", "Juros do crédito às famílias e a Selic (% ao ano)", F_CRED_JUROS,
                 svg_linhas([{"vals": [djl[m] for m in cm], "cor": "b"}, {"vals": [djp[m] for m in cm], "cor": "a"},
                             {"vals": [sel(m) for m in cm], "cor": "m", "tracejada": True}], [mes_curtinho(m) for m in cm],
                            "Gráfico da taxa média de juros do crédito livre às pessoas físicas, do crédito total às pessoas físicas e da meta da Selic, em % ao ano, nos últimos 60 meses", zero=True, unidade="% ao ano"),
                 ["Mês", "Crédito livre PF", "Crédito PF total", "Meta da Selic"], [(m, djl[m], djp[m], sel(m)) for m in cm], "Crédito", casas=1,
                 legenda=legenda_linhas(("b", "Crédito livre (PF)"), ("a", "Crédito total (PF)"), ("m", "Meta da Selic")),
                 nota='<p class="small">Taxa média das operações contratadas no mês, em % ao ano. O crédito livre tem juros de mercado (cartão, cheque especial, crédito pessoal); a Selic é a meta no fim do mês.</p>',
                 ultimo=f"crédito livre {pct(jl['v'], 1)} ao ano ({mes_curto(jl['mes'])}); Selic {pct(sel(jl['mes']), 2)}",
                 csv_cab=["Mês", "Juros do crédito livre às pessoas físicas (% ao ano)", "Juros do crédito às pessoas físicas, total (% ao ano)", "Meta da Selic no fim do mês (% ao ano)"],
                 csv_linhas=[(m, djl.get(m), djp.get(m), sel(m)) for m in sorted(set(djl) | set(djp))])
    ci = sorted(set(dip) & set(dil))[-60:]
    g2 = grafico(B, "inadimplencia-familias", "Inadimplência das pessoas físicas (% da carteira)", F_CRED_INAD,
                 svg_linhas([{"vals": [dil[m] for m in ci], "cor": "b"}, {"vals": [dip[m] for m in ci], "cor": "a"}], [mes_curtinho(m) for m in ci],
                            "Gráfico da inadimplência da carteira de crédito das pessoas físicas, total e de crédito livre, em % da carteira, nos últimos 60 meses", unidade="% da carteira"),
                 ["Mês", "Crédito livre PF (%)", "Crédito PF total (%)"], [(m, dil[m], dip[m]) for m in ci], "Crédito", casas=1,
                 legenda=legenda_linhas(("b", "Crédito livre (PF)"), ("a", "Crédito total (PF)")),
                 nota='<p class="small">Parcela da carteira com atraso de mais de 90 dias.</p>',
                 ultimo=f"total {pct(ip['v'], 1)}; crédito livre {pct(il['v'], 1)} ({mes_curto(ip['mes'])})",
                 csv_cab=["Mês", "Inadimplência do crédito livre às pessoas físicas (% da carteira)", "Inadimplência do crédito às pessoas físicas, total (% da carteira)"],
                 csv_linhas=[(m, dil.get(m), dip.get(m)) for m in sorted(set(dip) | set(dil))])

    def uma(slug, titulo, fonte, d, unid, nota, cabc, csvc, cor="a"):
        s60 = d["serie"][-60:]
        return grafico(B, slug, titulo, fonte,
                       svg_linhas([{"vals": [v for _, v in s60], "cor": cor}], [mes_curtinho(m) for m, _ in s60], f"Gráfico de {titulo.lower()}, nos últimos 60 meses", unidade=unid),
                       ["Mês", cabc], s60, "Crédito", casas=1, nota=nota, ultimo=f"{pct(d['v'], 1)} ({mes_curto(d['mes'])})",
                       csv_cab=["Mês", csvc], csv_linhas=d["serie"])
    g3 = uma("endividamento-familias", "Endividamento das famílias (% da renda)", F_CRED_ENDIV, en, "% da renda de 12 meses",
             '<p class="small">Dívidas das famílias com o sistema financeiro, inclusive financiamento imobiliário, em relação à renda dos últimos 12 meses. Com ajuste sazonal.</p>',
             "Endividamento (%)", "Endividamento das famílias com o sistema financeiro (% da renda acumulada em 12 meses, com ajuste sazonal)")
    g4 = uma("comprometimento-renda", "Comprometimento da renda das famílias (%)", F_CRED_COMP, co, "% da renda mensal",
             '<p class="small">Pagamentos esperados de juros e principal das dívidas, em relação à renda mensal. Média móvel trimestral, com ajuste sazonal.</p>',
             "Comprometimento (%)", "Comprometimento de renda das famílias com o serviço da dívida (% da renda mensal, média móvel trimestral, com ajuste sazonal)", "b")

    rows = []
    for rot, d in (("Juros, crédito livre (% a.a.)", jl), ("Juros, crédito total (% a.a.)", jp), ("Inadimplência, total", ip), ("Inadimplência, crédito livre", il),
                   ("Endividamento", en), ("Comprometimento", co)):
        rows.append([rot, mes_curtinho(d["mes"]), nf(d["v"], 1), f'{sinal(d["dif12"], 1)} p.p.' if d["dif12"] is not None else "–"])
    tab = card(cab("Últimas leituras", '<span class="src">Fonte: Banco Central</span>') +
               tabela(["Indicador", "Mês", "Valor (%)", "Vs. 12m"], rows, ["l", "l", "r", "r"]) +
               '<span class="src">Todas as pessoas físicas, sem contar empresas. A última coluna é a diferença, em pontos percentuais, para o mesmo mês um ano antes.</span>')
    texto = card("<h2>Como ler os números do crédito</h2>"
                 "<p>Os <strong>juros</strong> são a taxa média cobrada nas operações contratadas no mês, em % ao ano. O <strong>crédito livre</strong> é o que os bancos precificam livremente (cartão de crédito, cheque especial, crédito pessoal, financiamento de veículos); "
                 "o crédito direcionado, como o financiamento imobiliário e o rural, tem regras e taxas próprias e não entra aí. Os juros do crédito livre ficam bem acima da Selic porque somam o custo do dinheiro para o banco, o risco de calote e a margem da instituição.</p>"
                 "<p>A <strong>inadimplência</strong> é a parcela da carteira de crédito com atraso de mais de 90 dias. "
                 "O <strong>endividamento</strong> compara o saldo das dívidas com a renda das famílias nos últimos 12 meses, e o <strong>comprometimento de renda</strong> mostra quanto da renda mensal vai para pagar juros e parte do principal. "
                 "Os dois últimos usam ajuste sazonal e saem com mais defasagem, de até oito semanas.</p>"
                 '<p>O Banco Central divulga as estatísticas de crédito todo mês. Para acompanhar a Selic, veja <a href="/juros/">Juros e Copom</a>. '
                 "Este portal mostra dados e não é recomendação de crédito nem de investimento.</p>")
    foc = blocos_focus(B, {k: FOCUS_PRINCIPAL[k] for k in ("Selic", "IPCA")}, "O que o mercado espera para a Selic e a inflação (Boletim Focus)")
    corpo = f'{hero}<div class="tiles">{"".join(tiles)}</div>{juros_chamada(B)}{colunas([g1, g2, g3, g4])}{colunas([tab, foc])}{texto}'
    return pagina(B, "/credito/", f"Crédito e inadimplência das famílias: juros de {pct(jl['v'], 1)} ao ano no crédito livre",
                  f"Juros do crédito livre de {pct(jl['v'], 1)} ao ano e inadimplência de {pct(ip['v'], 1)} entre pessoas físicas em {mes_nome(jl['mes'])}. "
                  "Endividamento e comprometimento da renda das famílias, com dados do Banco Central.",
                  corpo, "/credito/", [(None, "Crédito")])


def pg_ind_var(B: Base) -> str:
    S = B.ibge_series()
    U = {k: B.ibge_ult(S[k]["med"]) for k in S}
    lede = []
    for k, verbos in (("ind", ("cresceu", "recuou")), ("var", ("cresceu", "recuou"))):
        if k not in S:
            continue
        u = U[k]
        t = f'{S[k]["sujeito"]} <strong>{verbo_var(u["mm"], 1, *verbos)}</strong> em {mes_nome(u["mes"])} frente ao mês anterior (com ajuste sazonal)'
        if u["yoy"] is not None:
            ref = f'{MESES[int(u["mes"][5:]) - 1]} de {int(u["mes"][:4]) - 1}'
            t += (f' e ficou no mesmo nível de {ref}' if round(abs(u["yoy"]), 1) == 0
                  else f' e ficou {nf(abs(u["yoy"]), 1)}% {"acima" if u["yoy"] > 0 else "abaixo"} do nível de {ref}')
        lede.append(t + ".")
    h1 = ("Produção industrial e vendas no varejo: os dados que saem antes do PIB" if "ind" in S and "var" in S
          else "Produção industrial do Brasil: um dado que sai antes do PIB" if "ind" in S else "Vendas no varejo do Brasil: um dado que sai antes do PIB")
    hero = card(f'<span class="eyebrow">Indústria e varejo</span><h1>{h1}</h1><p class="lede">{" ".join(lede)}</p>')

    tiles, cores = [], iter("abkg")
    for k in ("ind", "var") if ("ind" in S or "var" in S) else ("amp",):   # o ampliado aparece nos gráficos e na tabela
        if k not in S:
            continue
        u = U[k]
        tiles.append(tile(f'{S[k]["curto"]} vs. mês anterior · {mes_curtinho(u["mes"])}', sinal(u["mm"], 1), "%", '<span class="chg flat">● com ajuste sazonal</span>', next(cores)))
        if u["yoy"] is not None:
            tiles.append(tile(f'{S[k]["curto"]} vs. mesmo mês · {mes_curtinho(u["mes"])}', sinal(u["yoy"], 1), "%", "", next(cores)))

    def dic(k, med):
        return dict((m, float(x)) for m, x in S[k]["med"].get(med) or [])
    cor = {"ind": "a", "var": "b", "amp": "m"}
    graf = []

    def linhas(slug, titulo, med, unid, nota, cab_csv, aria, zero, casas, suf="", fontes_k=None):
        ks = [k for k in (fontes_k or S) if dic(k, med)]
        if not ks:
            return
        ds = {k: dic(k, med) for k in ks}
        cm = sorted(set.intersection(*[set(d) for d in ds.values()]))[-36:]
        if len(cm) < 3:
            return
        todos = sorted(set().union(*[set(d) for d in ds.values()]))
        fonte = "; ".join(f for k, f in (("ind", F_PIM), ("var", F_PMC), ("amp", F_PMC_AMP)) if k in ks)
        graf.append(grafico(B, slug, titulo, fonte,
                            svg_linhas([{"vals": [ds[k][m] for m in cm], "cor": cor[k], "tracejada": k == "amp"} for k in ks], [mes_curtinho(m) for m in cm], aria, zero=zero, unidade=unid),
                            ["Mês"] + [S[k]["curto"] for k in ks], [(m, *[ds[k][m] for k in ks]) for m in cm], "Indústria e varejo", casas=casas,
                            legenda=legenda_linhas(*[(cor[k], S[k]["nome"]) for k in ks]) if len(ks) > 1 else "", nota=nota,
                            ultimo="; ".join(f"{S[k]['curto'].lower()} {nf(ds[k][max(ds[k])], casas)}{suf} ({mes_curto(max(ds[k]))})" for k in ks),
                            csv_cab=["Mês"] + [f"{S[k]['nome']} ({cab_csv})" for k in ks], csv_linhas=[(m, *[ds[k].get(m) for k in ks]) for m in todos]))
    linhas("industria-varejo-indice", "Produção industrial e vendas no varejo: índice", "sa", "Índice (2022 = 100)",
           '<p class="small">Índice com ajuste sazonal, base 2022 = 100, nos últimos 36 meses. Acima de 100, o nível está acima da média de 2022.</p>',
           "índice 2022=100, com ajuste sazonal", "Gráfico dos índices de produção industrial e de vendas no varejo, com ajuste sazonal, base 2022 igual a 100, nos últimos 36 meses", False, 1)
    linhas("industria-varejo-12m", "Variação contra o mesmo mês do ano anterior", "yoy", "% sobre o mesmo mês do ano anterior",
           '<p class="small">Compara cada mês com o mesmo mês um ano antes, sem ajuste sazonal. Abaixo de zero, o mês foi pior que o de um ano atrás.</p>',
           "% sobre o mesmo mês do ano anterior", "Gráfico da variação da produção industrial e das vendas no varejo contra o mesmo mês do ano anterior, nos últimos 36 meses", True, 1, "%")

    def barras(k, slug, titulo, aria):
        if k not in S:
            return
        d = dic(k, "mm")
        ms = sorted(d)[-24:]
        u = U[k]
        graf.append(grafico(B, slug, titulo, S[k]["fonte"],
                            svg_barras([d[m] for m in ms], [mes_curtinho(m) for m in ms], aria, unidade="% sobre o mês anterior"),
                            ["Mês", "Vs. mês anterior (%)"], [(m, d[m]) for m in ms], "Indústria e varejo", casas=1,
                            nota='<p class="small">Em %, com ajuste sazonal, comparando cada mês com o anterior. Os dois últimos anos.</p>',
                            ultimo=f"{mes_curto(u['mes'])}: {sinal(u['mm'], 1)}%", csv_cab=["Mês", f"{S[k]['nome']}: variação sobre o mês anterior, com ajuste sazonal (%)"],
                            csv_linhas=[(m, v) for m, v in sorted(d.items())]))
    barras("ind", "producao-industrial-mensal", "Produção industrial: variação sobre o mês anterior", "Gráfico de barras da variação mensal da produção industrial, com ajuste sazonal, nos últimos 24 meses")
    barras("var", "varejo-mensal", "Vendas no varejo: variação sobre o mês anterior", "Gráfico de barras da variação mensal do volume de vendas no varejo, com ajuste sazonal, nos últimos 24 meses")
    linhas("industria-varejo-acumulado", "Acumulado em 12 meses", "a12", "% acumulado em 12 meses",
           '<p class="small">Variação do volume nos últimos 12 meses contra os 12 meses anteriores: mostra a tendência, sem o ruído de cada mês.</p>',
           "% acumulado em 12 meses", "Gráfico da variação acumulada em 12 meses da produção industrial e das vendas no varejo, nos últimos 36 meses", True, 1, "%")

    rows = []
    for k in S:
        u = U[k]
        rows.append([S[k]["curto"], mes_curtinho(u["mes"]), pct_sinal(u["mm"]), pct_sinal(u["yoy"]), pct_sinal(u["a12"])])
    tab = card(cab("Últimas leituras", '<span class="src">Fonte: IBGE</span>') +
               tabela(["Indicador", "Mês", "Vs. mês ant.", "Vs. mesmo mês", "12 meses"], rows, ["l", "l", "r", "r", "r"]) +
               '<span class="src">Volume físico (produção) e volume de vendas, sem efeito de preços. A variação sobre o mês anterior usa série com ajuste sazonal; as demais comparam com o mesmo período do ano anterior.</span>')
    texto = card("<h2>Como ler a indústria e o varejo</h2>"
                 "<p>A <strong>produção industrial</strong> vem da Pesquisa Industrial Mensal do IBGE e mede o volume produzido pela indústria extrativa e de transformação. "
                 "O <strong>volume de vendas do varejo</strong> vem da Pesquisa Mensal de Comércio, que acompanha lojas e supermercados descontando a inflação; "
                 "o <strong>varejo ampliado</strong> acrescenta veículos, motos, partes e peças, material de construção e atacado de alimentos, bebidas e fumo.</p>"
                 "<p>Os dois saem cerca de um mês e meio depois do mês de referência, bem antes do PIB trimestral, e por isso servem de pista sobre o que o PIB vai mostrar. "
                 "O <strong>ajuste sazonal</strong> tira o efeito de épocas do ano, como o Natal ou as férias coletivas, para comparar um mês com o anterior.</p>"
                 '<p>Para o quadro completo, veja <a href="/atividade/">PIB e IBC-Br</a>. Este portal mostra dados e não faz recomendação de investimento.</p>')
    corpo = f'{hero}<div class="tiles">{"".join(tiles)}</div>{colunas(graf + [tab])}{texto}'
    partes = [(S[k]["nome"].lower(), U[k]) for k in ("ind", "var") if k in S] or [(S["amp"]["nome"].lower(), U["amp"])]
    titulo = " e ".join(f"{n} {sinal(u['mm'], 1)}% em {MESES[int(u['mes'][5:]) - 1]}" for n, u in partes)
    desc = " e ".join(f"{n} {sinal(u['mm'], 1)}% sobre o mês anterior em {mes_nome(u['mes'])}" for n, u in partes)
    return pagina(B, "/industria-e-varejo/", titulo[0].upper() + titulo[1:],
                  desc[0].upper() + desc[1:] + " (com ajuste sazonal). Dados do IBGE, com gráficos, tabelas e CSV.",
                  corpo, "/industria-e-varejo/", [(None, "Indústria e varejo")])


def pg_cambio(B: Base) -> str:
    c = B.cambio_stats()
    dia = c["dia"]
    lede = f'O dólar fechou a <strong>R$ {nf(c["ult"], 2)}</strong> em {data_br(c["data"])} (cotação de venda do Banco Central)'
    if dia is not None:
        lede += f', {verbo_var(dia, 2, "em alta de", "em queda de").replace("ficou estável", "estável")} no dia'
    lede += "."
    if c["ano"] is not None and c["a12"] is not None:
        lede += f' No ano, {verbo_var(c["ano"], 1, "alta de", "queda de").replace("ficou estável", "variação nula")}; em 12 meses, {verbo_var(c["a12"], 1, "alta de", "queda de").replace("ficou estável", "variação nula")}.'
    hero = card('<span class="eyebrow">Câmbio</span><h1>Dólar hoje e histórico: último fechamento e variação</h1>' f'<p class="lede">{lede}</p>')
    tiles = [tile("Dólar (venda)", f'R$ {nf(c["ult"], 2)}', "", chg(dia, 2, "%", " no dia") if dia is not None else "", "a")]
    for rot, k, cor in (("No mês", "mes", "b"), ("No ano", "ano", "k"), ("Em 12 meses", "a12", "g")):
        if c[k] is not None:
            tiles.append(tile(rot, sinal(c[k], 2), "%", "", cor))
    s12 = c["serie12"]
    g1 = grafico(B, "dolar-diario", "Dólar nos últimos 12 meses", F_CAMBIO,
                 svg_linhas([{"vals": [v for _, v in s12], "cor": "a"}], [mes_curtinho(x.strftime("%Y-%m")) for x, _ in s12],
                            "Gráfico da cotação de venda do dólar em reais nos últimos 12 meses", unidade="R$ por US$"),
                 ["Data", "Dólar venda (R$ por US$)"], [(x.isoformat(), v) for x, v in s12], "Câmbio",
                 nota=f'<p class="small">Cotação de venda, em R$ por US$, a cada dia útil. Mínima em 12 meses: R$ {nf(c["min12"], 2)}; máxima: R$ {nf(c["max12"], 2)}.</p>',
                 ultimo=f"{data_br(c['data'])}: R$ {nf(c['ult'], 2)}",
                 csv_cab=["Data", "Dólar venda (R$ por US$)"], csv_linhas=[(a, float(v)) for a, v in B.cambio["diario"]])
    m = c["mensal"]
    g2 = grafico(B, "dolar-mensal", "Dólar desde 2016 (média mensal)", F_CAMBIO,
                 svg_linhas([{"vals": [v for _, v in m], "cor": "b"}], [mes_curtinho(x) for x, _ in m],
                            "Gráfico da média mensal da cotação do dólar em reais desde 2016", unidade="R$ por US$ (média do mês)"),
                 ["Mês", "Média do mês (R$ por US$)"], m, "Câmbio",
                 nota='<p class="small">Média das cotações de venda de cada mês, em R$ por US$.</p>',
                 ultimo=f"{mes_nome(m[-1][0])}: R$ {nf(m[-1][1], 2)} (média)",
                 csv_cab=["Mês", "Média do mês (R$ por US$)", "Fechamento do mês (R$ por US$)"],
                 csv_linhas=[(a, float(b), float(f)) for a, b, f in B.cambio["mensal"]]) if len(m) >= 24 else ""
    graficos = f'<div class="cols">{g1}{g2}</div>' if g2 else g1
    rows = [[data_br(x), nf(v, 2), chg(vr, 2, "%") if vr is not None else "–"] for x, v, vr in c["linhas"]]
    tab = card(cab("Últimas cotações", '<span class="src">Fonte: Banco Central</span>') +
               tabela(["Data", "Venda (R$)", "No dia"], rows, ["l", "r", "r"]))
    foc = ""
    anos = [a for a in (B.hoje.year, B.hoje.year + 1) if focus_item(B, "Câmbio", a)]
    if anos:
        frows = []
        for a in anos:
            it = focus_item(B, "Câmbio", a)
            frows.append([str(a), f'R$ {nf(it["mediana"], 2)}', pct_sinal(var_pct(it["mediana"], c["ult"]), 1),
                          chg(it["mediana"] - it["semana_anterior"], 2, "") if it.get("semana_anterior") is not None else "–"])
        dfoc = data_br(dt.date.fromisoformat(B.focus["data"]))
        foc = card(cab("O que o mercado espera (Boletim Focus)") +
                   tabela(["Fim de", "Mediana", "Vs. atual", "Semana"], frows, ["l", "r", "r", "r"]) +
                   f'<span class="src">Mediana das projeções do mercado para o câmbio ao fim de cada ano, em R$ por US$ (posição de {dfoc}). "Vs. atual" compara com o último fechamento; "Semana" é a variação da projeção desde o boletim anterior. Fonte: Banco Central.</span>')
    linha = f'<div class="cols">{tab}{foc}</div>' if foc else tab
    texto = card("<h2>Como ler a cotação do dólar</h2>"
                 "<p>A série desta página é a <strong>cotação de venda do dólar</strong> calculada pelo Banco Central a partir do Sistema PTAX, uma por dia útil, "
                 "e é a referência usada em contratos e relatórios. O site atualiza os números quando o Banco Central os divulga.</p>"
                 "<p>Aplicativos e corretoras mostram a cotação em tempo real, que muda a cada segundo e pode ficar diferente do fechamento do Banco Central. "
                 "Variações de poucos centavos no dia fazem parte da oscilação normal do mercado.</p>"
                 '<p>O dólar também mexe com os <a href="https://investimentoemnumeros.com.br/bdrs/" data-goatcounter-click="continue/economia-investimento">BDRs</a>, '
                 'os recibos de ações estrangeiras negociados na B3: como são cotados em reais, o preço acompanha a ação lá fora e a variação do câmbio.</p>'
                 "<p>As projeções são do Boletim Focus e refletem a opinião média de instituições financeiras; não são garantia do que vai acontecer. "
                 "Este portal mostra dados e não recomenda compra ou venda de moeda.</p>")
    corpo = f'{hero}<div class="tiles">{"".join(tiles)}</div>{graficos}{linha}{texto}'
    return pagina(B, "/cambio/", f"Dólar hoje: R$ {nf(c['ult'], 2)} no último fechamento ({data_br(c['data'])}) e histórico",
                  f"Dólar a R$ {nf(c['ult'], 2)} no fechamento de {data_br(c['data'])}. Cotação de venda do Banco Central, variação no dia, no mês e em 12 meses, histórico desde 2016 e projeções do Boletim Focus.",
                  corpo, "/cambio/", [(None, "Câmbio")])


def pg_atividade(B: Base) -> str:
    r = B.pib_ref() if B.tem_pib else None
    i = B.ibc_stats() if B.tem_ibc else None
    lede = []
    if r:
        t = f'O PIB do Brasil <strong>{verbo_var(r["qoq"], 1)}</strong> no {rot_tri(r["t"], True)} em relação ao trimestre anterior (com ajuste sazonal)'
        if r.get("yoy") is not None:
            t += f' e {verbo_var(r["yoy"], 1, "avançou", "recuou")} na comparação com o mesmo trimestre de {int(r["t"][:4]) - 1}'
        lede.append(t + ".")
    if i:
        lede.append(f'O IBC-Br, indicador mensal do Banco Central, <strong>{verbo_var(i["mm"], 1, "subiu", "caiu")}</strong> em {mes_nome(i["mes"])} frente ao mês anterior (com ajuste sazonal).')
    hero = card('<span class="eyebrow">Atividade econômica</span><h1>PIB e IBC-Br: o ritmo da economia brasileira</h1>' f'<p class="lede">{" ".join(lede)}</p>')
    tiles = []
    if r:
        tiles.append(tile("PIB vs. trimestre anterior", sinal(r["qoq"], 1), "%", f'<span class="chg flat">● {rot_tri(r["t"])}, com ajuste sazonal</span>', "a"))
        if r.get("yoy") is not None:
            tiles.append(tile("PIB vs. mesmo trimestre", sinal(r["yoy"], 1), "%", "", "b"))
        if r.get("a4") is not None:
            tiles.append(tile("PIB em 4 trimestres", sinal(r["a4"], 1), "%", "", "k"))
    if i:
        tiles.append(tile(f"IBC-Br em {MES_CURTO[int(i['mes'][5:]) - 1]}", sinal(i["mm"], 1), "%", '<span class="chg flat">● vs. mês anterior</span>', "g"))
        if len(tiles) < 4 and i["a12"] is not None:
            tiles.append(tile("IBC-Br em 12 meses", sinal(i["a12"], 1), "%", "", "k"))
    graf = []
    if r:
        u12 = [x for x in B.pib if x.get("qoq") is not None][-12:]
        graf.append(grafico(B, "pib-trimestral", "PIB: variação sobre o trimestre anterior", F_PIB,
                            svg_barras([x["qoq"] for x in u12], [rot_tri(x["t"]) for x in u12], "Gráfico de barras da variação trimestral do PIB, com ajuste sazonal, nos últimos 12 trimestres", unidade="% sobre o trimestre anterior"),
                            ["Trimestre", "Vs. trim. anterior (%)"], [(rot_tri(x["t"], True), x["qoq"]) for x in u12], "Atividade",
                            nota='<p class="small">Em %, com ajuste sazonal, comparando cada trimestre com o anterior.</p>',
                            ultimo=f"{rot_tri(r['t'], True)}: {sinal(r['qoq'], 1)}%",
                            csv_cab=["Trimestre", "Variação sobre o trimestre anterior, com ajuste sazonal (%)", "Variação sobre o mesmo trimestre do ano anterior (%)", "Variação acumulada em 4 trimestres (%)"],
                            csv_linhas=[(chave_tri(x["t"]), x.get("qoq"), x.get("yoy"), x.get("a4")) for x in B.pib]))
    if i:
        s36 = i["sa"][-36:]
        nsa = {m: v for m, v in B.ibc["nsa"]}
        graf.append(grafico(B, "ibcbr", "IBC-Br: nível da atividade", F_IBC,
                            svg_linhas([{"vals": [v for _, v in s36], "cor": "a"}], [mes_curtinho(m) for m, _ in s36], "Gráfico do índice IBC-Br com ajuste sazonal nos últimos 36 meses", unidade="Índice, com ajuste sazonal"),
                            ["Mês", "IBC-Br (índice)"], s36, "Atividade",
                            nota='<p class="small">Índice com ajuste sazonal, nos últimos 36 meses. O IBC-Br é uma aproximação mensal do PIB; o que importa é a direção, não o valor absoluto.</p>',
                            ultimo=f"{mes_nome(i['mes'])}: {nf(s36[-1][1], 2)}",
                            csv_cab=["Mês", "IBC-Br com ajuste sazonal (índice)", "IBC-Br sem ajuste sazonal (índice)"],
                            csv_linhas=[(m, float(v), float(nsa[m]) if m in nsa else None) for m, v in i["sa"]]))
    graficos = f'<div class="cols">{"".join(graf)}</div>' if len(graf) == 2 else "".join(graf)
    tabs = []
    if r:
        def cel(v, forte=False):
            if v is None:
                return "–"
            c = chg(v, 1, "%")
            return f"<strong>{c}</strong>" if forte else c
        ult8 = [y for y in B.pib if y.get("qoq") is not None][-8:][::-1]
        rows = [[(f"<strong>{rot_tri(x['t'])}</strong>" if k == 0 else rot_tri(x["t"])),
                 cel(x.get("qoq"), k == 0), cel(x.get("yoy"), k == 0), cel(x.get("a4"), k == 0)] for k, x in enumerate(ult8)]
        ano_ant = int(r["t"][:4]) - 1
        q = int(r["t"][4:])
        ex = (f'<p class="small">Exemplo com o dado mais recente, o {rot_tri(r["t"], True)}: o PIB <strong>{verbo_var(r["qoq"], 1)}</strong> '
              f'em relação ao {q - 1 if q > 1 else 4}º trimestre de {r["t"][:4] if q > 1 else ano_ant}')
        if r.get("yoy") is not None:
            ex += f', {verbo_var(r["yoy"], 1, "avançou", "recuou")} em relação ao {q}º trimestre de {ano_ant}'
        if r.get("a4") is not None:
            ex += f' e, somados os últimos 4 trimestres, {verbo_var(r["a4"], 1, "subiu", "caiu")} frente aos 4 anteriores'
        ex += ".</p>"
        legenda = ('<ul class="plain small"><li><strong>Contra o trimestre anterior:</strong> mostra o ritmo mais recente. Usa série com ajuste sazonal, que tira o efeito de épocas do ano (como o Natal na produção e nas vendas).</li>'
                   '<li><strong>Contra o mesmo trimestre do ano passado:</strong> compara com a mesma época de um ano atrás, por isso não sofre efeito de estação.</li>'
                   '<li><strong>Acumulado em 4 trimestres:</strong> soma o último ano inteiro frente ao ano anterior. É o número usado quando se diz "a economia cresceu X% no ano".</li></ul>')
        tabs.append(card(cab("PIB por trimestre", '<span class="src">Fonte: IBGE</span>') +
                         tabela(["Trimestre", "Contra o trimestre anterior", "Contra o mesmo trimestre do ano passado", "Acumulado em 4 trimestres"], rows, ["l", "r", "r", "r"]).replace("<table>", '<table class="tab-comp">', 1) +
                         legenda + ex +
                         '<span class="src">Variações do PIB em volume (descontada a inflação). Setas só indicam o sentido da variação.</span>'))
    if i:
        rows = [[mes_nome(m), nf(v, 1), pct_sinal(vr)] for m, v, vr in i["linhas"]]
        tabs.append(card(cab("IBC-Br mês a mês", '<span class="src">Fonte: Banco Central</span>') +
                         tabela(["Mês", "Índice", "Vs. mês anterior"], rows, ["l", "r", "r"]) +
                         '<span class="src">Série com ajuste sazonal.</span>'))
    tab = f'<div class="cols">{"".join(tabs)}</div>' if len(tabs) == 2 else "".join(tabs)
    foc = ""
    anos = [a for a in (B.hoje.year, B.hoje.year + 1) if focus_item(B, "PIB Total", a)]
    if anos:
        frows = []
        for a in anos:
            it = focus_item(B, "PIB Total", a)
            frows.append([str(a), pct(it["mediana"], 2), chg(it["mediana"] - it["semana_anterior"], 2, "") if it.get("semana_anterior") is not None else "–"])
        foc = card(cab("O que o mercado espera para o PIB (Boletim Focus)") + tabela(["Ano", "Crescimento esperado", "Semana"], frows, ["l", "r", "r"]) +
                   f'<span class="src">Mediana das projeções do mercado (posição de {data_br(dt.date.fromisoformat(B.focus["data"]))}). Fonte: Banco Central.</span>')
    texto = card("<h2>Como ler os indicadores de atividade</h2>"
                 "<p>O <strong>PIB</strong> é a soma de tudo o que a economia produz, medido pelo IBGE a cada trimestre. "
                 "As variações em volume descontam a inflação, e o ajuste sazonal tira o efeito de épocas do ano em que a produção costuma subir ou cair.</p>"
                 "<p>O <strong>IBC-Br</strong> é um índice mensal do Banco Central que reúne dados de agropecuária, indústria, serviços e impostos para estimar o ritmo da economia. "
                 "Serve de termômetro antes de o PIB sair, mas não é a medida oficial e pode ser diferente do PIB do IBGE.</p>"
                 + ('<p>Os dados mensais de <a href="/industria-e-varejo/">produção industrial e vendas no varejo</a>, do IBGE, também saem antes do PIB.</p>' if B.tem_ibge else ""))
    corpo = f'{hero}<div class="tiles">{"".join(tiles)}</div>{graficos}{tab}{foc}{texto}'
    if r:
        titulo = f"PIB do Brasil: {sinal(r['qoq'], 1)}% no {rot_tri(r['t'], True)} e IBC-Br atualizado"
        desc = f"PIB de {sinal(r['qoq'], 1)}% sobre o trimestre anterior no {rot_tri(r['t'], True)}" + (f" e IBC-Br de {mes_nome(i['mes'])}" if i else "") + ". Dados do IBGE e do Banco Central, com gráficos, tabelas e projeções do Focus."
    else:
        titulo = f"IBC-Br: atividade econômica em {mes_nome(i['mes'])}"
        desc = f"IBC-Br de {mes_nome(i['mes'])}: {sinal(i['mm'], 1)}% sobre o mês anterior. Dados do Banco Central, com gráfico e tabela."
    return pagina(B, "/atividade/", titulo, desc, corpo, "/atividade/", [(None, "Atividade")])


def _mensal_tabela(B: Base, linhas_meses, rot_area=None, area=None) -> str:
    rows = []
    for m in linhas_meses:
        br = B.ipca_m.get(m)
        if area is None:
            rows.append([mes_curto(m), pct(br, 2) if br is not None else "–", pct(B.ipca_12[m], 2) if m in B.ipca_12 else "–"])
        else:
            a = area["mensal"].get(m)
            dif = f"{sinal(a - br, 2)} p.p." if a is not None and br is not None else "–"
            rows.append([mes_curto(m), pct(a, 2) if a is not None else "–", pct(br, 2) if br is not None else "–", dif])
    return rows


def _pp(v: float) -> str:
    return f"{sinal(v, 2)} p.p."


def comp_texto(B: Base) -> str:
    c = B.comp
    mn, v = mes_nome(c["mes"]), c["geral"][-1]
    gs = sorted(c["grupos"], key=lambda g: -g["imp"][-1])
    verbo = f"subiu {pct(abs(v), 2)}" if v > 0 else f"caiu {pct(abs(v), 2)}" if v < 0 else "ficou em 0,00%"
    frases = [f"O IPCA {verbo} em {mn}."]
    if gs[0]["imp"][-1] > 0:
        resto = f", seguido de {esc(gs[1]['nome'])} ({_pp(gs[1]['imp'][-1])})" if gs[1]["imp"][-1] > 0 else ""
        frases.append(f"O grupo que mais pesou foi <strong>{esc(gs[0]['nome'])}</strong> ({_pp(gs[0]['imp'][-1])}){resto}.")
    puxou = min(gs, key=lambda g: g["imp"][-1])
    if puxou["imp"][-1] < 0:
        frases.append(f"{esc(puxou['nome'])} foi o grupo que mais segurou o índice ({_pp(puxou['imp'][-1])}).")
    if c["subs"]:
        topo, base = max(c["subs"], key=lambda s: s["imp"]), min(c["subs"], key=lambda s: s["imp"])
        if topo["imp"] > 0:
            frases.append(f"Entre os itens, a maior pressão veio de <strong>{esc(topo['nome'])}</strong> ({_pp(topo['imp'])}).")
        if base["imp"] < 0:
            frases.append(f"O maior alívio veio de {esc(base['nome'])} ({_pp(base['imp'])}).")
    g12 = max(c["grupos"], key=lambda g: g["c12"])
    total = c["acum12"] if c["acum12"] is not None else B.ipca_12.get(c["mes"], c["ipca12_calc"])
    if g12["c12"] > 0:
        frases.append(f"Em 12 meses, <strong>{esc(g12['nome'])}</strong> foi o grupo que mais contribuiu: {nf(g12['c12'], 2)} p.p. dos {pct(total, 2)} acumulados.")
    return " ".join(frases)


NOTA_COMP = ('<p class="src">A contribuição (ou impacto) é o peso da categoria na cesta multiplicado pela sua variação: mostra quantos pontos percentuais ela '
             'somou ou tirou do IPCA. Uma categoria pode pesar muito porque subiu muito ou porque tem peso grande na cesta. '
             'Os pesos mudam todo mês com os preços relativos, e a soma pode diferir do índice por arredondamento.</p>')


def secao_comp(B: Base) -> str:
    c = B.comp
    if not c:
        return ""
    m, mn = c["mes"], mes_nome(c["mes"])
    gs = sorted(c["grupos"], key=lambda g: -g["imp"][-1])
    g1 = grafico(B, "ipca-contribuicao-grupos-mes", f"O que mais pesou no IPCA de {mn}: contribuição de cada grupo", F_COMP,
                 dbarras([(esc(g["nome"]), g["imp"][-1], _pp(g["imp"][-1]), f'variação {pct(g["v"][-1], 2)} · peso {nf(g["w"][-1], 1)}% da cesta') for g in gs],
                         "contribuição para o IPCA do mês, em pontos percentuais"),
                 ["Grupo", "Variação (%)", "Peso (%)", "Contribuição (p.p.)"], [(g["nome"], g["v"][-1], g["w"][-1], g["imp"][-1]) for g in gs], "Inflação",
                 ultimo=mn, casas=2,
                 csv_cab=["Mês", "Grupo", "Variação (%)", "Peso (%)", "Contribuição (p.p.)"],
                 csv_linhas=[(mm, g["nome"], g["v"][i], g["w"][i], g["imp"][i]) for i, mm in enumerate(c["meses"]) for g in c["grupos"]])
    g2s = sorted(c["grupos"], key=lambda g: -g["c12"])
    g2 = grafico(B, "ipca-contribuicao-grupos-12m", f"O que mais pesou no IPCA em 12 meses até {mn}", F_COMP,
                 dbarras([(esc(g["nome"]), g["c12"], _pp(g["c12"]), f'variação em 12 meses: {pct(g["acum12"], 2)}' if g["acum12"] is not None else "") for g in g2s],
                         "contribuição para o IPCA em 12 meses, em pontos percentuais"),
                 ["Grupo", "Contribuição (p.p.)", "Variação em 12 meses (%)"], [(g["nome"], g["c12"], g["acum12"]) for g in g2s], "Inflação",
                 ultimo=mn, casas=2)
    pos = sorted((s for s in c["subs"] if s["imp"] > 0), key=lambda s: -s["imp"])[:10]
    neg = sorted((s for s in c["subs"] if s["imp"] < 0), key=lambda s: s["imp"])[:5]
    cel = lambda s: (f'<strong>{esc(s["nome"])}</strong><br><span class="src">{esc(s["grupo"])}</span>', nf(s["v"], 2) + "%", nf(s["w"], 2) + "%", _pp(s["imp"]))
    cabs = ["Item", "Variação no mês", "Peso na cesta", "Contribuição"]
    itens = ""
    if c["subs"]:
        B.csvs["ipca-itens-contribuicao"] = {
            "titulo": f"IPCA de {mn}: contribuição de cada item (subitem)", "fonte": F_COMP, "ultimo": mn, "grupo": "Inflação",
            "cab": ["Código", "Item", "Grupo", "Variação no mês (%)", "Peso (%)", "Contribuição (p.p.)", "Variação em 12 meses (%)"],
            "linhas": [(s["cod"], s["nome"], s["grupo"], s["v"], s["w"], s["imp"], s["acum12"]) for s in sorted(c["subs"], key=lambda s: -s["imp"])]}
        blocos = cab(f"Itens que mais pressionaram o IPCA de {mn}") + tabela(cabs, [cel(s) for s in pos], ["l", "r", "r", "r"])
        if neg:
            blocos += cab("Itens que mais aliviaram") + tabela(cabs, [cel(s) for s in neg], ["l", "r", "r", "r"])
        atual = data_br(dt.datetime.fromisoformat(B.d["gerado_em"]).date())
        blocos += (f'<div class="gfoot tfoot"><span class="src">Fonte: {esc(F_COMP)}. Itens no nível mais detalhado do IBGE (subitens). Atualizado em {atual}.</span>'
                   '<a class="csv" href="/dados/ipca-itens-contribuicao.csv" download>Baixar todos os itens (CSV)</a></div>')
        itens = card(blocos)
    topo = card(f'<span class="eyebrow">O que mais pesou</span><h2>Composição do IPCA de {mn}</h2><p class="lede">{comp_texto(B)}</p>' + NOTA_COMP)
    return f'<div id="composicao" class="comp">{topo}<div class="cols">{g1}{g2}</div>{itens}</div>'


def card_comp_inicio(B: Base) -> str:
    c = B.comp
    if not c:
        return ""
    gs = sorted(c["grupos"], key=lambda g: -g["imp"][-1])[:4]
    return card(f'<span class="eyebrow">O que mais pesou</span><h2>Composição do IPCA de {mes_nome(c["mes"])}</h2>'
                + dbarras([(esc(g["nome"]), g["imp"][-1], _pp(g["imp"][-1]), "") for g in gs], "contribuição para o IPCA do mês (p.p.)")
                + '<p><a href="/inflacao/#composicao">Ver os grupos e itens que mais pesaram →</a></p>')


def pg_inflacao(B: Base) -> str:
    ref = B.ref
    ms36 = B.meses_ipca(36)
    ms24 = B.meses_ipca(24)
    ms12 = B.meses_ipca(12)[::-1]
    ytd = B.ytd(B.ipca_m, ref)
    hero = card('<span class="eyebrow">Preços ao consumidor</span><h1>Inflação (IPCA) no Brasil e em 16 regiões</h1>'
                f'<p class="lede">O IPCA acumulou <strong>{pct(B.ipca_12[ref], 2)}</strong> em 12 meses até {mes_nome(ref)}, '
                f'com alta de <strong>{pct(B.ipca_m[ref], 2)}</strong> no mês. O IBGE mede os preços em 16 áreas, e cada uma tem a sua página.</p>')
    tiles = [tile("IPCA em 12 meses", nf(B.ipca_12[ref], 2), "%", "", "b"), tile(f"IPCA em {MESES[int(ref[5:]) - 1]}", nf(B.ipca_m[ref], 2), "%", "", "k")]
    if ytd is not None:
        tiles.append(tile(f"Acumulado em {ref[:4]}", nf(ytd, 2), "%", "", "a"))
    tiles.append(tile("Meta de inflação", "3,00", "% ± 1,5", "", "g"))
    g12 = grafico(B, "ipca-12-meses", "IPCA acumulado em 12 meses", F_IPCA,
                  svg_linhas([{"vals": [B.ipca_12[m] for m in ms36], "cor": "b"}], [mes_curtinho(m) for m in ms36],
                             "Gráfico do IPCA acumulado em 12 meses nos últimos 36 meses", unidade="% acumulado em 12 meses"),
                  ["Mês", "IPCA em 12 meses (%)"], [(m, B.ipca_12[m]) for m in ms36], "Inflação",
                  ultimo=f"{mes_nome(ref)}: {pct(B.ipca_12[ref], 2)}", csv_linhas=[(m, B.ipca_12[m]) for m in sorted(B.ipca_12)])
    ms24v = [m for m in ms24 if m in B.ipca_m]
    gm = grafico(B, "ipca-mensal", "IPCA mensal", F_IPCA,
                 svg_barras([B.ipca_m[m] for m in ms24v], [mes_curtinho(m) for m in ms24v], "Gráfico de barras do IPCA mensal nos últimos 24 meses", unidade="% no mês"),
                 ["Mês", "IPCA no mês (%)"], [(m, B.ipca_m[m]) for m in ms24v], "Inflação",
                 ultimo=f"{mes_nome(ref)}: {pct(B.ipca_m[ref], 2)}", csv_linhas=[(m, B.ipca_m[m]) for m in sorted(B.ipca_m)])
    rk = B.ranking()
    reg = ""
    if rk:
        linhas = [(f'<a href="/inflacao/{a["slug"]}/">{esc(a["nome"])} ({a["uf"]})</a>', a["acum12"][B.ref_areas], pct(a["acum12"][B.ref_areas], 2),
                   f'no mês: {pct(a["mensal"][B.ref_areas], 2)}' if B.ref_areas in a["mensal"] else "") for a in rk]
        reg = card(cab("Por região", f'<span class="src">12 meses até {mes_nome(B.ref_areas)}</span>') + hbarras(linhas, "IPCA acumulado em 12 meses (%)") +
                   '<span class="src">Áreas pesquisadas pelo IBGE: 10 regiões metropolitanas e os municípios de Brasília, Goiânia, Campo Grande, Rio Branco, São Luís e Aracaju. Fonte: IBGE.</span>')
    tab = card(cab("Últimos 12 meses") + tabela(["Mês", "No mês", "Em 12 meses"], _mensal_tabela(B, ms12), ["l", "r", "r"]))
    texto = card("<h2>Como ler o IPCA</h2>"
                 "<p>O IPCA (Índice Nacional de Preços ao Consumidor Amplo), calculado pelo IBGE, é a medida oficial de inflação do país. "
                 "Ele acompanha a variação dos preços de uma cesta de produtos e serviços consumida por famílias com rendimento de 1 a 40 salários mínimos.</p>"
                 "<p>A meta de inflação, definida pelo Conselho Monetário Nacional, é de 3%, com tolerância de 1,5 ponto percentual para mais ou para menos. "
                 "O Banco Central usa a taxa Selic para tentar levar o IPCA à meta.</p>")
    corpo = f'{hero}<div class="tiles">{"".join(tiles)}</div><div class="cols">{g12}{gm}</div>{secao_comp(B)}{tab}{reg}{texto}'
    return pagina(B, "/inflacao/", f"IPCA: inflação de {pct(B.ipca_12[ref], 2)} em 12 meses ({mes_nome(ref)}) e por região",
                  f"IPCA acumulado em 12 meses: {pct(B.ipca_12[ref], 2)} até {mes_nome(ref)}. Veja a inflação por região metropolitana e capital, mês a mês, com dados do IBGE.",
                  corpo, "/inflacao/", [(None, "Inflação")])


def pg_area(B: Base, a: dict) -> str:
    ref = B.ref_areas
    rk = B.ranking()
    pos = next((i for i, x in enumerate(rk) if x["slug"] == a["slug"]), None)
    v12 = a["acum12"][ref]
    br12 = B.ipca_12.get(ref)
    vm = a["mensal"].get(ref)
    ytd = B.ytd(a["mensal"], ref)
    tipo = "município" if a["slug"] in MUNICIPIOS else "região metropolitana"
    nome_uf = f'{a["nome"]} ({a["uf"]})'
    rel = ""
    if br12 is not None:
        dif = v12 - br12
        rel = (f' A inflação local ficou {"acima" if dif > 0 else "abaixo" if dif < 0 else "igual à"} '
               + ("" if dif == 0 else f"da média nacional ({pct(br12, 2)}) em {nf(abs(dif), 2)} ponto percentual. " if True else ""))
    rank_txt = f" Foi a {ordinal_f(pos + 1)} maior inflação entre as {len(rk)} áreas pesquisadas pelo IBGE." if pos is not None else ""
    hero = card(f'<span class="eyebrow">IPCA · {tipo}</span><h1>Inflação em {esc(nome_uf)}: IPCA de {mes_nome(ref)}</h1>'
                f'<p class="lede">O IPCA em {esc(a["nome"])} acumulou <strong>{pct(v12, 2)}</strong> em 12 meses até {mes_nome(ref)}.{rel}{rank_txt}</p>')
    tiles = [tile("IPCA em 12 meses", nf(v12, 2), "%", "", "b")]
    if vm is not None:
        tiles.append(tile(f"IPCA em {MESES[int(ref[5:]) - 1]}", nf(vm, 2), "%", "", "k"))
    if ytd is not None:
        tiles.append(tile(f"Acumulado em {ref[:4]}", nf(ytd, 2), "%", "", "a"))
    if br12 is not None:
        tiles.append(tile("Brasil em 12 meses", nf(br12, 2), "%", "", "g"))
    comuns = [m for m in sorted(a["acum12"]) if m in B.ipca_12][-24:]
    series = [{"vals": [a["acum12"][m] for m in comuns], "cor": "b"}, {"vals": [B.ipca_12[m] for m in comuns], "cor": "m", "tracejada": True}]
    todos = [m for m in sorted(a["acum12"]) if m in B.ipca_12]
    graf = grafico(B, f"ipca-12m-{a['slug']}", f"IPCA em 12 meses: {esc(a['nome'])} e Brasil", F_IPCA_AREA,
                   svg_linhas(series, [mes_curtinho(m) for m in comuns], f"Gráfico do IPCA acumulado em 12 meses em {a['nome']} e no Brasil", unidade="% acumulado em 12 meses"),
                   ["Mês", f'{a["nome"]} (%)', "Brasil (%)"], [(m, a["acum12"][m], B.ipca_12[m]) for m in comuns], "Inflação por área",
                   legenda=f'<div class="leg"><span><i style="background:var(--eco2)"></i>{esc(a["nome"])}</span><span><i style="background:var(--muted)"></i>Brasil</span></div>',
                   ultimo=f"{mes_nome(ref)}: {pct(v12, 2)}",
                   csv_cab=["Mês", f"IPCA em 12 meses {a['nome']} (%)", "IPCA em 12 meses Brasil (%)"],
                   csv_linhas=[(m, a["acum12"][m], B.ipca_12[m]) for m in todos])
    ult12 = sorted(a["mensal"])[-12:][::-1]
    tab = card(cab("Mês a mês") + tabela(["Mês", esc(a["nome"]), "Brasil", "Diferença"], _mensal_tabela(B, ult12, area=a), ["l", "r", "r", "r"]))
    outras = card(cab("Outras áreas") + lista_links([(f'/inflacao/{x["slug"]}/', f'{esc(x["nome"])} ({x["uf"]})', pct(x["acum12"][ref], 2)) for x in rk if x["slug"] != a["slug"]]) +
                  '<p class="small"><a href="/inflacao/">← Inflação no Brasil e nas 16 áreas</a></p>')
    texto = card(f"<h2>O que o IPCA de {esc(a['nome'])} mede</h2>"
                 f"<p>O IBGE calcula o IPCA em 16 áreas do país. Neste caso, a área é o {tipo} de {esc(a['nome'])}: os preços são coletados nesse território e ponderados "
                 "pela estrutura de consumo das famílias de lá. Por isso a inflação local pode ficar acima ou abaixo da média do Brasil.</p>")
    corpo = f'{hero}<div class="tiles">{"".join(tiles)}</div>{graf}<div class="cols">{tab}{outras}</div>{texto}'
    return pagina(B, f"/inflacao/{a['slug']}/", f"Inflação em {a['nome']} ({a['uf']}): IPCA de {pct(v12, 2)} em 12 meses",
                  f"IPCA em {a['nome']} ({a['uf']}): {pct(v12, 2)} em 12 meses até {mes_nome(ref)}, comparado ao Brasil. Série mensal e ranking entre as 16 áreas do IBGE.",
                  corpo, "/inflacao/", [("/inflacao/", "Inflação"), (None, a["nome"])])


_INDICES_CALC = {  # chave -> (rótulo no seletor, nome por extenso, fonte, série SGS, uso típico)
    "ipca": ("IPCA (IBGE)", "IPCA", "IBGE, via Banco Central", "433", "IPCA para a inflação do dia a dia"),
    "igpm": ("IGP-M (FGV)", "IGP-M", "FGV, via Banco Central", "189", "IGP-M para aluguéis e muitos contratos"),
    "inpc": ("INPC (IBGE)", "INPC", "IBGE, via Banco Central", "188", "INPC para reajustes de salário e benefícios"),
    "igpdi": ("IGP-DI (FGV)", "IGP-DI", "FGV, via Banco Central", "190", "IGP-DI para alguns contratos e tarifas"),
}


def pg_calc(B: Base) -> str:
    series = {"ipca": sorted(B.ipca_m.items()), "igpm": sorted(B.igpm_m.items()), "inpc": sorted(B.inpc_m.items()), "igpdi": sorted(B.igpdi_m.items()), "cdi": sorted(B.cdi_m.items())}
    dados = json.dumps(series, separators=(",", ":"))
    disponiveis = [v[1] for k, v in _INDICES_CALC.items() if series[k]]
    opcoes_indice = "".join(f'<option value="{k}">{esc(v[0])}</option>' for k, v in _INDICES_CALC.items() if series[k])
    titulo_indices = " e ".join([", ".join(disponiveis[:-1]), disponiveis[-1]]) if len(disponiveis) > 1 else (disponiveis[0] if disponiveis else "IPCA")
    titulo = f"Calculadora de correção monetária ({titulo_indices})" + (" e rendimento do CDI" if series["cdi"] else "")
    descricao = (f"Corrija qualquer valor por {titulo_indices}" + (", ou calcule o rendimento bruto no CDI," if series["cdi"] else ",") +
                 f" de janeiro de 2000 a {mes_nome(B.ref)}. Calculadora gratuita, com índices oficiais.")
    hero = card('<span class="eyebrow">Ferramenta</span><h1>Calculadora: correção monetária' + (' e rendimento no CDI' if series["cdi"] else '') + '</h1>'
                '<p class="lede">Descubra quanto um valor de um mês passado vale hoje, corrigido pela inflação oficial' +
                (', ou quanto renderia aplicado a um percentual do CDI.</p>' if series["cdi"] else '.</p>') + link_aluguel(B))
    usos = ", ".join(v[4] for k, v in _INDICES_CALC.items() if series[k])
    correcao = card('<h2>Correção monetária</h2>'
                f'<p class="lede">Escolha o índice: {usos}.</p>'
                '<div class="calc"><div class="fields">'
                '<label>Índice<select id="indice">' + opcoes_indice + '</select></label>'
                '<label>Valor (R$)<input id="valor" type="text" inputmode="decimal" value="1.000,00" autocomplete="off"></label>'
                '<label>Mês inicial<select id="ini"></select></label>'
                '<label>Mês final<select id="fim"></select></label>'
                '<button class="btn" type="button" id="calcular">Calcular</button></div>'
                '<div class="result" id="res" aria-live="polite"><span class="small">Escolha os meses e clique em Calcular.</span></div></div>')
    como = card("<h2>Como o cálculo é feito</h2>"
                "<p>O valor é corrigido multiplicando as variações mensais do índice escolhido, de um mês depois do inicial até o mês final (inclusive). "
                "Por exemplo, para corrigir de janeiro a março, entram as variações de fevereiro e de março. É o mesmo método do índice acumulado oficial.</p>"
                "<p>" + " ".join(f'{esc(v[1])}: fonte {esc(v[2])} (série {v[3]}), de janeiro de 2000 até {mes_nome(B.ref)}.' for k, v in _INDICES_CALC.items() if series[k]) + "</p>"
                '<div class="aviso">Cada correção mostra a inflação do período por aquele índice; contratos, aluguéis e tributos podem usar outros índices ou regras próprias (reajuste anual, e não mês a mês, por exemplo). Confira o que vale no seu caso.</div>')
    rendimento = card('<h2>Rendimento no CDI</h2>'
                       '<p class="lede">Descubra quanto renderia um valor aplicado a um percentual do CDI, entre dois meses.</p>'
                       '<div class="aviso destaque"><strong>O resultado é bruto, sem desconto de Imposto de Renda.</strong> '
                       'Aplicações como CDB e fundos de renda fixa têm IR regressivo sobre o rendimento (de 22,5% a 15%, conforme o tempo); Tesouro Selic também é tributado. '
                       'Já a poupança, LCI e LCA costumam ser isentas de IR para pessoa física. O valor líquido que cai na sua conta é menor do que o mostrado aqui.</div>'
                       '<div class="calc"><div class="fields">'
                       '<label>Valor (R$)<input id="valor2" type="text" inputmode="decimal" value="1.000,00" autocomplete="off"></label>'
                       '<label>% do CDI<input id="pct" type="text" inputmode="decimal" value="100" autocomplete="off"></label>'
                       '<label>Mês inicial<select id="ini2"></select></label>'
                       '<label>Mês final<select id="fim2"></select></label>'
                       '<button class="btn" type="button" id="calcular2">Calcular</button></div>'
                       '<div class="result" id="res2" aria-live="polite"><span class="small">Escolha os meses e clique em Calcular.</span></div></div>'
                       f'<p class="small">CDI acumulado no mês, fonte Banco Central (série 4391), de janeiro de 2000 até {mes_nome(B.ref)}. '
                       'Um CDB "100% do CDI" paga o CDI integral; um fundo DI costuma pagar menos que 100% (confira a taxa de administração).</p>'
                       ) if series["cdi"] else ""
    script = f'<script type="application/json" id="dados-calc">{dados}</script><script src="/assets/calc.js" defer></script>'
    return pagina(B, "/calculadora/", titulo, descricao,
                  hero + correcao + rendimento + como + script, "/calculadora/", [(None, "Calculadora")])


# ------------------------------------------------------------------ reajuste de aluguel
ALUGUEL_URL = "/calculadora/reajuste-de-aluguel/"
_INDICES_ALUGUEL = [("igpm", "IGP-M", "FGV", "189"), ("ipca", "IPCA", "IBGE", "433"), ("inpc", "INPC", "IBGE", "188"), ("igpdi", "IGP-DI", "FGV", "190")]


def mes_mais(p: str, k: int) -> str:
    n = int(p[:4]) * 12 + int(p[5:]) - 1 + k
    return f"{n // 12:04d}-{n % 12 + 1:02d}"


def acum12(m: dict, ate: str):
    """Variação acumulada (%) nos 12 meses que terminam em `ate` (aaaa-mm); None se faltar algum mês."""
    f = 1.0
    for i in range(12):
        x = mes_mais(ate, -i)
        if x not in m:
            return None
        f *= 1 + m[x] / 100
    return (f - 1) * 100


def aluguel_series(B: Base) -> dict:
    return {k: getattr(B, k + "_m") for k, *_ in _INDICES_ALUGUEL if getattr(B, k + "_m", None)}


def link_aluguel(B: Base) -> str:
    return (f'<p class="ir-p"><a class="ir" href="{ALUGUEL_URL}" data-goatcounter-click="aluguel-botao">Reajuste de aluguel</a></p>'
            if B.igpm_m else "")


def pg_aluguel(B: Base) -> str:
    S = aluguel_series(B)
    nomes = {k: n for k, n, *_ in _INDICES_ALUGUEL if k in S}
    ig = S["igpm"]
    ult = max(ig)
    aniv = mes_mais(ult, 1)
    v_ig = acum12(ig, ult)
    ult_ip = max(S["ipca"]) if "ipca" in S else None
    v_ip = acum12(S["ipca"], ult) if ult_ip and ult in S["ipca"] else None
    lede = (f"Quem tem contrato com aniversário em <strong>{mes_nome(aniv)}</strong> e reajuste pelo IGP-M paga "
            f"<strong>{sinal(v_ig)}%</strong>, o IGP-M acumulado nos 12 meses até {mes_nome(ult)}.")
    if v_ip is not None:
        lede += f" Se o índice do contrato for o IPCA, o reajuste é de {sinal(v_ip)}%."
    hero = card('<span class="eyebrow">Ferramenta</span><h1>Reajuste de aluguel: calculadora pelo IGP-M e pelo IPCA</h1>'
                f'<p class="lede">{lede}</p>')
    cores = ["a", "b", "c", "k"]
    tiles = []
    for (k, n, fonte, _), cor in zip([x for x in _INDICES_ALUGUEL if x[0] in S], cores):
        u = max(S[k])
        v = acum12(S[k], u)
        if v is not None:
            tiles.append(tile(f"{n} em 12 meses", sinal(v) + "%", "", f'<span class="chg flat">● até {mes_curto(u)} · {fonte}</span>', cor))
    meses_ok = [mes_mais(aniv, -i) for i in range(24)]
    linhas = []
    for a in meses_ok:
        ate = mes_mais(a, -1)
        vals = [acum12(S[k], ate) for k in nomes]
        if all(x is None for x in vals):
            continue
        linhas.append([mes_nome(a).capitalize()] + [("—" if x is None else sinal(x) + "%") for x in vals])
    tab = card(f"<h2>Índice de reajuste por mês de aniversário</h2>"
               "<p class=\"small\">Acumulado nos 12 meses até o mês anterior ao aniversário do contrato, a regra mais comum.</p>" +
               tabela(["Aniversário"] + list(nomes.values()), linhas, ["l"] + ["r"] * len(nomes)))
    opcoes = "".join(f'<option value="{k}">{esc(n)}</option>' for k, n in nomes.items())
    calc = card('<h2>Calcule o novo aluguel</h2>'
                '<div class="calc"><div class="fields">'
                '<label>Aluguel atual (R$)<input id="al-valor" type="text" inputmode="decimal" value="2.000,00" autocomplete="off"></label>'
                f'<label>Índice do contrato<select id="al-indice">{opcoes}</select></label>'
                '<label>Mês do reajuste<select id="al-mes"></select></label>'
                '<label>Período do índice<select id="al-defas"><option value="1">12 meses até o mês anterior (o mais comum)</option>'
                '<option value="2">12 meses até dois meses antes</option></select></label>'
                '<button class="btn" type="button" id="al-calc">Calcular</button></div>'
                '<div class="result" id="al-res" aria-live="polite"><span class="small">Preencha e clique em Calcular.</span></div></div>'
                '<p class="small">O período do índice está no contrato. Na dúvida, use o padrão: é o que a maioria dos contratos e das imobiliárias aplica.</p>')
    como = card("<h2>Como funciona o reajuste</h2>"
                "<p>O aluguel residencial só pode ser reajustado uma vez por ano, no aniversário do contrato, pelo índice que está escrito nele. "
                "O IGP-M, da FGV, é o mais usado por tradição; muitos contratos novos usam o IPCA, a inflação oficial. "
                "A lei não permite reajuste pelo salário mínimo nem pelo dólar (Lei do Inquilinato, Lei 8.245/1991, art. 17).</p>"
                "<p>O reajuste é a variação acumulada do índice em 12 meses: multiplicam-se as variações mensais, e não se somam. "
                "Para um contrato que faz aniversário em dezembro, entram as variações de dezembro do ano anterior a novembro, porque o índice de dezembro só sai no fim do mês.</p>"
                "<p>Quando o acumulado fica negativo, vale o que diz o contrato: alguns mantêm o aluguel, outros aplicam a redução. "
                "Proprietário e inquilino também podem combinar um percentual menor, ou trocar de índice, por escrito. "
                "Depois de três anos de contrato ou do último acordo, qualquer um dos dois pode pedir na Justiça a revisão do valor para o preço de mercado (art. 19).</p>"
                '<p class="small">Índices mensais: ' + "; ".join(f"{n}, {f} (Banco Central, série {c})" for k, n, f, c in _INDICES_ALUGUEL if k in S) +
                f". Atualização automática; dado mais recente: {mes_nome(ult)} (IGP-M).</p>"
                '<div class="aviso">A calculadora mostra a conta pelo índice oficial. Ela não substitui o contrato, que pode ter regras próprias.</div>')
    dados = json.dumps({"series": {k: sorted(v.items()) for k, v in S.items()}, "nomes": nomes, "aniv": aniv}, separators=(",", ":"))
    script = f'<script type="application/json" id="dados-aluguel">{dados}</script><script src="/assets/aluguel.js?v={B.d["gerado_em"][:10]}" defer></script>'
    corpo = hero + f'<div class="tiles">{"".join(tiles)}</div>' + calc + tab + como + script
    imoveis = [("imoveis", "/financiamento/", "Simule o financiamento do imóvel", "Parcelas pelo SAC e pela Price, com os juros de cada banco"),
               ("imoveis", "/", "Preço real dos imóveis", "Quanto os imóveis são vendidos de verdade, bairro a bairro")]
    return pagina(B, ALUGUEL_URL, f"Reajuste de aluguel em {mes_nome(aniv)}: calculadora IGP-M e IPCA",
                  f"Calcule o reajuste do aluguel pelo IGP-M, IPCA, INPC ou IGP-DI. Contratos com aniversário em {mes_nome(aniv)}: IGP-M de {sinal(v_ig)}% em 12 meses. Tabela mês a mês.",
                  corpo, "/calculadora/", [("/calculadora/", "Calculadora"), (None, "Reajuste de aluguel")], continuar=imoveis)


# ------------------------------------------------------------------ setor externo
def deficit_txt(v: float, un="US$", sufixo=" bilhões") -> str:
    """'déficit de US$ 12,3 bilhões' / 'superávit de ...' para um saldo em bilhões (sinal natural: negativo = déficit)."""
    return f'{"déficit" if v < 0 else "superávit"} de {un} {nf(abs(v), 1)}{sufixo}'


def card_externo_inicio(B: Base) -> str:
    if not B.tem_externo:
        return ""
    e = B.ext_stats()
    return card('<span class="eyebrow">Setor externo</span><h2>Dólar que entra e sai do país</h2>'
                f'<p>As reservas internacionais somavam <strong>US$ {nf(e["res"]["v"], 0)} bilhões</strong> em {data_br(e["res"]["data"])}, '
                f'e a conta corrente teve {deficit_txt(e["ca12"]["v"])} em 12 meses até {mes_nome(e["ca12"]["mes"])}.</p>'
                '<p><a href="/setor-externo/">Ver conta corrente, reservas e balança comercial →</a></p>')


def pg_setor_externo(B: Base) -> str:
    e = B.ext_stats()
    ca, pib, idp, res, bal = e["ca12"], e["pib"], e["idp12"], e["res"], e.get("bal")
    lede = (f'O Brasil tinha <strong>US$ {nf(res["v"], 0)} bilhões em reservas internacionais</strong> em {data_br(res["data"])}. '
            f'Em 12 meses até {mes_nome(ca["mes"])}, a conta corrente teve <strong>{deficit_txt(ca["v"])}</strong> ({pct(abs(pib["v"]), 1)} do PIB)')
    if idp:
        lede += f' e o investimento direto no país somou <strong>US$ {nf(idp["v"], 1)} bilhões</strong>'
        if ca["v"] < 0 and idp["mes"] == ca["mes"]:
            lede += f', o equivalente a {nf(idp["v"] / -ca["v"] * 100, 0)}% do déficit'
    lede += "."
    ac = e.get("acoes")
    if ac:
        lede += (f' Em ações brasileiras, os estrangeiros {"aplicaram" if ac["v"] >= 0 else "retiraram"} <strong>US$ {nf(abs(ac["v"]), 1)} bilhões</strong> líquidos em 12 meses até {mes_nome(ac["mes"])}'
                 f' ({"entrada" if ac["v"] >= 0 else "saída"} de dólares pela bolsa).')
    if bal:
        lede += (f' Na balança comercial, o saldo em 12 meses até {mes_nome(bal["mes"])} foi de <strong>US$ {nf(bal["sal12"], 1)} bilhões</strong> '
                 f'(exportações de US$ {nf(bal["exp12"], 0)} bilhões e importações de US$ {nf(bal["imp12"], 0)} bilhões).')
    hero = card('<span class="eyebrow">Setor externo</span><h1>Contas externas do Brasil: reservas, conta corrente e balança comercial</h1>' f'<p class="lede">{lede}</p>')

    tiles = [tile(f'Reservas · {mes_curtinho(res["mes"])}', nf(res["v"], 0), "US$ bi",
                  chg(res["dif12"], 0, " US$ bi", " em 12 meses") if res["dif12"] is not None else "", "a"),
             tile(f'Conta corrente 12m · {mes_curtinho(pib["mes"])}', nf(pib["v"], 1), "% do PIB",
                  chg(pib["dif12"], 1, " p.p.", " em 12 meses") if pib["dif12"] is not None else "", "b")]
    if bal:
        tiles.append(tile(f'Balança comercial 12m · {mes_curtinho(bal["mes"])}', nf(bal["sal12"], 0), "US$ bi",
                          chg(bal["dif12"], 0, " US$ bi", " em 12 meses") if bal["dif12"] is not None else "", "k"))
    if idp:
        tiles.append(tile(f'Investimento direto 12m · {mes_curtinho(idp["mes"])}', nf(idp["v"], 0), "US$ bi",
                          chg(idp["dif12"], 0, " US$ bi", " em 12 meses") if idp["dif12"] is not None else "", "g"))

    graf = []
    rs = res["serie"]
    graf.append(grafico(B, "reservas-internacionais", "Reservas internacionais (US$ bilhões)", F_EXT_RES,
                        svg_linhas([{"vals": [v for _, v in rs[-96:]], "cor": "a"}], [mes_curtinho(m) for m, _ in rs[-96:]],
                                   "Gráfico das reservas internacionais do Brasil, em US$ bilhões, no fim de cada mês, nos últimos oito anos", unidade="US$ bilhões"),
                        ["Mês", "Reservas (US$ bi)"], rs[-96:], "Setor externo", casas=1,
                        nota='<p class="small">Valor do último dia útil de cada mês (o mês corrente mostra o dado mais recente). É o número que o Banco Central divulga na nota mensal de estatísticas do setor externo.</p>',
                        ultimo=f"US$ {nf(res['v'], 1)} bilhões ({data_br(res['data'])})", csv_cab=["Mês", "Reservas internacionais (US$ bilhões, fim do mês)"],
                        csv_linhas=rs))
    p60 = pib["serie"][-60:]
    graf.append(grafico(B, "conta-corrente-pib", "Conta corrente em 12 meses (% do PIB)", F_EXT_CA,
                        svg_linhas([{"vals": [v for _, v in p60], "cor": "b"}], [mes_curtinho(m) for m, _ in p60],
                                   "Gráfico do saldo da conta corrente acumulado em 12 meses, em % do PIB, nos últimos 60 meses", zero=True, unidade="% do PIB"),
                        ["Mês", "Conta corrente em 12 meses (% do PIB)"], p60, "Setor externo", casas=1,
                        nota='<p class="small">Valores negativos são déficit: o país gastou mais dólares com bens, serviços e rendas do que recebeu.</p>',
                        ultimo=f"{pct(pib['v'], 1)} do PIB ({mes_curto(pib['mes'])})", csv_cab=["Mês", "Saldo da conta corrente em 12 meses (% do PIB)"], csv_linhas=pib["serie"]))
    ic = e["ca_idp"]
    if len(ic) >= 6:
        graf.append(grafico(B, "conta-corrente-e-investimento-direto", "Conta corrente e investimento direto, em 12 meses (US$ bilhões)", f"{F_EXT_CA}; {F_EXT_IDP}",
                            svg_linhas([{"vals": [c for _, c, _ in ic], "cor": "b"}, {"vals": [i for _, _, i in ic], "cor": "a"}], [mes_curtinho(m) for m, _, _ in ic],
                                       "Gráfico do saldo da conta corrente e do investimento direto no país, acumulados em 12 meses, em US$ bilhões, nos últimos 60 meses", zero=True, unidade="US$ bilhões"),
                            ["Mês", "Conta corrente", "Investimento direto"], ic, "Setor externo", casas=1,
                            legenda=legenda_linhas(("b", "Saldo da conta corrente"), ("a", "Investimento direto no país")),
                            nota='<p class="small">Quando a linha do investimento direto fica acima do déficit (em módulo), os dólares que entram como investimento produtivo cobrem o buraco da conta corrente.</p>',
                            ultimo=f"conta corrente {nf(ic[-1][1], 1)}; investimento direto {nf(ic[-1][2], 1)} ({mes_curto(ic[-1][0])})",
                            csv_cab=["Mês", "Saldo da conta corrente em 12 meses (US$ bilhões)", "Investimento direto no país em 12 meses (US$ bilhões)"], csv_linhas=ic))
    if ac:
        ia = e["idp_acoes"]
        if len(ia) >= 6:
            graf.append(grafico(B, "investimento-direto-e-acoes-12-meses", "Dinheiro estrangeiro que fica e que vai e vem, em 12 meses (US$ bilhões)", f"{F_EXT_IDP}; {F_EXT_ACOES}",
                                svg_linhas([{"vals": [i for _, i, _ in ia], "cor": "a"}, {"vals": [a for _, _, a in ia], "cor": "b"}], [mes_curtinho(m) for m, _, _ in ia],
                                           "Gráfico do investimento direto no país e da compra líquida de ações por estrangeiros, acumulados em 12 meses, em US$ bilhões, nos últimos 60 meses", zero=True, unidade="US$ bilhões"),
                                ["Mês", "Investimento direto", "Ações (estrangeiros)"], ia, "Setor externo", casas=1,
                                legenda=legenda_linhas(("a", "Investimento direto no país"), ("b", "Ações compradas por estrangeiros")),
                                nota='<p class="small">O investimento direto costuma ser estável e positivo. A linha das ações oscila muito e fica abaixo de zero quando os estrangeiros vendem mais ações do que compram.</p>',
                                ultimo=f"investimento direto {nf(ia[-1][1], 1)}; ações {nf(ia[-1][2], 1)} ({mes_curto(ia[-1][0])})",
                                csv_cab=["Mês", "Investimento direto no país em 12 meses (US$ bilhões)", "Ações compradas por estrangeiros em 12 meses (US$ bilhões)"], csv_linhas=ia))
        am = ac["mensal"][-36:]
        graf.append(grafico(B, "estrangeiros-em-acoes-mensal", "Estrangeiros em ações brasileiras, no mês (US$ bilhões)", F_EXT_ACOES,
                            svg_barras([v for _, v in am], [mes_curtinho(m) for m, _ in am], "Gráfico da compra líquida de ações brasileiras por estrangeiros em cada mês, em US$ bilhões, nos últimos 36 meses", unidade="US$ bilhões"),
                            ["Mês", "Compra líquida de ações (US$ bi)"], am, "Setor externo", casas=1,
                            nota=('<p class="small">Barras acima de zero: os estrangeiros compraram mais ações brasileiras do que venderam (entrada de dólares). Abaixo de zero: venderam mais do que compraram (saída). '
                                  'É o dado mensal do balanço de pagamentos, em dólares; não é igual ao saldo diário que a B3 divulga em reais.</p>'),
                            ultimo=f"{nf(am[-1][1], 1)} US$ bilhões ({mes_curto(am[-1][0])})",
                            csv_cab=["Mês", "Compra líquida de ações brasileiras por estrangeiros no mês (US$ bilhões)"], csv_linhas=ac["mensal"]))
    cm = e["ca_mensal"][-36:]
    graf.append(grafico(B, "conta-corrente-mensal", "Conta corrente no mês (US$ bilhões)", F_EXT_CA,
                        svg_barras([v for _, v in cm], [mes_curtinho(m) for m, _ in cm], "Gráfico do saldo mensal da conta corrente, em US$ bilhões, nos últimos 36 meses", unidade="US$ bilhões"),
                        ["Mês", "Saldo no mês (US$ bi)"], cm, "Setor externo", casas=1,
                        nota='<p class="small">Saldo de cada mês. Barras abaixo de zero são déficit; o saldo mensal oscila bastante, por isso o acumulado em 12 meses é o número mais citado.</p>',
                        ultimo=f"{nf(cm[-1][1], 1)} US$ bilhões ({mes_curto(cm[-1][0])})", csv_cab=["Mês", "Saldo da conta corrente no mês (US$ bilhões)"], csv_linhas=e["ca_mensal"]))
    if bal:
        b12 = bal["serie12"][-60:]
        graf.append(grafico(B, "balanca-comercial-12-meses", "Exportações e importações em 12 meses (US$ bilhões)", F_EXT_BAL,
                            svg_linhas([{"vals": [x for _, x, _, _ in b12], "cor": "a"}, {"vals": [i for _, _, i, _ in b12], "cor": "b"}], [mes_curtinho(m) for m, _, _, _ in b12],
                                       "Gráfico das exportações e das importações de bens do Brasil acumuladas em 12 meses, em US$ bilhões, nos últimos 60 meses", unidade="US$ bilhões"),
                            ["Mês", "Exportações", "Importações", "Saldo"], b12, "Setor externo", casas=1,
                            legenda=legenda_linhas(("a", "Exportações"), ("b", "Importações")),
                            nota='<p class="small">Valor FOB (sem frete e seguro), somado nos 12 meses até o mês indicado. A diferença entre as linhas é o saldo da balança comercial.</p>',
                            ultimo=f"exportações {nf(bal['exp12'], 1)}; importações {nf(bal['imp12'], 1)}; saldo {nf(bal['sal12'], 1)} ({mes_curto(bal['mes'])})",
                            csv_cab=["Mês", "Exportações em 12 meses (US$ bilhões)", "Importações em 12 meses (US$ bilhões)", "Saldo em 12 meses (US$ bilhões)"], csv_linhas=bal["serie12"]))
        bm = bal["mensal"][-36:]
        graf.append(grafico(B, "balanca-comercial-mensal", "Saldo da balança comercial no mês (US$ bilhões)", F_EXT_BAL,
                            svg_barras([s for _, _, _, s in bm], [mes_curtinho(m) for m, _, _, _ in bm], "Gráfico do saldo mensal da balança comercial, em US$ bilhões, nos últimos 36 meses", unidade="US$ bilhões"),
                            ["Mês", "Exportações", "Importações", "Saldo"], bm, "Setor externo", casas=1,
                            nota='<p class="small">Exportações menos importações de bens no mês, valor FOB. Para ver por produto, país e estado, use o <a href="https://comexemnumeros.com.br/">Comex em Números</a>.</p>',
                            ultimo=f"{nf(bm[-1][3], 1)} US$ bilhões ({mes_curto(bm[-1][0])})",
                            csv_cab=["Mês", "Exportações (US$ bilhões)", "Importações (US$ bilhões)", "Saldo (US$ bilhões)"], csv_linhas=bal["mensal"]))

    rows = [["Reservas internacionais (US$ bi)", mes_curto(res["mes"]), nf(res["v"], 1), sinal(res["dif12"], 1) if res["dif12"] is not None else "–"],
            ["Conta corrente, 12 meses (US$ bi)", mes_curto(ca["mes"]), nf(ca["v"], 1), sinal(ca["dif12"], 1) if ca["dif12"] is not None else "–"],
            ["Conta corrente, 12 meses (% do PIB)", mes_curto(pib["mes"]), nf(pib["v"], 1), f'{sinal(pib["dif12"], 1)} p.p.' if pib["dif12"] is not None else "–"]]
    if idp:
        rows.append(["Investimento direto no país, 12 meses (US$ bi)", mes_curto(idp["mes"]), nf(idp["v"], 1), sinal(idp["dif12"], 1) if idp["dif12"] is not None else "–"])
    if ac:
        rows.append(["Ações compradas por estrangeiros, 12 meses (US$ bi)", mes_curto(ac["mes"]), nf(ac["v"], 1), sinal(ac["dif12"], 1) if ac["dif12"] is not None else "–"])
    if bal:
        rows += [["Balança comercial, saldo em 12 meses (US$ bi)", mes_curto(bal["mes"]), nf(bal["sal12"], 1), sinal(bal["dif12"], 1) if bal["dif12"] is not None else "–"],
                 ["Exportações em 12 meses (US$ bi)", mes_curto(bal["mes"]), nf(bal["exp12"], 1), sinal(bal["exp12"] - bal["exp12_ant"], 1) if bal["exp12_ant"] is not None else "–"],
                 ["Importações em 12 meses (US$ bi)", mes_curto(bal["mes"]), nf(bal["imp12"], 1), sinal(bal["imp12"] - bal["imp12_ant"], 1) if bal["imp12_ant"] is not None else "–"],
                 ["Saldo da balança no mês (US$ bi)", mes_curto(bal["mes"]), nf(bal["saldo"], 1), sinal(bal["saldo"] - bal["saldo_ant"], 1) if bal["saldo_ant"] is not None else "–"]]
    tab = card(cab("Últimas leituras", '<span class="src">Fonte: Banco Central e Secex/MDIC</span>') +
               tabela(["Indicador", "Período", "Valor", "Vs. 12m"], rows, ["l", "l", "r", "r"]) +
               '<span class="src">A última coluna é a diferença para o mesmo período um ano antes, na mesma unidade. Valores negativos de saldo são déficit.</span>')
    texto = card("<h2>Como ler as contas externas</h2>"
                 "<p>A <strong>conta corrente</strong> é o resultado de tudo o que o Brasil troca com o resto do mundo, fora o movimento de capitais: a balança comercial (bens), os serviços (viagens, fretes, aluguel de equipamentos), "
                 "a renda primária (lucros e juros pagos e recebidos) e a renda secundária (remessas de trabalhadores, doações). Um <strong>déficit</strong> significa que o país gastou mais dólares do que recebeu. "
                 "Por isso o número aparece em relação ao PIB: déficits em torno de 3% do PIB ao ano costumam ser considerados confortáveis quando há dólares de investimento para financiá-los.</p>"
                 "<p>O <strong>investimento direto no país (IDP)</strong> é o dinheiro estrangeiro que vira capital de empresas aqui (fábricas, participações, empréstimos entre matriz e filial). "
                 "É o financiamento considerado mais estável do déficit, em oposição aos fluxos de curto prazo na bolsa e na renda fixa.</p>"
                 + ("<p>O <strong>investimento em ações por estrangeiros</strong> é a diferença entre o que investidores de fora compraram e venderam de ações de empresas brasileiras no mês, na bolsa ou fora dela. "
                    "Acima de zero é entrada líquida de dólares; abaixo, saída. É dinheiro que chega e sai depressa, ao contrário do investimento direto, e por isso oscila bastante de um mês para o outro. "
                    "O número do Banco Central é mensal, em dólares e do balanço de pagamentos; o \"fluxo estrangeiro\" que a B3 divulga é diário, em reais e só do que passa pela bolsa. Os dois podem divergir.</p>" if ac else "") +
                 "<p>As <strong>reservas internacionais</strong> são os dólares e outros ativos externos que o Banco Central mantém para dar segurança ao câmbio e ao pagamento de compromissos. "
                 "A <strong>balança comercial</strong> aqui é a do Ministério do Desenvolvimento, Indústria, Comércio e Serviços (MDIC), com valores FOB; ela sai logo no começo do mês seguinte e por isso aparece "
                 "antes da conta corrente, que o Banco Central divulga cerca de quatro semanas depois do fim do mês. As duas medidas de comércio de bens diferem um pouco por metodologia.</p>"
                 '<p>Para o preço do dólar, veja <a href="/cambio/">Câmbio</a>. Este portal mostra dados e não é recomendação de investimento.</p>')
    foc = blocos_focus(B, {"Câmbio": FOCUS_PRINCIPAL["Câmbio"]}, "O que o mercado espera para o dólar (Boletim Focus)")
    corpo = f'{hero}<div class="tiles">{"".join(tiles)}</div>{colunas(graf + [tab, foc])}{texto}'
    return pagina(B, "/setor-externo/", f"Contas externas do Brasil: reservas de US$ {nf(res['v'], 0)} bi e conta corrente de {pct(pib['v'], 1)} do PIB",
                  f"Reservas internacionais de US$ {nf(res['v'], 0)} bilhões, conta corrente com {deficit_txt(ca['v'])} em 12 meses até {mes_nome(ca['mes'])}"
                  + (f" e balança comercial com saldo de US$ {nf(bal['sal12'], 0)} bilhões em 12 meses" if bal else "") + ". Dados do Banco Central e do MDIC.",
                  corpo, "/setor-externo/", [(None, "Setor externo")])


# ------------------------------------------------------------------ Bolsa Família por município
def slugify(texto: str) -> str:
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


UF_ARTIGO = {"12": "o", "16": "o", "13": "o", "23": "o", "53": "o", "32": "o", "21": "o", "15": "o", "41": "o", "22": "o", "33": "o", "24": "o", "43": "o", "17": "o", "29": "a", "25": "a"}


def uf_de(u2: str, nome: str) -> str:
    """'do Acre', 'da Bahia', 'de São Paulo'."""
    art = UF_ARTIGO.get(u2)
    return f"d{art} {nome}" if art else f"de {nome}"


def uf_em(u2: str, nome: str) -> str:
    """'no Acre', 'na Bahia', 'em São Paulo'."""
    art = UF_ARTIGO.get(u2)
    return f"n{art} {nome}" if art else f"em {nome}"


def _un(x: float, singular: str, plural: str) -> str:
    """Em português, de 0 até menos de 2 o substantivo fica no singular (1,1 milhão; 0,3 milhão; 2,0 milhões)."""
    return singular if round(x, 1) < 2 else plural


def milh(x: float, d: int = 1) -> str:
    """19,3 milhões / 1,2 milhão."""
    return f"{nf(x, d)} {_un(x, 'milhão', 'milhões')}"


def brl_abrev(v: float) -> str:
    """R$ 13,0 bilhões / R$ 230,5 milhões / R$ 85 mil / R$ 640."""
    if v >= 1e9:
        return f"R$ {nf(v / 1e9, 1)} {_un(v / 1e9, 'bilhão', 'bilhões')}"
    if v >= 1e6:
        return f"R$ {nf(v / 1e6, 1)} {_un(v / 1e6, 'milhão', 'milhões')}"
    if v >= 1e4:
        return f"R$ {nf(v / 1e3, 0)} mil"
    return f"R$ {nf(v, 0)}"


def brl_partes(v: float):
    """(valor, unidade) para um tile: ('R$ 13,0', 'bilhões')."""
    if v >= 1e9:
        return f"R$ {nf(v / 1e9, 1)}", _un(v / 1e9, "bilhão", "bilhões")
    if v >= 1e6:
        return f"R$ {nf(v / 1e6, 1)}", _un(v / 1e6, "milhão", "milhões")
    if v >= 1e4:
        return f"R$ {nf(v / 1e3, 0)}", "mil"
    return f"R$ {nf(v, 0)}", ""


def bf_prepara(bf: dict):
    """Organiza o arquivo do robô (meses -> município -> [famílias, pessoas, R$]) em municípios, estados e Brasil. None se faltar dado."""
    base = bf.get("meses") or {}
    meses = sorted(base)
    if len(meses) < 3:
        return None
    nomes, pop = bf.get("nomes") or {}, bf.get("pop") or {}
    ult = meses[-1]
    # O Portal da Transparência traz famílias e valor, mas não pessoas (None no arquivo): sem pessoas, a comparação com a população vira "famílias por mil habitantes".
    tem_p = sum((x[1] or 0) for x in base[ult].values()) > 0
    origem = bf.get("origem") or {}
    do_portal = [m for m in meses if origem.get(m) == "portal"]
    tipo = "mds" if not do_portal else "portal" if len(do_portal) == len(meses) else "misto"
    mun, usados = {}, {}
    for cod, x in sorted(base[ult].items()):
        if cod not in nomes or cod[:2] not in UFS or not x[0]:
            continue
        nome = nomes[cod][0]
        s = slugify(nome) or cod
        if (cod[:2], s) in usados:      # nomes repetidos no mesmo estado ganham o código no endereço
            s = f"{s}-{cod}"
        usados[(cod[:2], s)] = cod
        mun[cod] = {"cod": cod, "nome": nome, "uf2": cod[:2], "sigla": UFS[cod[:2]][2], "uf_slug": UFS[cod[:2]][0], "slug": s, "pop": pop.get(cod) or 0,
                    "serie": {m: (base[m][cod][0], base[m][cod][1] or 0, base[m][cod][2]) for m in meses if base[m].get(cod)}}
    if len(mun) < 100:
        return None

    def soma(itens):
        return tuple(sum(x[i] for x in itens) for i in range(3))

    def serie_de(codigos):
        return {m: soma([mun[c]["serie"][m] for c in codigos if m in mun[c]["serie"]]) for m in meses}

    ufs = {}
    for cod in mun:
        ufs.setdefault(cod[:2], []).append(cod)
    uf = {}
    for u2, cods in ufs.items():
        slug, nome, sigla = UFS[u2]
        uf[u2] = {"cod": u2, "slug": slug, "nome": nome, "sigla": sigla, "mun": cods, "pop": sum(mun[c]["pop"] for c in cods), "serie": serie_de(cods)}
    br = {"pop": sum(m["pop"] for m in mun.values()), "serie": serie_de(list(mun)), "mun": list(mun)}

    def stat(serie, pop):
        f, p, v = serie[ult]
        a = serie.get(mes_antes(ult, 12))
        cob = p / pop * 100 if tem_p and pop else None
        fmil = f / pop * 1000 if pop else None
        return {"f": f, "p": p, "v": v, "medio": v / f if f else 0.0, "cob": cob, "fmil": fmil, "rel": cob if tem_p else fmil,
                "f12": a[0] if a else None, "medio12": a[2] / a[0] if a and a[0] else None, "cob12": a[1] / pop * 100 if tem_p and a and a[1] and pop else None,
                "var12": (f / a[0] - 1) * 100 if a and a[0] else None}
    for m in mun.values():
        m["u"] = stat(m["serie"], m["pop"])
    for u in uf.values():
        u["u"] = stat(u["serie"], u["pop"])
        ordem = sorted((c for c in u["mun"] if mun[c]["u"]["rel"] is not None), key=lambda c: -mun[c]["u"]["rel"])
        for pos, c in enumerate(ordem, 1):
            mun[c]["pos_cob"], mun[c]["n_cob"] = pos, len(ordem)
    br["u"] = stat(br["serie"], br["pop"])
    fonte, dados_de, curta = {"mds": (F_BF, "do MDS", "MDS"), "portal": (F_BF_PORTAL, "do Portal da Transparência", "Portal da Transparência (CGU)"),
                              "misto": (F_BF_MISTO, "do MDS e do Portal da Transparência", "MDS e Portal da Transparência")}[tipo]
    return {"meses": meses, "ult": ult, "mun": mun, "uf": uf, "br": br, "pop_ano": bf.get("pop_ano") or "", "fonte": fonte, "fonte_curta": curta, "dados_de": dados_de,
            "tipo_fonte": tipo, "portal_desde": do_portal[0] if do_portal else None, "tem_p": tem_p,
            "rot_rel": "% da população" if tem_p else "Famílias por mil hab."}


def bf_rel(x, v) -> str:
    """Proporção em relação à população: % da população (quando há pessoas) ou famílias por mil habitantes."""
    return nf(v, 1) if v is not None else "–"


def bf_busca_html(B: Base, rotulo="Busque seu município") -> str:
    return card(f'<span class="eyebrow">Busca</span><h2>{rotulo}</h2>'
                '<label class="small" for="bf-busca">Digite o nome do município (sem precisar de acento)</label>'
                '<div class="search"><input id="bf-busca" type="search" autocomplete="off" placeholder="Ex.: Salvador, Juazeiro, Santa Cruz" data-indice="/bolsa-familia/busca.json" aria-controls="bf-res"></div>'
                '<ul id="bf-res" class="busca-res" aria-live="polite"></ul>'
                f'<script src="/assets/busca.js?v={B.d["gerado_em"][:10]}" defer></script>')


def card_bf_inicio(B: Base) -> str:
    if not B.tem_bf:
        return ""
    b = B.bf["br"]["u"]
    return card('<span class="eyebrow">Bolsa Família</span><h2>Quantas famílias recebem, em cada município</h2>'
                f'<p>Em {mes_nome(B.bf["ult"])}, <strong>{milh(b["f"] / 1e6)} de famílias</strong> receberam o Bolsa Família, com repasse de {brl_abrev(b["v"])}. '
                f'Dá para consultar os números de cada um dos {nf(len(B.bf["mun"]), 0)} municípios.</p>'
                '<p><a href="/bolsa-familia/">Ver o Bolsa Família por estado e por município →</a></p>')


def _bf_graf_serie(B, slug, titulo, fonte, serie, idx, escala, unidade, nome_serie, n, casas, nota, aria, csv_href=None, csv_rotulo=None, grupo="Bolsa Família", fmt_ultimo=None):
    """Gráfico de uma coluna (idx: 0 famílias, 1 pessoas, 2 valor) do Bolsa Família, dividida por `escala`."""
    ms = sorted(serie)[-n:]
    vals = [serie[m][idx] / escala for m in ms]
    ultimo = f"{fmt_ultimo(vals[-1]) if fmt_ultimo else nf(vals[-1], casas)} ({mes_curto(ms[-1])})"
    return grafico(B, slug, titulo, B.bf["fonte"], svg_linhas([{"vals": vals, "cor": "a"}], [mes_curtinho(m) for m in ms], aria, unidade=unidade),
                   ["Mês", nome_serie], list(zip(ms, vals)), grupo, casas=casas, nota=nota, ultimo=ultimo,
                   csv_cab=["Mês", nome_serie], csv_linhas=[(m, serie[m][idx] / escala) for m in sorted(serie)], csv_href=csv_href, csv_rotulo=csv_rotulo)


def bf_texto(B: Base) -> str:
    x = B.bf
    fam = "<p><strong>Famílias</strong> são as famílias que receberam o benefício no mês" + (", e <strong>pessoas</strong>, todos os moradores dessas famílias. " if x["tem_p"] else ". ")
    val = "O <strong>valor repassado</strong> é o total pago às famílias no mês e o <strong>benefício médio</strong> é esse valor dividido pelo número de famílias. "
    if x["tem_p"]:
        rel = "A <strong>proporção da população</strong> compara as pessoas beneficiadas com a população estimada do IBGE para o município, e por isso pode ser bem alta em municípios pequenos.</p>"
    else:
        rel = ("As <strong>famílias por mil habitantes</strong> comparam o número de famílias beneficiadas com a população estimada do IBGE para o município "
               "(cada família tem, em média, mais de uma pessoa), e por isso o número pode ser alto em municípios pequenos.</p>")
    mds = "Matriz de Informação Social (MI Social) do Ministério do Desenvolvimento e Assistência Social (MDS)"
    portal = "lista mensal de pagamentos do Novo Bolsa Família, publicada pelo Portal da Transparência da Controladoria-Geral da União (CGU)"
    if x["tipo_fonte"] == "mds":
        origem = f"<p>Os dados vêm da {mds} e acompanham a folha de pagamento de cada mês. "
    elif x["tipo_fonte"] == "portal":
        origem = (f"<p>Os dados vêm da {portal}, que traz uma linha por família. O portal soma as famílias e o valor pago em cada município; o arquivo não informa o número de pessoas. "
                  "Parcelas pagas em atraso, referentes a meses anteriores, não entram na conta. ")
    else:
        origem = (f"<p>Até {mes_nome(mes_antes(x['portal_desde'], 1))}, os dados vêm da {mds}; a partir de {mes_nome(x['portal_desde'])}, da {portal}, "
                  "que não informa o número de pessoas. ")
    return ("<h2>Como ler os números do Bolsa Família</h2>" + fam + val + rel + origem + "O mês mais recente pode ser revisado depois da publicação. O portal mostra números e não avalia o programa.</p>")


def bf_comparacao(B: Base, m: dict) -> str:
    """Quadro 'este município x o estado x o Brasil'."""
    uf = B.bf["uf"][m["uf2"]]["u"]
    br = B.bf["br"]["u"]
    u = m["u"]

    def c(v, d):
        return nf(v, d) if v is not None else "–"
    rot = "Proporção da população no programa (%)" if B.bf["tem_p"] else "Famílias beneficiárias por mil habitantes"
    linhas = [[rot, c(u["rel"], 1), c(uf["rel"], 1), c(br["rel"], 1)],
              ["Benefício médio por família (R$)", c(u["medio"], 0), c(uf["medio"], 0), c(br["medio"], 0)]]
    return tabela(["Indicador", esc(m["nome"]), esc(m["sigla"]), "Brasil"], linhas, ["l", "r", "r", "r"])


# ---------------------------------------------------------------- Calendário de pagamento do Bolsa Família
# Regra do MDS: pagamento nos últimos 10 dias úteis do mês, escalonado pelo último dígito do NIS (1 no primeiro dia, 0 no último);
# em dezembro, antecipado para terminar até o dia 23. Feriados nacionais, segunda e terça de Carnaval e Corpus Christi não contam.
# A regra reproduz o calendário oficial de 2026 mês a mês (conferido em 04/12/2026); serve de previsão enquanto o ano não é publicado.
# Quando o MDS divulgar um ano (costuma sair no fim de dezembro), copiar as datas para BF_OFICIAL.
# A partir de 2027 o MDS paga em quatro dias úteis (portaria de 22/12/2026): bf_previsao ainda segue a regra antiga dos 10 dias
# e precisa ser revista antes de mostrar a previsão de 2028 (a partir de novembro de 2027).
BF_CAL_URL = "/bolsa-familia/calendario/"
BF_ORDEM_NIS = (1, 2, 3, 4, 5, 6, 7, 8, 9, 0)
BF_OFICIAL = {  # ano -> mês -> dias para NIS 1, 2, ..., 9, 0 (Portaria MDS nº 954/2023; calendário 2026 divulgado em 23/12/2025)
    2026: {1: [19, 20, 21, 22, 23, 26, 27, 28, 29, 30], 2: [12, 13, 18, 19, 20, 23, 24, 25, 26, 27], 3: [18, 19, 20, 23, 24, 25, 26, 27, 30, 31],
           4: [16, 17, 20, 22, 23, 24, 27, 28, 29, 30], 5: [18, 19, 20, 21, 22, 25, 26, 27, 28, 29], 6: [17, 18, 19, 22, 23, 24, 25, 26, 29, 30],
           7: [20, 21, 22, 23, 24, 27, 28, 29, 30, 31], 8: [18, 19, 20, 21, 24, 25, 26, 27, 28, 31], 9: [17, 18, 21, 22, 23, 24, 25, 28, 29, 30],
           # outubro a dezembro: calendário extraordinário (Portaria MDS nº 1.221, de 16/10/2026, por causa do El Niño): NIS 1 no 1º dia,
           # NIS 2 no 2º e todos os demais no 3º. Vigência de três meses, prorrogável por igual período.
           10: [19, 20] + [21] * 8, 11: [16, 17] + [18] * 8, 12: [10, 11] + [14] * 8},
    # 2027 (portaria do MDS de 22/12/2026, calendário divulgado em 24/12/2026): pagamento em quatro dias úteis seguidos.
    # Janeiro e fevereiro (transição): NIS 1, NIS 2, NIS 3 e todos os demais no 4º dia.
    # Março a dezembro: NIS 1 e 2 no 1º dia; 3, 4 e 5 no 2º; 6, 7 e 8 no 3º; 9 e 0 no 4º.
    2027: {1: [18, 19, 20] + [21] * 7, 2: [15, 16, 17] + [18] * 7,
           **{m: [d] * 2 + [d + 1] * 3 + [d + 2] * 3 + [d + 3] * 2
              for m, d in ((3, 16), (4, 13), (5, 18), (6, 15), (7, 13), (8, 17), (9, 14), (10, 19), (11, 16), (12, 14))}},
}
BF_NOTAS = {2027: "Novo modelo do MDS para 2027: o pagamento passa a ser feito em quatro dias úteis seguidos. Em janeiro e fevereiro "
                  "(transição), NIS 1, NIS 2 e NIS 3 recebem em dias separados e os demais finais juntos no quarto dia; de março a dezembro, "
                  "finais 1 e 2 no primeiro dia, 3, 4 e 5 no segundo, 6, 7 e 8 no terceiro e 9 e 0 no quarto."}
BF_EXTRA = {(2026, 10), (2026, 11), (2026, 12)}
BF_FONTES = [("MDS: Bolsa Família terá calendário de pagamentos concentrado em quatro dias úteis (calendário de 2027)",
              "https://www.gov.br/mds/pt-br/noticias-e-conteudos/Noticias/2026/bolsa-familia-tera-calendario-de-pagamentos-concentrado-em-quatro-dias-uteis"),
             ("MDS: Informe Bolsa Família nº 133 (calendário extraordinário de out. a dez. de 2026)",
              "https://www.gov.br/mds/pt-br/acoes-e-programas/bolsa-familia/informes/informe-bolsa-familia-133"),
             ("MDS: Informe Bolsa Família nº 104 (calendário de 2026)",
              "https://www.gov.br/mds/pt-br/acoes-e-programas/bolsa-familia/informes/informe-bolsa-familia-104")]
_DIAS_SEM = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")


def _pascoa(a: int) -> dt.date:
    g, c = a % 19, a // 100
    h = (c - c // 4 - (8 * c + 13) // 25 + 19 * g + 15) % 30
    i = h - (h // 28) * (1 - (h // 28) * (29 // (h + 1)) * ((21 - g) // 11))
    j = (a + a // 4 + i + 2 - c + c // 4) % 7
    m = 3 + (i - j + 40) // 44
    return dt.date(a, m, i - j + 28 - 31 * (m // 4))


def _sem_pagamento(a: int) -> set:
    p = _pascoa(a)
    fixos = {dt.date(a, m, d) for m, d in ((1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (11, 20), (12, 25))}
    return fixos | {p - dt.timedelta(48), p - dt.timedelta(47), p - dt.timedelta(2), p + dt.timedelta(60)}


def bf_previsao(a: int, m: int) -> list:
    fora = _sem_pagamento(a)
    d, uteis = dt.date(a, m, 1), []
    while d.month == m:
        if d.weekday() < 5 and d not in fora and not (m == 12 and d.day > 23):
            uteis.append(d.day)
        d += dt.timedelta(1)
    return uteis[-10:]


def bf_cal(a: int) -> tuple[dict, bool]:
    """Datas do ano (mês -> 10 dias, na ordem NIS 1..0) e se são oficiais."""
    if a in BF_OFICIAL:
        return BF_OFICIAL[a], True
    return {m: bf_previsao(a, m) for m in range(1, 13)}, False


def _data_curta(a, m, d) -> str:
    return f"{d:02d}/{m:02d} ({_DIAS_SEM[dt.date(a, m, d).weekday()]})"


def bf_proximo(hoje: dt.date) -> tuple[int, int]:
    """Mês cujo pagamento ainda não terminou (ou o seguinte)."""
    a, m = hoje.year, hoje.month
    for _ in range(3):
        cal, _of = bf_cal(a)
        if max(cal[m]) >= hoje.day or (a, m) > (hoje.year, hoje.month):
            return a, m
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    return a, m


def _bf_tabela_mes(a: int, m: int) -> str:
    cal, of = bf_cal(a)
    dias = cal[m]
    grupos = {}  # data -> finais (no calendário extraordinário vários finais recebem no mesmo dia)
    for nis, d in zip(BF_ORDEM_NIS, dias):
        grupos.setdefault(d, []).append(str(nis))
    linhas = [[(", ".join(f[:-1]) + " e " + f[-1]) if len(f) > 1 else f[0], f"<b>{_data_curta(a, m, d)}</b>"] for d, f in grupos.items()]
    return tabela(["Final do NIS", "Data do pagamento"], linhas, ["l", "l"])


def _bf_tabela_ano(a: int) -> str:
    cal, of = bf_cal(a)
    linhas = []
    for m in range(1, 13):
        ds = cal[m]
        nome = MESES[m - 1].capitalize() + (" *" if (a, m) in BF_EXTRA else "")
        linhas.append([nome] + [str(d) for d in ds])
    return tabela(["Mês"] + [f"NIS {n}" for n in BF_ORDEM_NIS], linhas, ["l"] + ["r"] * 10)


def pg_bf_cal(B: Base) -> str:
    a, m = bf_proximo(B.hoje)
    cal, of = bf_cal(a)
    dias = cal[m]
    mes_txt = f"{MESES[m - 1]} de {a}"
    if (a, m) in BF_EXTRA:
        resumo = (f"O Bolsa Família de {mes_txt} será pago em <strong>três datas</strong>: NIS final 1 em <strong>{_data_curta(a, m, dias[0])}</strong>, "
                  f"final 2 em <strong>{_data_curta(a, m, dias[1])}</strong> e todos os demais finais em <strong>{_data_curta(a, m, dias[2])}</strong>.")
    elif len(set(dias)) < len(dias):
        grupos = {}
        for nis, d in zip(BF_ORDEM_NIS, dias):
            grupos.setdefault(d, []).append(str(nis))
        partes = [("finais " + ", ".join(f[:-1]) + " e " + f[-1] if len(f) > 2 else "finais " + " e ".join(f) if len(f) == 2 else "final " + f[0])
                  + f" em <strong>{_data_curta(a, m, d)}</strong>" for d, f in grupos.items()]
        resumo = (f"O Bolsa Família de {mes_txt} {'será' if of else 'deve ser'} pago em <strong>{len(grupos)} datas</strong>, pelo final do NIS: "
                  + ", ".join(partes[:-1]) + " e " + partes[-1] + ".")
    else:
        resumo = (f"O Bolsa Família de {mes_txt} {'será' if of else 'deve ser'} pago de <strong>{_data_curta(a, m, dias[0])}</strong> (NIS final 1) "
                  f"a <strong>{_data_curta(a, m, dias[-1])}</strong> (NIS final 0), um dia para cada final do NIS.")
    prox_ano = a + 1 if m >= 11 else a
    cal2, of2 = bf_cal(prox_ano)
    hero = card('<span class="eyebrow">Bolsa Família · calendário</span><h1>Calendário do Bolsa Família: quando cai o pagamento pelo final do NIS</h1>'
                f'<p class="lede">{resumo} A data depende do último número do NIS do responsável familiar, impresso no cartão do programa.</p>'
                + ('' if of else '<p class="small">Datas previstas pela regra do MDS; o calendário oficial deste mês ainda não foi divulgado.</p>'))
    agora = card(cab(f"{MESES[m - 1].capitalize()} de {a}", f'<span class="src">{"oficial" if of else "previsão"}</span>') + _bf_tabela_mes(a, m)
                 + ('<p class="small">Calendário extraordinário de outubro a dezembro de 2026 (Portaria MDS nº 1.221/2026): o pagamento foi concentrado '
                    'em três dias por causa dos riscos do El Niño. Famílias de municípios em situação de emergência ou calamidade reconhecida '
                    'recebem todas no primeiro dia.</p>' if (a, m) in BF_EXTRA else
                    '<p class="small">Famílias de municípios em situação de emergência ou calamidade pública reconhecida costumam receber todas no primeiro dia do calendário.</p>'))
    anos = []
    for ano in sorted({a, prox_ano}):
        c_, o_ = bf_cal(ano)
        nota = (("Calendário oficial divulgado pelo MDS. " + BF_NOTAS.get(ano, "")).strip() if o_ else
                f"<b>Previsão.</b> O MDS ainda não divulgou o calendário de {ano} (o de cada ano costuma sair no fim de dezembro). "
                "As datas seguem a regra usada nos anos anteriores: os últimos 10 dias úteis de cada mês, e em dezembro até o dia 23. "
                "Essa regra reproduz todas as datas oficiais de 2026. O calendário extraordinário de três dias pode ser prorrogado, o que mudaria os primeiros meses.")
        if any((ano, mm) in BF_EXTRA for mm in range(1, 13)):
            nota += " * Outubro a dezembro de 2026: calendário extraordinário em três dias (NIS 1, NIS 2 e todos os demais)."
        anos.append(card(cab(f"Calendário {ano}" + ("" if o_ else " (previsão)"), '<span class="src">dia do mês para cada final do NIS</span>')
                         + _bf_tabela_ano(ano) + f'<p class="small">{nota}</p>'))
    duvidas = card('<h2>Perguntas frequentes</h2>'
                   '<h3>Como saber o final do meu NIS?</h3><p>É o último número antes do traço, no cartão do Bolsa Família. Também aparece nos aplicativos Bolsa Família e Caixa Tem.</p>'
                   '<h3>Perdi o dia do pagamento. E agora?</h3><p>Não perde o benefício: o valor continua disponível depois da data e pode ser sacado ou usado mais tarde. O saldo e o prazo aparecem nos aplicativos.</p>'
                   '<h3>Onde tirar dúvidas?</h3><p>No Disque Social 121 (MDS) e no atendimento da Caixa, 111. Os aplicativos Bolsa Família e Caixa Tem mostram a data e o valor de cada família.</p>'
                   f'<h3>Quantas famílias recebem na minha cidade?</h3><p><a href="/bolsa-familia/">Busque o seu município</a>: famílias, valor repassado e benefício médio, mês a mês.</p>')
    fontes = card('<h2>Fontes</h2><ul>' + "".join(f'<li><a href="{u}" rel="noopener" target="_blank">{esc(t)}</a></li>' for t, u in BF_FONTES)
                  + '</ul><p class="small">Este site não tem ligação com o governo. As datas oficiais valem sempre: confira no aplicativo do Bolsa Família.</p>')
    tit = f"Calendário do Bolsa Família {a}" + (f" e {prox_ano}" if prox_ano != a else "") + ": datas de pagamento por final do NIS"
    if (a, m) in BF_EXTRA:
        desc = (f"Bolsa Família de {mes_txt}: NIS final 1 em {dias[0]:02d}/{m:02d}, final 2 em {dias[1]:02d}/{m:02d} e demais finais em {dias[2]:02d}/{m:02d}. "
                f"Calendário completo de {a}" + (f" e previsão de {prox_ano}." if not of2 and prox_ano != a else "."))
    else:
        desc = (f"Bolsa Família de {mes_txt}: de {dias[0]:02d}/{m:02d} (NIS 1) a {dias[-1]:02d}/{m:02d} (NIS 0). Calendário completo de {a}"
                + (f" e previsão de {prox_ano}." if not of2 and prox_ano != a else "."))
    corpo = hero + agora + "".join(anos) + colunas([duvidas, fontes])
    return pagina(B, BF_CAL_URL, tit, desc, corpo, "/bolsa-familia/", [("/bolsa-familia/", "Bolsa Família"), (None, "Calendário")])


def pg_bf(B: Base) -> str:
    x = B.bf
    ult, br, u = x["ult"], x["br"], x["br"]["u"]
    lede = (f'Em {mes_nome(ult)}, <strong>{milh(u["f"] / 1e6)} de famílias</strong> receberam o Bolsa Família'
            + (f', num total de {milh(u["p"] / 1e6)} de pessoas' + (f' ({nf(u["cob"], 1)}% da população)' if u["cob"] else "") if x["tem_p"] else "")
            + f'. O repasse do mês foi de <strong>{brl_abrev(u["v"])}</strong>, com benefício médio de <strong>R$ {nf(u["medio"], 0)}</strong> por família.')
    if u["f12"]:
        lede += f' Há 12 meses eram {milh(u["f12"] / 1e6)} de famílias.'
    hero = card('<span class="eyebrow">Bolsa Família</span><h1>Bolsa Família por estado e por município</h1>' f'<p class="lede">{lede}</p>')
    tiles = [tile(f"Famílias · {mes_curtinho(ult)}", nf(u["f"] / 1e6, 1), _un(u["f"] / 1e6, "milhão", "milhões"), chg(u["var12"], 1, "%", " em 12 meses") if u["var12"] is not None else "", "a"),
             tile("Valor repassado no mês", *brl_partes(u["v"]), "", "b"),
             tile("Benefício médio", nf(u["medio"], 0), "R$ por família", chg(u["medio"] - u["medio12"], 0, " R$", " em 12 meses") if u["medio12"] is not None else "", "k"),
             (tile("Pessoas no programa", nf(u["cob"], 1) if u["cob"] else nf(u["p"] / 1e6, 1), "% da população" if u["cob"] else _un(u["p"] / 1e6, "milhão", "milhões"), "", "g") if x["tem_p"]
              else tile("Famílias por mil habitantes", nf(u["fmil"], 0) if u["fmil"] is not None else "–", "famílias para cada mil pessoas", "", "g"))]
    ultimo_fam = f"{nf(u['f'] / 1e6, 2)} milhões de famílias ({mes_curto(ult)})".replace("1,00 milhões", "1,00 milhão")
    nota_fam = f'<p class="small">Soma de todos os municípios, mês a mês, a partir de {mes_nome(x["meses"][0])}.</p>'
    if x["tem_p"]:
        fam = grafico(B, "bolsa-familia-familias", "Famílias e pessoas no Bolsa Família (milhões)", x["fonte"],
                      svg_linhas([{"vals": [br["serie"][m][1] / 1e6 for m in x["meses"]], "cor": "b"}, {"vals": [br["serie"][m][0] / 1e6 for m in x["meses"]], "cor": "a"}],
                                 [mes_curtinho(m) for m in x["meses"]], "Gráfico do número de famílias e de pessoas atendidas pelo Bolsa Família no Brasil, em milhões, mês a mês", unidade="milhões"),
                      ["Mês", "Famílias (milhões)", "Pessoas (milhões)"], [(m, br["serie"][m][0] / 1e6, br["serie"][m][1] / 1e6) for m in x["meses"]], "Bolsa Família", casas=2,
                      legenda=legenda_linhas(("a", "Famílias"), ("b", "Pessoas")), nota=nota_fam, ultimo=ultimo_fam,
                      csv_cab=["Mês", "Famílias beneficiárias", "Pessoas beneficiárias", "Valor repassado (R$)"], csv_linhas=[(m, *br["serie"][m]) for m in x["meses"]])
    else:
        fam = grafico(B, "bolsa-familia-familias", "Famílias no Bolsa Família (milhões)", x["fonte"],
                      svg_linhas([{"vals": [br["serie"][m][0] / 1e6 for m in x["meses"]], "cor": "a"}], [mes_curtinho(m) for m in x["meses"]],
                                 "Gráfico do número de famílias atendidas pelo Bolsa Família no Brasil, em milhões, mês a mês", unidade="milhões"),
                      ["Mês", "Famílias (milhões)"], [(m, br["serie"][m][0] / 1e6) for m in x["meses"]], "Bolsa Família", casas=2, nota=nota_fam, ultimo=ultimo_fam,
                      csv_cab=["Mês", "Famílias beneficiárias", "Valor repassado (R$)"], csv_linhas=[(m, br["serie"][m][0], br["serie"][m][2]) for m in x["meses"]])
    val = grafico(B, "bolsa-familia-valor-repassado", "Valor repassado pelo Bolsa Família (R$ bilhões por mês)", x["fonte"],
                  svg_linhas([{"vals": [br["serie"][m][2] / 1e9 for m in x["meses"]], "cor": "a"}], [mes_curtinho(m) for m in x["meses"]],
                             "Gráfico do valor mensal repassado pelo Bolsa Família no Brasil, em R$ bilhões", unidade="R$ bilhões"),
                  ["Mês", "Valor repassado (R$ bi)"], [(m, br["serie"][m][2] / 1e9) for m in x["meses"]], "Bolsa Família", casas=2,
                  nota='<p class="small">Valores correntes (sem descontar a inflação).</p>', ultimo=f"R$ {nf(u['v'] / 1e9, 2)} bilhões ({mes_curto(ult)})",
                  csv_cab=["Mês", "Valor repassado (R$)"], csv_linhas=[(m, br["serie"][m][2]) for m in x["meses"]])
    med = grafico(B, "bolsa-familia-beneficio-medio", "Benefício médio por família (R$)", x["fonte"],
                  svg_linhas([{"vals": [br["serie"][m][2] / br["serie"][m][0] for m in x["meses"]], "cor": "b"}], [mes_curtinho(m) for m in x["meses"]],
                             "Gráfico do benefício médio por família do Bolsa Família, em reais, mês a mês", unidade="R$ por família"),
                  ["Mês", "Benefício médio (R$)"], [(m, br["serie"][m][2] / br["serie"][m][0]) for m in x["meses"]], "Bolsa Família", casas=0,
                  nota='<p class="small">Valor repassado dividido pelo número de famílias do mês, em valores correntes.</p>', ultimo=f"R$ {nf(u['medio'], 0)} ({mes_curto(ult)})",
                  csv_cab=["Mês", "Benefício médio por família (R$)"], csv_linhas=[(m, br["serie"][m][2] / br["serie"][m][0]) for m in x["meses"]])

    ufs = sorted(x["uf"].values(), key=lambda a: -a["u"]["f"])
    linhas_uf = [[f'<a href="/bolsa-familia/{a["slug"]}/">{esc(a["nome"])}</a>', nf(a["u"]["f"], 0), bf_rel(x, a["u"]["rel"]), brl_abrev(a["u"]["v"]),
                  nf(a["u"]["medio"], 0), (sinal(a["u"]["var12"], 1) + "%") if a["u"]["var12"] is not None else "–"] for a in ufs]
    tab_uf = card(cab("Por estado", f'<span class="src">{mes_nome(ult)}</span>') +
                  tabela(["Estado", "Famílias", x["rot_rel"], "Valor no mês", "Médio (R$)", "Famílias vs. 12m"], linhas_uf, ["l", "r", "r", "r", "r", "r"]) +
                  f'<span class="src">Fonte: {esc(x["fonte"])}. Clique no estado para ver todos os municípios.</span>')
    grandes = sorted(x["mun"].values(), key=lambda m: -m["u"]["f"])[:15]
    top = card(cab("Maiores municípios", f'<span class="src">{mes_nome(ult)}</span>') +
               tabela(["Município", "Famílias", x["rot_rel"]],
                      [[f'<a href="/bolsa-familia/{m["uf_slug"]}/{m["slug"]}/">{esc(m["nome"])} ({m["sigla"]})</a>', nf(m["u"]["f"], 0), bf_rel(x, m["u"]["rel"])] for m in grandes],
                      ["l", "r", "r"]) +
               '<span class="src">Os 15 municípios com mais famílias no programa. Fonte: ' + esc(x["fonte_curta"]) + '; população: IBGE.</span>')
    prop = sorted((m for m in x["mun"].values() if m["u"]["rel"] is not None and m["pop"] >= 20000), key=lambda m: -m["u"]["rel"])[:15]
    top2 = card(cab("Maior proporção da população", f'<span class="src">{mes_nome(ult)}</span>') +
                tabela(["Município", x["rot_rel"], "Famílias"],
                       [[f'<a href="/bolsa-familia/{m["uf_slug"]}/{m["slug"]}/">{esc(m["nome"])} ({m["sigla"]})</a>', bf_rel(x, m["u"]["rel"]), nf(m["u"]["f"], 0)] for m in prop], ["l", "r", "r"]) +
                '<span class="src">Entre os municípios com 20 mil habitantes ou mais, os 15 com ' + ("maior parcela da população atendida" if x["tem_p"] else "mais famílias atendidas para cada mil habitantes")
                + f'. Fonte: {esc(x["fonte_curta"])}; população estimada pelo IBGE.</span>')
    texto = card(bf_texto(B) + f'<p class="small">População estimada pelo IBGE para {esc(x["pop_ano"])}. Todos os números por município e mês estão em <a href="/dados/bolsa-familia-municipios.csv" download>um arquivo CSV</a>.</p>')
    pa, pm = bf_proximo(B.hoje)
    atalho = (f'<p class="destaque-link"><a class="ir" href="{BF_CAL_URL}">Quando cai o Bolsa Família de {MESES[pm - 1]}? '
              f'Veja o calendário pelo final do NIS</a></p>')
    corpo = f'{hero}{atalho}<div class="tiles">{"".join(tiles)}</div>{bf_busca_html(B)}{colunas([fam, val, med, top])}{tab_uf}{colunas([top2, texto])}'
    return pagina(B, "/bolsa-familia/", f"Bolsa Família por município: {milh(u['f'] / 1e6)} de famílias em {mes_nome(ult)}",
                  f"{milh(u['f'] / 1e6)} de famílias receberam o Bolsa Família em {mes_nome(ult)}, com repasse de {brl_abrev(u['v'])}. Busque o seu município e veja famílias, valor repassado e benefício médio, com dados {x['dados_de']}.",
                  corpo, "/bolsa-familia/", [(None, "Bolsa Família")])


def pg_bf_uf(B: Base, a: dict) -> str:
    x = B.bf
    ult, u = x["ult"], a["u"]
    lede = (f'Em {mes_nome(ult)}, <strong>{nf(u["f"], 0)} famílias</strong> {uf_de(a["cod"], esc(a["nome"]))} receberam o Bolsa Família'
            + (f' ({nf(u["p"], 0)} pessoas' + (f', {nf(u["cob"], 1)}% da população' if u["cob"] else "") + ")" if x["tem_p"]
               else (f' ({nf(u["fmil"], 0)} para cada mil habitantes)' if u["fmil"] is not None else "")) + f'. O repasse do mês foi de <strong>{brl_abrev(u["v"])}</strong>, com benefício médio de <strong>R$ {nf(u["medio"], 0)}</strong>.')
    if u["f12"]:
        lede += f' Há 12 meses eram {nf(u["f12"], 0)} famílias ({sinal(u["var12"], 1)}%).'
    hero = card(f'<span class="eyebrow">Bolsa Família · {esc(a["sigla"])}</span><h1>Bolsa Família {uf_em(a["cod"], esc(a["nome"]))}: famílias por município</h1><p class="lede">{lede}</p>')
    tiles = [tile(f"Famílias · {mes_curtinho(ult)}", nf(u["f"], 0), "", chg(u["var12"], 1, "%", " em 12 meses") if u["var12"] is not None else "", "a"),
             tile("Valor repassado no mês", *brl_partes(u["v"]), "", "b"),
             tile("Benefício médio", nf(u["medio"], 0), "R$ por família", chg(u["medio"] - u["medio12"], 0, " R$", " em 12 meses") if u["medio12"] is not None else "", "k"),
             (tile("Pessoas no programa", nf(u["cob"], 1) if u["cob"] else nf(u["p"], 0), "% da população" if u["cob"] else "", "", "g") if x["tem_p"]
              else tile("Famílias por mil habitantes", nf(u["fmil"], 0) if u["fmil"] is not None else "–", "famílias para cada mil pessoas", "", "g"))]
    csv_href = "/dados/bolsa-familia-municipios.csv"
    g1 = _bf_graf_serie(B, f"bf-uf-{a['slug']}-familias", f"Famílias no Bolsa Família {uf_em(a['cod'], a['nome'])} (mil)", x["fonte"], a["serie"], 0, 1000.0, "mil famílias", "Famílias (mil)", 60, 1,
                        '<p class="small">Soma dos municípios do estado, mês a mês.</p>', f"Gráfico do número de famílias no Bolsa Família {uf_em(a['cod'], a['nome'])}, em milhares, mês a mês",
                        csv_href=csv_href, csv_rotulo="Baixar CSV de todos os municípios", grupo="Bolsa Família por estado")
    g2 = _bf_graf_serie(B, f"bf-uf-{a['slug']}-valor", f"Valor repassado {uf_em(a['cod'], a['nome'])} (R$ milhões por mês)", x["fonte"], a["serie"], 2, 1e6, "R$ milhões", "Valor repassado (R$ milhões)", 60, 1,
                        '<p class="small">Valores correntes (sem descontar a inflação).</p>', f"Gráfico do valor mensal repassado pelo Bolsa Família {uf_em(a['cod'], a['nome'])}, em R$ milhões",
                        csv_href=csv_href, csv_rotulo="Baixar CSV de todos os municípios", grupo="Bolsa Família por estado")
    muns = sorted((x["mun"][c] for c in a["mun"]), key=lambda m: -m["u"]["f"])
    linhas = [[f'<a href="/bolsa-familia/{m["uf_slug"]}/{m["slug"]}/">{esc(m["nome"])}</a>', nf(m["u"]["f"], 0), bf_rel(x, m["u"]["rel"]), brl_abrev(m["u"]["v"]), nf(m["u"]["medio"], 0),
               (sinal(m["u"]["var12"], 1) + "%") if m["u"]["var12"] is not None else "–"] for m in muns]
    tab = card(cab(f"Os {len(muns)} municípios {uf_de(a['cod'], esc(a['nome']))}", f'<span class="src">{mes_nome(ult)}</span>') +
               tabela(["Município", "Famílias", x["rot_rel"], "Valor no mês", "Médio (R$)", "Famílias vs. 12m"], linhas, ["l", "r", "r", "r", "r", "r"]) +
               f'<span class="src">Em ordem de número de famílias. Fonte: {esc(x["fonte"])}.</span>')
    texto = card(bf_texto(B) + '<p class="small"><a href="/bolsa-familia/">Voltar ao Bolsa Família no Brasil</a></p>')
    corpo = f'{hero}<div class="tiles">{"".join(tiles)}</div>{bf_busca_html(B, "Busque um município")}{colunas([g1, g2])}{tab}{texto}'
    return pagina(B, f"/bolsa-familia/{a['slug']}/", f"Bolsa Família {uf_em(a['cod'], a['nome'])}: {nf(u['f'], 0)} famílias em {mes_nome(ult)}",
                  f"{nf(u['f'], 0)} famílias {uf_de(a['cod'], a['nome'])} receberam o Bolsa Família em {mes_nome(ult)}, com repasse de {brl_abrev(u['v'])}. Veja os números de cada município do estado, com dados {x['dados_de']}.",
                  corpo, "/bolsa-familia/", [("/bolsa-familia/", "Bolsa Família"), (None, a["nome"])])


def pg_bf_mun(B: Base, m: dict) -> str:
    x = B.bf
    ult, u = x["ult"], m["u"]
    uf = x["uf"][m["uf2"]]
    nome = f'{m["nome"]} ({m["sigla"]})'
    lede = f'Em {mes_nome(ult)}, <strong>{nf(u["f"], 0)} famílias</strong> de {esc(m["nome"])} ({m["sigla"]}) receberam o Bolsa Família'
    if u["cob"] is not None:
        lede += f', ou seja, {nf(u["p"], 0)} pessoas, <strong>{nf(u["cob"], 1)}% da população</strong> estimada pelo IBGE'
    elif not x["tem_p"] and u["fmil"] is not None:
        lede += f', o equivalente a <strong>{nf(u["fmil"], 1)} famílias para cada mil habitantes</strong> (população estimada pelo IBGE)'
    lede += f'. O repasse do mês foi de <strong>{brl_abrev(u["v"])}</strong>, com benefício médio de <strong>R$ {nf(u["medio"], 0)}</strong> por família.'
    if u["f12"]:
        lede += f' Há 12 meses eram {nf(u["f12"], 0)} famílias ({sinal(u["var12"], 1)}%).'
    if m.get("pos_cob"):
        lede += f' Em proporção da população, {esc(m["nome"])} ocupa a {m["pos_cob"]}ª posição entre os {m["n_cob"]} municípios {uf_de(m["uf2"], esc(uf["nome"]))}.'
    _pa, _pm = bf_proximo(B.hoje)
    hero = card(f'<span class="eyebrow">Bolsa Família · {esc(uf["nome"])}</span><h1>Bolsa Família em {esc(nome)}</h1><p class="lede">{lede}</p>'
                f'<p class="small"><a href="{BF_CAL_URL}">Quando cai o pagamento de {MESES[_pm - 1]}? Veja o calendário pelo final do NIS →</a></p>')
    tiles = [tile(f"Famílias · {mes_curtinho(ult)}", nf(u["f"], 0), "", chg(u["var12"], 1, "%", " em 12 meses") if u["var12"] is not None else "", "a"),
             (tile("Pessoas no programa", nf(u["p"], 0), "", f'<span class="chg flat">● {nf(u["cob"], 1)}% da população</span>' if u["cob"] is not None else "", "g") if x["tem_p"]
              else tile("Famílias por mil habitantes", nf(u["fmil"], 1) if u["fmil"] is not None else "–", "famílias para cada mil pessoas", "", "g")),
             tile("Valor repassado no mês", *brl_partes(u["v"]), "", "b"),
             tile("Benefício médio", nf(u["medio"], 0), "R$ por família", chg(u["medio"] - u["medio12"], 0, " R$", " em 12 meses") if u["medio12"] is not None else "", "k")]
    ms = sorted(m["serie"])[-36:]
    medio = lambda k: m["serie"][k][2] / m["serie"][k][0] if m["serie"][k][0] else None   # mês sem família paga: sem benefício médio
    csv_href = "/dados/bolsa-familia-municipios.csv"
    fonte = f'{x["fonte"]}'
    svg = svg_linhas([{"vals": [m["serie"][k][0] for k in ms], "cor": "a"}], [mes_curtinho(k) for k in ms], f"Gráfico do número de famílias no Bolsa Família em {m['nome']} ({m['sigla']}), mês a mês", unidade="famílias")
    if x["tem_p"]:
        cabec = ["Mês", "Famílias", "Pessoas", "Valor repassado (R$)", "Benefício médio (R$)"]
        linhas = [(k, m["serie"][k][0], m["serie"][k][1], m["serie"][k][2], medio(k)) for k in ms]
    else:
        cabec = ["Mês", "Famílias", "Valor repassado (R$)", "Benefício médio (R$)"]
        linhas = [(k, m["serie"][k][0], m["serie"][k][2], medio(k)) for k in ms]
    g = grafico(B, "bf-municipio", f"Famílias no Bolsa Família em {m['nome']} ({m['sigla']})", fonte, svg, cabec, linhas, "Bolsa Família", casas=0,
                nota='<p class="small">Famílias que receberam o benefício em cada mês, nos últimos 36 meses. A tabela traz também ' + ("pessoas, " if x["tem_p"] else "") + 'valor repassado e benefício médio.</p>',
                ultimo=f"{nf(u['f'], 0)} famílias ({mes_curto(ult)})", csv_href=csv_href, csv_rotulo="Baixar CSV de todos os municípios")
    comp = card(cab("Comparação") + bf_comparacao(B, m) +
                f'<span class="src">Município, estado e Brasil em {mes_nome(ult)}. População estimada pelo IBGE para {esc(x["pop_ano"])}.</span>')
    texto = card(bf_texto(B) + f'<p class="small"><a href="/bolsa-familia/{m["uf_slug"]}/">Ver todos os municípios {uf_de(m["uf2"], esc(uf["nome"]))}</a> · <a href="/bolsa-familia/">Bolsa Família no Brasil</a></p>')
    corpo = f'{hero}<div class="tiles">{"".join(tiles)}</div>{bf_busca_html(B, "Busque outro município")}{colunas([g, comp])}{texto}'
    return pagina(B, f"/bolsa-familia/{m['uf_slug']}/{m['slug']}/", f"Bolsa Família em {nome}: {nf(u['f'], 0)} famílias em {mes_nome(ult)}",
                  f"{nf(u['f'], 0)} famílias de {m['nome']} ({m['sigla']}) receberam o Bolsa Família em {mes_nome(ult)}"
                  + (f", {nf(u['cob'], 1)}% da população" if u["cob"] is not None else f", {nf(u['fmil'], 1)} para cada mil habitantes" if u["fmil"] is not None else "") + f", com repasse de {brl_abrev(u['v'])}. Evolução mensal e comparação com o estado, com dados {x['dados_de']}.",
                  corpo, "/bolsa-familia/", [("/bolsa-familia/", "Bolsa Família"), (f"/bolsa-familia/{m['uf_slug']}/", uf["nome"]), (None, m["nome"])])


def bf_indice(B: Base) -> str:
    """Índice de busca (JSON compacto): [nome, sigla, endereço, famílias, % da população]."""
    # o sexto item ("m") avisa a página de busca que a proporção é em famílias por mil habitantes, e não em % da população
    sufixo = [] if B.bf["tem_p"] else ["m"]
    itens = [[m["nome"], m["sigla"], f'/bolsa-familia/{m["uf_slug"]}/{m["slug"]}/', m["u"]["f"], round(m["u"]["rel"], 1) if m["u"]["rel"] is not None else None] + sufixo
             for m in sorted(B.bf["mun"].values(), key=lambda m: -m["u"]["f"])]
    return json.dumps(itens, ensure_ascii=False, separators=(",", ":"))


def bf_painel_csv(B: Base):
    """Todos os municípios e meses, em formato longo (um arquivo só)."""
    x = B.bf
    linhas = []
    for cod in sorted(x["mun"]):
        m = x["mun"][cod]
        for k in x["meses"]:
            s = m["serie"].get(k)
            if s:
                linhas.append((cod, m["nome"], m["sigla"], k, s[0], s[1] or "", s[2]))      # o Portal da Transparência não traz pessoas: célula vazia
    return linhas


# Sugestões e críticas: a mensagem chega por e-mail via FormSubmit (sem cadastro e sem servidor próprio).
# Para esconder o e-mail do HTML, troque FORM_EMAIL pelo código aleatório que o FormSubmit envia após a ativação.
FORM_EMAIL = "oleoemnumeros@gmail.com"
FORM_JS = """<script>
(function () {
  var f = document.getElementById("sug"); if (!f || !window.fetch) return;
  var msg = document.getElementById("sug-msg"), ok = document.getElementById("enviado"), b = f.querySelector("button");
  try { var r = document.referrer; if (r && new URL(r).host === location.host && r.indexOf("/sugestoes/") < 0) f.elements.pagina.value = r; } catch (e) {}
  f.addEventListener("submit", function (ev) {
    ev.preventDefault();
    if (f.elements._honey.value) return;
    b.disabled = true; msg.textContent = "Enviando…";
    var d = {}; new FormData(f).forEach(function (v, k) { if (k !== "_next") d[k] = v; });
    fetch("https://formsubmit.co/ajax/__EMAIL__", {method: "POST", headers: {"Content-Type": "application/json", "Accept": "application/json"}, body: JSON.stringify(d)})
      .then(function (x) { return x.json(); })
      .then(function (j) {
        if (j && (j.success === true || j.success === "true")) { ok.className += " on"; f.hidden = true; ok.focus(); }
        else throw new Error("falhou");
      })
      .catch(function () { b.disabled = false; msg.textContent = "Não foi possível enviar agora. Tente de novo em instantes ou escreva para __EMAIL__."; });
  });
})();
</script>"""


def form_sugestoes(nome_site: str, base: str) -> str:
    """Corpo da página /sugestoes/: formulário com envio sem sair da página e alternativa sem JavaScript."""
    return (
        '<p class="lede">Viu um erro, sentiu falta de um dado ou tem uma ideia? Escreva aqui. Cada mensagem chega ao e-mail do portal e é lida por uma pessoa.</p>'
        '<div class="sug-ok" id="enviado" tabindex="-1" role="status"><strong>Mensagem enviada. Obrigado!</strong>'
        '<p>Lemos todas. Se você deixou um e-mail, a resposta vai para ele.</p></div>'
        f'<form class="sug" id="sug" method="post" action="https://formsubmit.co/{FORM_EMAIL}">'
        '<label>Tipo de mensagem<select name="tipo"><option>Sugestão</option><option>Crítica</option>'
        '<option>Erro em um dado ou página</option><option>Outro assunto</option></select></label>'
        '<label>Sua mensagem<textarea name="mensagem" required minlength="10" maxlength="3000" rows="6" placeholder="Conte o que você viu, sentiu falta ou sugere. Se for um erro, diga a página e o número."></textarea></label>'
        '<label><span>Seu nome <span class="opc">(opcional)</span></span><input name="nome" maxlength="80" autocomplete="name"></label>'
        '<label><span>Seu e-mail, se quiser resposta <span class="opc">(opcional)</span></span><input type="email" name="email" maxlength="120" autocomplete="email"></label>'
        f'<input type="hidden" name="_subject" value="[{esc(nome_site)}] Sugestão ou crítica">'
        '<input type="hidden" name="_template" value="table">'
        f'<input type="hidden" name="_next" value="{base}/sugestoes/#enviado">'
        f'<input type="hidden" name="site" value="{esc(nome_site)}">'
        '<input type="hidden" name="pagina" value="">'
        '<input class="hp" type="text" name="_honey" tabindex="-1" autocomplete="off" aria-hidden="true">'
        '<button type="submit">Enviar mensagem</button>'
        '<p class="sug-msg" id="sug-msg" role="status" aria-live="polite"></p></form>'
        '<p class="small">O envio passa pelo serviço FormSubmit (formsubmit.co), que entrega a mensagem ao e-mail do portal. '
        'Não pedimos cadastro nem guardamos mais nada além do que você escrever. '
        f'Se preferir, escreva direto para <a href="mailto:{FORM_EMAIL}">{FORM_EMAIL}</a>.</p>'
        + FORM_JS.replace("__EMAIL__", FORM_EMAIL))


def pg_sugestoes(B: Base) -> str:
    corpo = card('<span class="eyebrow">Fale com a gente</span><h1>Sugestões e críticas</h1>' + form_sugestoes("Economia em Números", BASE))
    return pagina(B, "/sugestoes/", "Sugestões e críticas | Economia em Números",
                  "Envie uma sugestão, crítica ou correção para o Economia em Números. A mensagem chega por e-mail e é lida por uma pessoa.",
                  corpo, "/sugestoes/", [(None, "Sugestões e críticas")])


# ---------------------------------------------------------------- Radar do Município (teste com lista de espera)
# O Radar ainda não existe: o bloco mede o interesse. Critério: 30 cadastros em 30 dias a partir da publicação.
# Eventos no GoatCounter: radar/clique/<origem>/<ibge> (abriu o formulário) e radar/cadastro/<origem>/<ibge> (enviou).
RADAR_PRECO = "R$ 29,90"
RADAR_TERMO = "Aceito receber por e-mail avisos sobre o Radar do Município"


def junta_e(itens: list) -> str:
    return itens[0] if len(itens) == 1 else ", ".join(itens[:-1]) + " e " + itens[-1]


def radar_card(m: dict, origem: str) -> str:
    """Lista de espera do Radar na ficha e na página de FPM. Só cita royalties e exportações onde a cidade tem página desses dados."""
    cid = f"{m['nome']} ({m['sigla']})"
    temas = junta_e(["FPM"] + (["royalties"] if m["links"].get("oleo") else []) + (["exportações"] if m["links"].get("comex") else []))
    return ('<div class="card radar"><span class="eyebrow">Em teste · lista de espera</span>'
            f'<h2>Radar de {esc(m["nome"])}</h2>'
            f'<p>Um aviso por e-mail quando sair dado novo da cidade: {temas}, com a variação e a posição no ranking. '
            f'O Radar ainda não existe: queremos saber se interessa. O preço em estudo é de {RADAR_PRECO} por mês. Entrar na lista é grátis e não gera cobrança.</p>'
            f'<details><summary data-goatcounter-click="radar/clique/{origem}/{m["cod"]}" data-goatcounter-title="Radar: abriu o formulário">Quero saber do Radar</summary>'
            f'<form class="sug radar-form" method="post" action="https://formsubmit.co/{FORM_EMAIL}" data-ajax="https://formsubmit.co/ajax/{FORM_EMAIL}" '
            f'data-evento="radar/cadastro/{origem}/{m["cod"]}">'
            '<label>Seu e-mail<input type="email" name="email" required maxlength="120" autocomplete="email"></label>'
            f'<label class="aceite"><input type="checkbox" name="consentimento" value="{RADAR_TERMO}" required>'
            f'<span>{RADAR_TERMO}. Posso sair da lista quando quiser. <a href="/privacidade/#radar">Como usamos o seu e-mail</a></span></label>'
            f'<input type="hidden" name="_subject" value="[Radar] {esc(cid)}"><input type="hidden" name="_template" value="table">'
            f'<input type="hidden" name="cidade" value="{esc(cid)}"><input type="hidden" name="ibge" value="{m["cod"]}">'
            f'<input type="hidden" name="origem" value="economia-{origem}">'
            '<input class="hp" type="text" name="_honey" tabindex="-1" autocomplete="off" aria-hidden="true">'
            '<button type="submit">Entrar na lista</button><p class="sug-msg" role="status" aria-live="polite"></p></form></details></div>'
            '<script src="/assets/radar.js" defer></script>')


# Google AdSense (anúncios automáticos; o ads.txt na raiz autoriza a conta)
ADSENSE_CLIENT = "ca-pub-6821901461220676"

# Páginas de privacidade e contato (exigidas para anúncios e boa prática de LGPD). O texto é o mesmo em toda a Família em Números.
PRIVACIDADE_HTML = """<p class="lede">Esta página explica quais dados o __NOME__ coleta, por que coleta e quais são os seus direitos. Em resumo: a consulta é livre e sem cadastro, não vendemos dados e não usamos cookies de rastreamento próprios.</p>
<p class="small">Última atualização: 28 de dezembro de 2026.</p>

<h2>Quem somos</h2>
<p>O __NOME__ faz parte da Família em Números, um grupo de portais independentes que organizam dados públicos do Brasil. Não temos ligação com órgãos do governo nem com as empresas citadas nos dados. Para qualquer assunto de privacidade, escreva para <a href="mailto:__EMAIL__">__EMAIL__</a>.</p>

<h2>O que coletamos e para quê</h2>
<ul>
<li><strong>Estatísticas de visitas.</strong> Usamos o GoatCounter, um contador sem cookies que guarda dados agregados, como a página aberta, o site de origem, o tipo de aparelho e de navegador e o país. Ele não identifica quem visita. Serve para saber quais páginas são úteis.</li>
<li><strong>Mensagens.</strong> Se você usar o formulário de <a href="__HREF_SUG__">Sugestões e críticas</a> ou escrever para o e-mail do portal, recebemos o que você escrever e, se informar, o seu nome e o seu e-mail. Usamos só para ler e responder. O formulário é entregue pelo serviço FormSubmit (formsubmit.co).</li>
<li id="radar"><strong>Lista de espera do Radar do Município.</strong> Se você entrar na lista, recebemos o seu e-mail, a cidade escolhida e a página de onde veio, com base no seu consentimento. Usamos só para avisar sobre o Radar. O envio passa pelo FormSubmit, que guarda uma cópia por 30 dias. Para sair da lista, escreva para <a href="mailto:__EMAIL__">__EMAIL__</a> e apagamos o seu e-mail. Se o Radar não for adiante, a lista inteira é apagada.</li>
<li><strong>Dados técnicos de acesso.</strong> O site é hospedado no GitHub Pages, que, como qualquer servidor, pode registrar o endereço IP de quem acessa. As fontes de letra vêm do Google Fonts, que também recebe o endereço IP de quem abre a página.__MAPA__</li>
</ul>

<h2>Anúncios</h2>
<p>Podemos exibir anúncios do Google AdSense para custear o projeto. Quando houver anúncios, o Google e os seus parceiros podem usar cookies e identificadores do navegador para mostrar anúncios com base nas suas visitas a este e a outros sites. Você pode gerenciar ou desativar a personalização em <a href="https://adssettings.google.com" rel="noopener" target="_blank">adssettings.google.com</a>, saber mais em <a href="https://policies.google.com/technologies/ads?hl=pt-BR" rel="noopener" target="_blank">como o Google usa dados de sites parceiros</a> e bloquear cookies nas configurações do seu navegador. Os anúncios não mudam os números mostrados nem a forma como os dados são organizados.</p>

<h2>Cookies e armazenamento no navegador</h2>
<p>O __NOME__ não define cookies de rastreamento. Para lembrar uma preferência, como o período escolhido nos gráficos, o site usa o armazenamento local do seu navegador. Essa informação fica no seu aparelho e não é enviada a nós. Se houver anúncios, os cookies serão os do Google, descritos acima.</p>

<h2>O que publicamos</h2>
<p>Os números vêm de bases públicas e aparecem de forma agregada (país, estado, município, empresa, campo, aeroporto ou rota, por exemplo). O site não pede nem publica dados pessoais de pessoas físicas.</p>

<h2>Compartilhamento</h2>
<p>Não vendemos nem alugamos dados. Os serviços citados acima (__SERV__) recebem apenas o que é necessário para funcionar.</p>

<h2>Seus direitos</h2>
<p>Pela Lei Geral de Proteção de Dados (Lei nº 13.709/2018), você pode pedir a confirmação de que tratamos dados seus, o acesso, a correção ou a eliminação deles, entre outros direitos. Escreva para <a href="mailto:__EMAIL__">__EMAIL__</a>. Guardamos as mensagens só pelo tempo necessário para responder e as apagamos quando você pedir.</p>

<h2>Mudanças nesta página</h2>
<p>Podemos atualizar este texto. A data da última atualização fica no topo. Dúvidas? Veja a página de <a href="__HREF_CONT__">contato</a>.</p>"""

CONTATO_HTML = """<p class="lede">Encontrou um erro, tem uma sugestão ou quer falar com a gente? Escreva para <a href="mailto:__EMAIL__">__EMAIL__</a> ou use o <a href="__HREF_SUG__">formulário de sugestões e críticas</a>. Lemos todas as mensagens e respondemos quando você deixa um e-mail para retorno.</p>

<h2>Sobre o que você pode escrever</h2>
<ul>
<li><strong>Erro em um dado ou página.</strong> Envie o endereço da página e o número que parece errado. Conferimos na fonte oficial e corrigimos.</li>
<li><strong>Sugestões.</strong> Um dado que faz falta, uma página nova ou uma melhoria no site.</li>
<li><strong>Imprensa e parcerias.</strong> Uso dos dados em reportagens, estudos e projetos. Os dados são públicos, mas gostamos de saber onde são usados.</li>
<li><strong>Privacidade.</strong> Pedidos sobre dados pessoais, conforme a <a href="__HREF_PRIV__">política de privacidade</a>.</li>
</ul>

<h2>Importante</h2>
<p>O __NOME__ é um projeto independente, sem ligação com órgãos do governo nem com as empresas citadas nos dados. __ESPECIFICO__</p>
<p class="small">O __NOME__ faz parte da Família em Números, um grupo de portais que organizam dados públicos do Brasil.</p>"""

_ESPECIFICO = 'O site mostra totais por estado e por município e não tem acesso a dados de pessoas. Para consultar o seu Bolsa Família ou outro benefício, use os canais oficiais do governo.'


def _texto_legal(modelo: str) -> str:
    """Troca os marcadores do texto pelo nome do portal, e-mail e endereços das páginas."""
    trocas = {"__NOME__": "Economia em Números", "__EMAIL__": FORM_EMAIL, "__SERV__": "GoatCounter, FormSubmit, GitHub e Google", "__MAPA__": "",
              "__HREF_SUG__": "/sugestoes/", "__HREF_CONT__": "/contato/", "__HREF_PRIV__": "/privacidade/", "__ESPECIFICO__": _ESPECIFICO}
    for k, v in trocas.items():
        modelo = modelo.replace(k, v)
    return modelo


def pg_privacidade(B: Base) -> str:
    corpo = card('<span class="eyebrow">Privacidade</span><h1>Política de privacidade</h1>' + _texto_legal(PRIVACIDADE_HTML))
    return pagina(B, "/privacidade/", "Privacidade | Economia em Números",
                  "Como o Economia em Números trata dados: o que coleta, anúncios do Google AdSense, cookies e seus direitos pela LGPD.",
                  corpo, "/privacidade/", [(None, "Privacidade")])


def pg_contato(B: Base) -> str:
    corpo = card('<span class="eyebrow">Fale com a gente</span><h1>Contato</h1>' + _texto_legal(CONTATO_HTML))
    return pagina(B, "/contato/", "Contato | Economia em Números",
                  "Fale com o Economia em Números: e-mail, formulário de sugestões, erros em dados, imprensa e parcerias.",
                  corpo, "/contato/", [(None, "Contato")])


def pg_sobre(B: Base) -> str:
    corpo = card("<h1>Como funciona o Economia em Números</h1>"
                 '<p class="lede">Um portal independente que reúne dados abertos da economia brasileira e os organiza para consulta. Não tem ligação com o governo nem com instituições financeiras.</p>'
                 "<h2>De onde vêm os números</h2>"
                 '<ul class="plain"><li><strong>PIB:</strong> IBGE, Contas Nacionais Trimestrais (SIDRA, tabela 5932).</li>'
                 '<li><strong>IBC-Br:</strong> Banco Central (séries 24363 e 24364 do SGS).</li>'
                 '<li><strong>Produção industrial:</strong> IBGE, Pesquisa Industrial Mensal - Produção Física (SIDRA, tabela 8888).</li>'
                 '<li><strong>Vendas no varejo:</strong> IBGE, Pesquisa Mensal de Comércio (SIDRA, tabelas 8880 e 8881, esta para o varejo ampliado).</li>'
                 '<li><strong>Taxa de desocupação:</strong> IBGE, PNAD Contínua (SIDRA, tabelas 4099 e 6381).</li>'
                 '<li><strong>Vagas formais:</strong> Novo Caged, do Ministério do Trabalho e Emprego; o saldo do mês é a variação do estoque de empregos formais (série 28763 do SGS, Banco Central).</li>'
                 '<li><strong>Bolsa Família por município:</strong> Ministério do Desenvolvimento e Assistência Social (MDS), Matriz de Informação Social (MI Social); quando o MI Social está fora do ar, a lista mensal de pagamentos do Novo Bolsa Família do Portal da Transparência da Controladoria-Geral da União (CGU), que traz famílias e valor, mas não o número de pessoas; população estimada pelo IBGE (SIDRA, tabela 6579).</li>'
                 '<li><strong>Municípios:</strong> IBGE, PIB dos Municípios (SIDRA, tabela 5938) e população estimada (tabela 6579); contas das prefeituras do Tesouro Nacional, Declaração de Contas Anuais (Siconfi); dívida das prefeituras do Relatório de Gestão Fiscal, Anexo 2 (Siconfi).</li>'
                 '<li><strong>IPCA do Brasil:</strong> IBGE, pelas séries 433 e 13522 do Banco Central.</li>'
                 '<li><strong>IPCA por região:</strong> IBGE, Sistema IBGE de Recuperação Automática (SIDRA), tabela 7060.</li>'
                 '<li><strong>Composição do IPCA:</strong> IBGE, SIDRA, tabela 7060 (variação e peso mensal de cada grupo e item); a contribuição de cada um é o peso vezes a variação.</li>'
                 '<li><strong>Meta da Selic, decisões e calendário do Copom:</strong> Banco Central do Brasil (série 432 do SGS e calendário oficial).</li>'
                 '<li><strong>Atas do Copom:</strong> documentos oficiais do Banco Central; os resumos são nossos.</li>'
                 '<li><strong>Expectativas de mercado:</strong> Boletim Focus, do Banco Central.</li>'
                 '<li><strong>Crédito e inadimplência das famílias:</strong> Banco Central, estatísticas de crédito e endividamento das famílias (séries 20716, 20740, 21084, 21112, 29034 e 29037 do SGS).</li>'
                 '<li><strong>Dólar:</strong> cotação de venda do Banco Central, série 1 do SGS (Sistema PTAX).</li>'
                 '<li><strong>Contas externas:</strong> Banco Central, balanço de pagamentos (séries 22701, 24419, 23079 e 22885 do SGS) e reservas internacionais (série 13621); balança comercial da Secex/MDIC, pelo Comex em Números.</li>'
                 '<li><strong>Contas públicas:</strong> Banco Central, estatísticas fiscais em % do PIB (séries 13762, 4513, 5793 e 5727 do SGS).</li></ul>'
                 "<h2>Dados em CSV</h2>"
                 '<p>Cada gráfico tem fonte, data da última atualização e um botão para baixar os números em CSV. A lista completa está em <a href="/dados/">Dados em CSV</a>.</p>'
                 "<h2>Atualização</h2>"
                 "<p>Um robô confere as fontes todos os dias e republica o site quando há dado novo. A data da última atualização aparece no alto de cada página.</p>"
                 "<h2>Sugestões e críticas</h2>"
                 '<p>Viu um erro ou tem uma ideia? <a href="/sugestoes/">Escreva para nós</a>: a mensagem chega por e-mail.</p>'
                 "<h2>Citado por</h2>"
                 '<p class="small">Sites que já usaram os números do Economia em Números:</p><ul>'
                 '<li><a href="https://www.meucrc.com/post/quanto-ganha-um-contador-no-brasil-confira-os-sal%C3%A1rios-e-as-possibilidades-de-carreira" rel="noopener">Meu CRC</a>, quanto ganha um contador no Brasil</li>'
                 '<li><a href="https://brasildotrecho.com.br/2026/12/menor-salario-motorista-de-onibus-brasil/" rel="noopener">Brasil do Trecho</a>, salário de contratação de motorista de ônibus por estado</li>'
                 '<li><a href="https://eletropelautomacao.com.br/eletricista-industrial-marilena/" rel="noopener">Eletropel</a> (Paraná), composição do PIB dos municípios atendidos</li>'
                 '</ul><p class="small">Para citar, cada página traz a fonte pronta para copiar, com o link.</p>'
                 "<h2>Importante</h2>"
                 '<div class="aviso">Este site mostra dados públicos e não é recomendação de investimento, de crédito ou aconselhamento financeiro. '
                 "Antes de decidir, confira sempre a fonte original.</div>"
                 '<p class="small">Também na Família em Números: <a href="https://oleoemnumeros.com.br/">Óleo em Números</a>, '
                 '<a href="https://comexemnumeros.com.br/">Comex em Números</a>, <a href="https://vooemnumeros.com.br/">Voo em Números</a>, '
                 '<a href="https://imoveisemnumeros.com.br/">Imóveis em Números</a> e <a href="https://investimentoemnumeros.com.br/">Investimento em Números</a>.</p>')
    return pagina(B, "/sobre/", "Como funciona o Economia em Números: fontes e atualização",
                  f"De onde vêm os dados do Economia em Números ({B.fontes_txt}), como são atualizados e o que o site não é.", corpo, "/sobre/", [(None, "Como funciona")])


LINKS_URL = "/links/"


def pg_links(B: Base) -> str:
    """Página de links da bio do Instagram: os portais da família e o apoio. Fora do Google: só repete endereços."""
    chave = {url.rstrip("/"): k for k, (_, url, _) in PORTAIS.items()}
    itens = "".join(f'<li><a href="{url}" data-goatcounter-click="links/{chave[url.rstrip("/")]}"><span class="ponto" style="background:{cor}"></span>'
                    f'<span><b>{esc(nome)}</b> {esc(tema)}</span></a></li>' for nome, tema, url, cor in FAMILIA)
    itens += ('<li><a class="apoio" href="https://apoia.se/familiaemnumeros" rel="noopener" data-goatcounter-click="links/apoio">'
              '<span><b>Apoie a Família em Números</b> no Apoia.se</span></a></li>')
    corpo = card('<h1>Família em Números</h1><p class="lede">Dados públicos do Brasil, organizados e fáceis de consultar. Escolha um portal:</p>'
                 f'<ul class="links-bio">{itens}</ul>')
    return pagina(B, LINKS_URL, "Links da Família em Números", "Os seis portais da Família em Números e a página de apoio ao projeto.",
                  corpo, LINKS_URL, noindex=True)


def pg_404(B: Base) -> str:
    return pagina(B, "/404.html", "Página não encontrada · Economia em Números", "Esta página não existe.",
                  card('<h1>Página não encontrada</h1><p>Este endereço não existe ou mudou. <a href="/">Voltar ao início</a>, ver <a href="/juros/">Juros e Copom</a> ou a <a href="/inflacao/">inflação</a>.</p>'),
                  noindex=True)


# ------------------------------------------------------------------ saída
def escrever(saida: Path, caminho: str, conteudo: str):
    destino = saida / caminho.lstrip("/")
    if caminho.endswith("/"):
        destino = destino / "index.html"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(conteudo, encoding="utf-8")


# ------------------------------------------------------------------ Municípios: PIB, população e contas da prefeitura
F_MUN = "IBGE (PIB dos Municípios, SIDRA 5938; população, SIDRA 6579) e Tesouro Nacional (Siconfi, DCA)"
SETORES_MUN = (("serv", "Serviços (menos administração pública)"), ("adm", "Administração pública, saúde e educação públicas"),
               ("ind", "Indústria"), ("agro", "Agropecuária"), ("imp", "Impostos sobre produtos"))
RECEITA_ROTULOS = {"1.1": "Impostos, taxas e contribuições de melhoria", "1.2": "Contribuições (inclui iluminação pública)", "1.3": "Receita patrimonial",
                   "1.4": "Receita agropecuária", "1.5": "Receita industrial", "1.6": "Receita de serviços", "1.7": "Transferências correntes (FPM, ICMS, SUS, Fundeb...)",
                   "1.9": "Outras receitas correntes", "2.1": "Operações de crédito", "2.2": "Venda de bens", "2.3": "Amortização de empréstimos",
                   "2.4": "Transferências de capital", "2.5": "Outras receitas de capital"}
RECEITA_TRANSF = ("1.7", "2.4")
RECEITA_CREDITO = ("2.1", "2.2", "2.3", "2.5")
DESTAQUES_MUN = (("iptu", "IPTU (imposto sobre imóveis urbanos)"), ("iss", "ISS (imposto sobre serviços)"), ("itbi", "ITBI (imposto sobre compra de imóveis)"),
                 ("fpm", "Fundo de Participação dos Municípios (FPM)"), ("icms", "Cota-parte do ICMS"))
MUN_TEXTO = ("<h2>Como ler a ficha do município</h2>"
             "<p>O <strong>PIB</strong> é o valor de tudo o que se produziu no município no ano, a preços correntes. O IBGE divulga o PIB dos municípios com cerca de dois anos de atraso, "
             "por isso o ano do PIB é anterior ao da população mais recente. O <strong>PIB per capita</strong> divide o PIB pela população do IBGE{PP}. Em cidades com uma grande indústria, "
             "um porto ou um campo de petróleo, ele pode ficar alto sem que a renda média da população seja alta.</p>"
             "<p>As <strong>contas da prefeitura</strong> vêm da Declaração de Contas Anuais enviada ao Tesouro Nacional (Siconfi). A <strong>receita</strong> é o que a prefeitura arrecadou no ano. "
             "As <strong>transferências</strong> são repasses de outros governos, como o Fundo de Participação dos Municípios e a cota do ICMS. A <strong>despesa por área</strong> é o gasto liquidado em cada função "
             "de governo. Nem toda prefeitura entrega as contas no prazo, e algumas entregam fora do padrão; nesses casos a ficha mostra só o PIB e a população.</p>"
             "<p>O portal mostra números e não avalia a gestão de nenhuma prefeitura.</p>")


def _setores_mil(p: dict):
    """Setores do PIB (mil reais no arquivo) em reais; None se faltar algum."""
    return {k: p[k] * 1000.0 for k, _ in SETORES_MUN} if all(k in p for k, _ in SETORES_MUN) else None


def _contas_em_ordem(c: dict) -> dict:
    """O arquivo é gravado com as chaves em ordem alfabética: aqui as áreas de despesa voltam à ordem do maior gasto para o menor."""
    des = c["des"]
    return {**c, "des": {**des, "funcoes": dict(sorted(des["funcoes"].items(), key=lambda kv: -kv[1]))}}


def mun_prepara(d: dict | None):
    """Organiza data/municipios.json em municípios, estados e Brasil, com posições no estado e no país. None se faltar dado."""
    if not d or not d.get("pib") or not d.get("nomes"):
        return None
    nomes, pop, pop_pib, pib = d["nomes"], d.get("pop") or {}, d.get("pop_pib") or {}, d["pib"]
    setores = d.get("setores") or {}
    sel, contas, links = set(d.get("sel") or []), d.get("contas") or {}, d.get("links") or {}
    mun, usados = {}, {}
    for cod in sorted(nomes):
        if cod[:2] not in UFS or cod not in pib or not pop.get(cod):
            continue
        nome, sigla = nomes[cod]
        s = slugify(nome) or cod
        if (cod[:2], s) in usados:      # nomes repetidos no mesmo estado ganham o código no endereço
            s = f"{s}-{cod}"
        usados[(cod[:2], s)] = cod
        p = pib[cod]
        pp = pop_pib.get(cod) or pop[cod]
        c = contas.get(cod) or {}
        mun[cod] = {"cod": cod, "nome": nome, "sigla": sigla, "uf2": cod[:2], "uf_slug": UFS[cod[:2]][0], "slug": s, "pop": pop[cod], "pop_pib": pp,
                    "pib": p["pib"] * 1000.0, "set": _setores_mil(setores.get(cod) or p), "set_tot": 0.0,
                    "pc": p["pib"] * 1000.0 / pp, "ficha": cod in sel, "links": links.get(cod) or {}, "contas": _contas_em_ordem(c) if c.get("rec") and c.get("des") else None}
    if len(mun) < 10:
        return None
    for m in mun.values():
        if m["set"]:
            m["set_tot"] = sum(m["set"].values())     # impostos + valor adicionado dos quatro setores = PIB do ano dos setores

    def agrega(codigos):
        pibs = sum(mun[c]["pib"] for c in codigos)
        pops = sum(mun[c]["pop_pib"] for c in codigos)
        com_set = [c for c in codigos if mun[c]["set"]]
        s = None
        if len(com_set) == len(codigos):
            tot = sum(mun[c]["set_tot"] for c in com_set)
            s = {k: sum(mun[c]["set"][k] for c in com_set) / tot * 100 for k, _ in SETORES_MUN} if tot else None
        return {"pop": sum(mun[c]["pop"] for c in codigos), "pib": pibs, "pc": pibs / pops if pops else 0.0, "n": len(codigos), "pct": s}
    ufs = {}
    for cod, m in mun.items():
        ufs.setdefault(m["uf2"], []).append(cod)
    uf = {}
    for u2, cods in ufs.items():
        slug, nome, sigla = UFS[u2]
        uf[u2] = {"cod": u2, "slug": slug, "nome": nome, "sigla": sigla, "mun": cods, **agrega(cods)}
        for chave, rev in (("pib", True), ("pc", True), ("pop", True)):
            for pos, c in enumerate(sorted(cods, key=lambda c: -mun[c][chave]), 1):
                mun[c][f"pos_{chave}"] = pos
        uf[u2]["fichas"] = sorted((c for c in cods if mun[c]["ficha"]), key=lambda c: -mun[c]["pib"])
    for pos, c in enumerate(sorted(mun, key=lambda c: -mun[c]["pib"]), 1):
        mun[c]["pos_pib_br"] = pos
    br = {**agrega(list(mun)), "mun": list(mun)}
    return {"mun": mun, "uf": uf, "br": br, "pib_ano": d.get("pib_ano") or "", "pop_ano": d.get("pop_ano") or "", "pop_pib_ano": d.get("pop_pib_ano") or "", "set_ano": d.get("setores_ano") or d.get("pib_ano") or "", "contas_ano": d.get("contas_ano") or "",
            "fonte": d.get("fonte") or F_MUN, "fichas": sorted((c for c in mun if mun[c]["ficha"]), key=lambda c: -mun[c]["pib"])}


def mun_texto(B: Base) -> str:
    """Texto explicativo da ficha; informa de que ano é a população usada no PIB per capita."""
    a = B.mun["pop_pib_ano"]
    return MUN_TEXTO.replace("{PP}", f" de {esc(a)}" if a else "")


def mun_url(m: dict) -> str:
    return f"/municipios/{m['uf_slug']}/{m['slug']}/"


def mun_busca_html(B: Base, rotulo="Busque uma cidade") -> str:
    return card(f'<span class="eyebrow">Busca</span><h2>{rotulo}</h2>'
                '<label class="small" for="bf-busca">Digite o nome da cidade (sem precisar de acento)</label>'
                '<div class="search"><input id="bf-busca" type="search" autocomplete="off" placeholder="Ex.: Salvador, Campinas, Uberlândia" data-indice="/municipios/busca.json" aria-controls="bf-res"></div>'
                '<ul id="bf-res" class="busca-res" aria-live="polite"></ul>'
                f'<script src="/assets/busca.js?v={B.d["gerado_em"][:10]}" defer></script>')


def mun_indice(B: Base) -> str:
    itens = [[m["nome"], m["sigla"], mun_url(m), f'{nf(m["pop"], 0)} habitantes · PIB de {brl_abrev(m["pib"])}']
             for m in (B.mun["mun"][c] for c in B.mun["fichas"])]
    return json.dumps(itens, ensure_ascii=False, separators=(",", ":"))


def _link_mun(m: dict) -> str:
    return f'<a href="{mun_url(m)}">{esc(m["nome"])}</a>' if m["ficha"] else esc(m["nome"])


def card_mun_inicio(B: Base) -> str:
    if not B.tem_mun:
        return ""
    x = B.mun
    return card('<span class="eyebrow">Municípios</span><h2>PIB, população e contas da prefeitura da sua cidade</h2>'
                f'<p>Fichas de <strong>{nf(len(x["fichas"]), 0)} cidades</strong>: quanto produzem, quantos habitantes têm, de onde vem o dinheiro da prefeitura e para onde ele vai. '
                f'Os dados são oficiais, do IBGE e do Tesouro Nacional.</p>'
                '<p><a href="/municipios/">Buscar uma cidade →</a></p>')


def _bloco_receita(grupos: dict) -> dict:
    t = sum(grupos.values())
    transf = sum(v for k, v in grupos.items() if k in RECEITA_TRANSF)
    cred = sum(v for k, v in grupos.items() if k in RECEITA_CREDITO)
    return {"total": t, "transf": transf, "cred": cred, "propria": t - transf - cred}


def mun_receita_card(B: Base, m: dict) -> str:
    c = m["contas"]
    rec = c["rec"]
    gr = rec["grupos"]
    blocos = _bloco_receita(gr)
    t = blocos["total"]
    linhas = [(RECEITA_ROTULOS.get(k, k), v) for k, v in sorted(gr.items(), key=lambda kv: -kv[1])]
    barras = hbarras([(esc(r), v, f"{nf(v / t * 100, 1)}%", f"{brl_abrev(v)} · R$ {nf(v / m['pop'], 0)} por habitante") for r, v in linhas], f"% da receita de {c['ano']}")
    nota = (f'<p class="small">Em {c["ano"]}, a prefeitura arrecadou <strong>{brl_abrev(t)}</strong> (R$ {nf(t / m["pop"], 0)} por habitante). '
            f'Arrecadação própria: {nf(blocos["propria"] / t * 100, 0)}%. Transferências de outros governos: {nf(blocos["transf"] / t * 100, 0)}%'
            + (f'. Crédito e venda de bens: {nf(blocos["cred"] / t * 100, 0)}%' if blocos["cred"] / t >= 0.005 else "") + ".</p>")
    return grafico(B, f"mun-receita-{m['cod']}", f"De onde vem o dinheiro da prefeitura de {m['nome']}", "Tesouro Nacional, Siconfi (DCA, anexo I-C)", barras,
                   ["Origem", "Receita (R$)", "Parte (%)"], [(r, v, v / t * 100) for r, v in linhas], "Municípios", casas=1, nota=nota,
                   ultimo=f"exercício de {c['ano']}", csv_href="/dados/municipios-contas.csv", csv_rotulo="Baixar CSV das contas de todas as cidades")


def mun_despesa_card(B: Base, m: dict) -> str:
    c = m["contas"]
    fun = list(c["des"]["funcoes"].items())
    t = c["des"]["total"]
    topo, resto = fun[:8], sum(v for _, v in fun[8:])
    linhas = topo + ([("Demais áreas", resto)] if resto > 0 else [])
    barras = hbarras([(esc(n), v, f"{nf(v / t * 100, 1)}%", f"{brl_abrev(v)} · R$ {nf(v / m['pop'], 0)} por habitante") for n, v in linhas], f"% da despesa de {c['ano']}")
    nota = (f'<p class="small">Despesa liquidada em {c["ano"]}: <strong>{brl_abrev(t)}</strong> (R$ {nf(t / m["pop"], 0)} por habitante), '
            f'por área de governo (função). Quem mais recebeu: {esc(fun[0][0])} ({nf(fun[0][1] / t * 100, 0)}%).</p>')
    return grafico(B, f"mun-despesa-{m['cod']}", f"Para onde vai o dinheiro da prefeitura de {m['nome']}", "Tesouro Nacional, Siconfi (DCA, anexo I-E)", barras,
                   ["Área", "Despesa liquidada (R$)", "Parte (%)"], [(n, v, v / t * 100) for n, v in linhas], "Municípios", casas=1, nota=nota,
                   ultimo=f"exercício de {c['ano']}", csv_href="/dados/municipios-contas.csv", csv_rotulo="Baixar CSV das contas de todas as cidades")


def mun_setores_card(B: Base, m: dict) -> str:
    x = B.mun
    s = m["set"]
    linhas = [(rot, s[k], s[k] / m["set_tot"] * 100) for k, rot in SETORES_MUN]
    linhas.sort(key=lambda r: -r[1])
    barras = hbarras([(esc(r), v, f"{nf(p, 1)}%", brl_abrev(v)) for r, v, p in linhas], f"% do PIB de {x['set_ano']}")
    maior = linhas[0]
    aviso = (f' A divisão por setor mais recente nos dados abertos do IBGE é a de {esc(x["set_ano"])}, e não a de {esc(x["pib_ano"])}.' if x["set_ano"] != x["pib_ano"] else "")
    nota = (f'<p class="small">A maior fatia do PIB de {esc(m["nome"])} vem de <strong>{esc(maior[0].lower())}</strong> ({nf(maior[2], 0)}%). '
            f'Administração pública inclui o funcionalismo, a saúde e a educação públicas.{aviso}</p>')
    return grafico(B, f"mun-setores-{m['cod']}", f"De onde vem o PIB de {m['nome']}", "IBGE, PIB dos Municípios (SIDRA 5938)", barras,
                   ["Setor", "Valor (R$)", "Parte do PIB (%)"], linhas, "Municípios", casas=1, nota=nota, ultimo=f"PIB de {x['set_ano']}",
                   csv_href="/dados/municipios-pib.csv", csv_rotulo="Baixar CSV do PIB de todos os municípios")


def mun_comparacao(B: Base, m: dict) -> str:
    x = B.mun
    uf, br = x["uf"][m["uf2"]], x["br"]
    nome_uf = uf["nome"]
    linhas = [["PIB per capita (R$)", nf(m["pc"], 0), nf(uf["pc"], 0), nf(br["pc"], 0)]]
    if m["set"] and uf["pct"] and br["pct"]:
        for k, rot in SETORES_MUN:
            linhas.append([f"{esc(rot)} (% do PIB)", nf(m["set"][k] / m["set_tot"] * 100, 1), nf(uf["pct"][k], 1), nf(br["pct"][k], 1)])
    return tabela(["", esc(m["nome"]), esc(nome_uf), "Brasil"], linhas, ["l", "r", "r", "r"])


def mun_mesmo_porte(B: Base, m: dict, n: int = 8) -> str:
    """Cidades do mesmo estado com população mais próxima: liga as fichas entre si (o Google acha e valoriza as páginas)."""
    idx = getattr(B, "_porte_uf", None)
    if idx is None:
        idx = {}
        for cod in B.mun["fichas"]:
            mm = B.mun["mun"][cod]
            idx.setdefault(mm["uf2"], []).append(mm)
        for lst in idx.values():
            lst.sort(key=lambda mm: -mm["pop"])
        B._porte_uf = idx
    lst = idx.get(m["uf2"], [])
    i = next((k for k, mm in enumerate(lst) if mm["cod"] == m["cod"]), None)
    if i is None or len(lst) < 2:
        return ""
    ini = max(0, min(i - n // 2, len(lst) - n - 1))
    viz = [mm for mm in lst[ini:ini + n + 1] if mm["cod"] != m["cod"]][:n]
    linhas = [[f'<a href="{mun_url(mm)}">{esc(mm["nome"])}</a>', nf(mm["pop"], 0), brl_abrev(mm["pib"]), nf(mm["pc"], 0)] for mm in viz]
    uf = B.mun["uf"][m["uf2"]]
    return card(cab(f'Cidades {uf_de(m["uf2"], esc(uf["nome"]))} do mesmo porte', f'<span class="src">PIB de {esc(B.mun["pib_ano"])}</span>')
                + tabela(["Cidade", "Habitantes", "PIB", "PIB per capita (R$)"], linhas, ["l", "r", "r", "r"]))


def mun_links_irmaos(B: Base, m: dict) -> str:
    itens = []
    if m["links"].get("comex"):
        itens.append(f'<li><a href="https://comexemnumeros.com.br{m["links"]["comex"]}">O que {esc(m["nome"])} exporta e importa</a> <span class="small">· Comex em Números</span></li>')
    if m["links"].get("voo"):
        itens.append(f'<li><a href="https://vooemnumeros.com.br{m["links"]["voo"]}">Voos de {esc(m["nome"])}: atrasos e cancelamentos</a> <span class="small">· Voo em Números</span></li>')
    if m["links"].get("oleo"):
        itens.append(f'<li><a href="https://oleoemnumeros.com.br{m["links"]["oleo"]}">Royalties de petróleo e gás que {esc(m["nome"])} recebe</a> <span class="small">· Óleo em Números</span></li>')
    if B.tem_bf:
        bfm = B.bf["mun"].get(m["cod"][:6])
        if bfm:
            itens.append(f'<li><a href="/bolsa-familia/{bfm["uf_slug"]}/{bfm["slug"]}/">Bolsa Família em {esc(m["nome"])}</a> <span class="small">· neste portal</span></li>')
    if not itens:
        return ""
    return card('<h2>Mais sobre ' + esc(m["nome"]) + '</h2><ul class="plain">' + "".join(itens) + "</ul>"
                '<p class="small">Os outros portais da Família em Números têm páginas por cidade quando há dado: comércio exterior, royalties e outros.</p>')


# ------------------------------------------------------------------ salário por profissão (Novo Caged)
SAL_URL = "/salarios/"


def _sal_indexar() -> set:
    """Profissões de /salarios/ que ficam no índice do Google (data/indexar_salarios.json). Sem o arquivo, todas ficam."""
    try:
        return set(json.loads((RAIZ / "data" / "indexar_salarios.json").read_text(encoding="utf-8"))["slugs"])
    except (OSError, ValueError, KeyError):
        return set()


SAL_INDEXAR = _sal_indexar()
F_SAL = "Ministério do Trabalho e Emprego, Novo Caged"


def sal_prepara(S: dict, mun: dict | None) -> dict:
    """Endereços das profissões e ligação dos municípios (código de 6 dígitos do Caged -> ficha do IBGE)."""
    nomes = S.get("cbo", {})
    slugs, usados = {}, set()
    for c in sorted(S.get("br", {}), key=lambda c: -S["br"][c][0]):
        base = slugify(sal_ajusta(nomes.get(c, c))) or c
        sl = base if base not in usados else f"{base}-{c}"
        usados.add(sl)
        slugs[c] = sl
    m6 = {}
    if mun:
        for cod, m in mun["mun"].items():
            m6[cod[:6]] = m
    return {**S, "slug": slugs, "m6": m6}


def sal_ajusta(n: str) -> str:
    """Retoques nos nomes da CBO: acento de Portugal para o do Brasil (eletrónica -> eletrônica), siglas e espaços."""
    n = re.sub(r"\s+", " ", n).strip()
    n = re.sub(r"\s*\((a|o|as|os)\)$", "", n)
    n = re.sub(r"([éó])(?=[mn][aeiou])", lambda m: {"é": "ê", "ó": "ô"}[m.group(1)], n)
    n = re.sub(r"\b([a-z]{1,3}&[a-z]{1,3})\b", lambda m: m.group(1).upper(), n)
    for a, b in (("obras publica", "obras pública"), ("pratica de ensino", "prática de ensino")):
        n = n.replace(a, b)
    return n


def sal_nome(S, c) -> str:
    n = sal_ajusta(S["cbo"].get(c, c))
    return n[:1].upper() + n[1:]


def sal_min(nome: str) -> str:
    """Nome no meio da frase: 'Enfermeiro' -> 'enfermeiro' (siglas ficam como estão)."""
    return nome[:1].lower() + nome[1:] if len(nome) > 1 and nome[1:2].islower() else nome


def sal_url(S, c) -> str:
    return f"{SAL_URL}{S['slug'][c]}/"


def sal_meses_txt(S) -> str:
    return f"{mes_nome(S['meses'][0][:4] + '-' + S['meses'][0][4:])} a {mes_nome(S['meses'][-1][:4] + '-' + S['meses'][-1][4:])}"


def sal_link(S, c) -> str:
    return f'<a href="{sal_url(S, c)}">{esc(sal_nome(S, c))}</a>' if c in S["slug"] else esc(sal_nome(S, c))


def pg_sal_hub(B: Base) -> str:
    S = B.sal
    br = S["br"]
    periodo = sal_meses_txt(S)
    mais = sorted(br, key=lambda c: -br[c][0])[:40]
    altos = sorted((c for c in br if br[c][0] >= 200), key=lambda c: -br[c][2])[:25]
    lista = json.dumps([[sal_nome(S, c), sal_url(S, c), br[c][2]] for c in sorted(br, key=lambda c: -br[c][0])], ensure_ascii=False, separators=(",", ":"))
    hero = card(f'<span class="eyebrow">Salários · Novo Caged</span><h1>Salário por profissão: quanto paga cada emprego no Brasil</h1>'
                f'<p class="lede">Salário de contratação de {nf(len(br), 0)} profissões, de {periodo}, a partir de {nf(S["total"] / 1e6, 1)} milhões de admissões com carteira assinada. '
                'Veja quanto se paga em cada estado e nas cidades que mais contratam.</p>')
    busca = card('<h2>Busque uma profissão</h2>'
                 '<div class="search"><input id="sal-busca" type="search" autocomplete="off" placeholder="Ex.: enfermeiro, motorista, eletricista" aria-controls="sal-res"></div>'
                 '<ul id="sal-res" class="busca-res" aria-live="polite"></ul>'
                 f'<script>(function(){{var L={lista},i=document.getElementById("sal-busca"),r=document.getElementById("sal-res");'
                 'function n(s){return s.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase();}'
                 'i.addEventListener("input",function(){var q=n(i.value.trim());if(q.length<2){r.innerHTML="";return;}'
                 'var h="";L.filter(function(x){return n(x[0]).indexOf(q)>=0;}).slice(0,15).forEach(function(x){'
                 'h+=\'<li><a href="\'+x[1]+\'">\'+x[0].replace(/</g,"&lt;")+"</a> · R$ "+x[2].toLocaleString("pt-BR")+"</li>";});'
                 'r.innerHTML=h||"<li>Nenhuma profissão encontrada.</li>";});})();</script>')
    t1 = card(cab("Profissões que mais contratam", f'<span class="src">{periodo}</span>') +
              tabela(["Profissão", "Salário mediano", "Contratados"], [[sal_link(S, c), f"R$ {nf(br[c][2], 0)}", nf(br[c][0], 0)] for c in mais], ["l", "r", "r"]))
    t2 = card(cab("Maiores salários de contratação", '<span class="src">profissões com pelo menos 200 contratações</span>') +
              tabela(["Profissão", "Salário mediano", "Contratados"], [[sal_link(S, c), f"R$ {nf(br[c][2], 0)}", nf(br[c][0], 0)] for c in altos], ["l", "r", "r"]))
    como = card("<h2>Como ler</h2>"
                "<p>Os números são do <strong>salário de contratação</strong>: o valor registrado quando a pessoa foi admitida com carteira assinada. "
                "Não é a média de quem já trabalha na profissão, que costuma ser maior por causa do tempo de casa. Entram só contratos com salário mensal "
                "e jornada de 30 horas ou mais; ficam de fora trabalho intermitente, parcial e aprendiz.</p>"
                "<p><strong>Mediana</strong> é o valor do meio: metade das contratações pagou menos e metade pagou mais. Ela engana menos que a média, "
                f"que sobe com poucos salários muito altos. Fonte: {F_SAL} (microdados).</p>")
    corpo = hero + busca + f'<div class="cols">{t1}{t2}</div>' + como
    return pagina(B, SAL_URL, "Salário por profissão no Brasil: quanto paga cada emprego (Novo Caged)",
                  f"Salário de contratação de {nf(len(br), 0)} profissões, por estado e cidade, com dados oficiais do Novo Caged ({periodo}).",
                  corpo, "/emprego/", [("/emprego/", "Emprego"), (None, "Salários")])


# Profissões em que a maioria trabalha fora da CLT: o Caged só vê as poucas contratações com carteira, e o valor
# engana quem procura o salário típico (oficial de justiça com "R$ 1.848"). Título e texto avisam isso.
_FORA_SERV = ("A maior parte de quem exerce esta função é servidor público concursado ou eleito, fora da CLT, "
              "com salário definido em lei ou no edital do concurso.")
SAL_FORA_CLT = {
    **{c: "Militares das Forças Armadas não são contratados pela CLT; o soldo é definido em lei." for c in ("010105", "010210", "010215", "010310")},
    **{c: _FORA_SERV for c in ("111120", "111405", "111410", "111415", "111505", "254405", "254410", "351410", "351425", "517215", "517220")},
    **{c: "O titular do cartório recebe a delegação por concurso público e não é contratado pela CLT; a renda dele vem dos emolumentos."
       for c in ("241315", "241325", "241330", "241335")},
}


# Carreiras públicas em que a busca quer o salário do cargo, não a mediana do Caged (Search Console, dez/2026):
# a página abre com o valor oficial, com fonte e data, e a mediana CLT vira dado secundário. Revisar quando houver reajuste.
_L15167 = "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2025/lei/L15167.htm"
_JF_2026_07 = ("https://static.trf2.jus.br/nas-internet/documento/transparencia/gestao-de-pessoas/estrutura-remuneratoria/"
               "sjrj/2026/estrutura-remuneratoria-sjrj-2026-07.pdf")
SAL_OFICIAL = {
    "010215": {
        "titulo": "Soldo de oficial da Marinha em 2026",
        "lede": ("Na Marinha, o <strong>soldo de oficial vai de R$ 8.179 (segundo-tenente) a R$ 12.505 (capitão de mar e guerra)</strong> desde janeiro de 2026; "
                 "almirantes chegam a R$ 14.711. O soldo é a base: com os adicionais, a remuneração bruta fica acima dele. "
                 "Nos concursos de 2026 para oficial, a Marinha informou remuneração de R$ 9.663,60 já durante o curso de formação."),
        "cabs": ["Posto", "Soldo"],
        "linhas": [["Guarda-marinha (em formação)", "R$ 7.988"], ["Segundo-tenente", "R$ 8.179"], ["Primeiro-tenente", "R$ 9.004"],
                   ["Capitão-tenente", "R$ 9.976"], ["Capitão de corveta", "R$ 12.108"], ["Capitão de fragata", "R$ 12.285"],
                   ["Capitão de mar e guerra", "R$ 12.505"], ["Contra-almirante", "R$ 13.639"], ["Vice-almirante", "R$ 14.100"],
                   ["Almirante de esquadra", "R$ 14.711"]],
        "texto": ("<p>Soldo mensal bruto, igual nas três Forças (o primeiro-tenente da Marinha recebe o mesmo soldo do primeiro-tenente do Exército e da Aeronáutica). "
                  "Sobre ele incidem adicionais previstos em lei: o adicional militar, que varia com o círculo hierárquico, o de habilitação, que sobe com os cursos feitos na carreira, "
                  "e o de disponibilidade militar, que cresce com o posto. Por isso a remuneração de quem já está no posto é maior que o soldo da tabela.</p>"),
        "fonte": (f'Fonte: <a href="{_L15167}" rel="noopener">Lei nº 15.167, de 17 de julho de 2025</a> (Anexo VI da Lei nº 13.954/2019), valores a partir de 1º de janeiro de 2026; '
                  "remuneração do curso de formação: editais dos concursos de 2026 da Marinha para o Quadro Técnico e o Corpo de Saúde. Conferido em dezembro de 2026."),
    },
    "351425": {
        "titulo": "Salário de oficial de justiça concursado em 2026",
        "lede": ("O oficial de justiça é servidor concursado e o salário depende do tribunal. Na Justiça Federal, o <strong>Oficial de Justiça Avaliador Federal começa com "
                 "R$ 18.380 brutos por mês e chega a R$ 27.598 no fim da carreira</strong> (tabela de julho de 2026). No Tribunal de Justiça de São Paulo, o maior do país, "
                 "o salário inicial é de R$ 10.276."),
        "cabs": ["Tribunal e momento da carreira", "Salário bruto"],
        "linhas": [["Justiça Federal, início (classe A, padrão 1)", "R$ 18.380"], ["Justiça Federal, fim (classe C, padrão 13)", "R$ 27.598"],
                   ["Tribunal de Justiça de São Paulo, início", "R$ 10.276"]],
        "texto": ("<p>Na Justiça Federal (e nos demais tribunais da União, como os do Trabalho), o oficial de justiça é Analista Judiciário com a especialidade de Oficial de Justiça Avaliador Federal. "
                  "O salário soma o vencimento básico (R$ 6.683,70 no início), a Gratificação Judiciária (140% do vencimento) e a Gratificação de Atividade Externa (35% do vencimento), "
                  "paga só a quem cumpre mandados. Nos tribunais estaduais cada estado tem a sua lei, e o valor muda bastante de um para outro. "
                  "Benefícios como auxílio-alimentação e auxílio-saúde ficam fora dos valores da tabela.</p>"),
        "fonte": (f'Fontes: <a href="{_JF_2026_07}" rel="noopener">tabela de remuneração do Conselho e da Justiça Federal, julho de 2026</a> '
                  "(Lei nº 15.293/2025; Gratificação de Atividade Externa: Lei nº 11.416/2006, art. 16); "
                  "Tribunal de Justiça de São Paulo: Edital nº 01/2026 do concurso de Oficial de Justiça, retificado em 4 de novembro de 2026 (valor de março de 2026). Conferido em dezembro de 2026."),
    },
}


def sal_oficial(c: str) -> str:
    o = SAL_OFICIAL.get(c)
    if not o:
        return ""
    return card(f'<h2>{o["titulo"]}</h2>' + tabela(o["cabs"], o["linhas"], ["l", "r"]) + o["texto"] + f'<p class="small">{o["fonte"]}</p>')


def sal_variante(slug: str) -> str:
    """Variante do teste A/B de título das páginas de salário: fixa por página (mesmo endereço, mesma variante)."""
    import zlib
    return "B" if zlib.crc32(slug.encode()) % 2 else "A"


def sal_fontes_publicas(c: str) -> str:
    """Para carreiras fora da CLT: onde ver o salário de quem já está no cargo (o Caged não vê)."""
    militar = c.startswith("010")
    txt = ("O soldo e os adicionais dos militares são definidos em lei e saem nas tabelas das Forças Armadas. "
           if militar else "O salário de quem passou no concurso está no edital e na lei da carreira de cada órgão. ")
    return card("<h2>Onde ver o salário de quem já está no cargo</h2>"
                f"<p>{txt}A remuneração de cada servidor federal, civil ou militar, é pública no "
                '<a href="https://portaldatransparencia.gov.br/servidores" rel="noopener">Portal da Transparência do governo federal</a>. '
                "Estados e prefeituras têm portais próprios com a folha de pagamento dos seus servidores.</p>"
                '<p class="small">Os números desta página são só das poucas contratações com carteira assinada registradas no Novo Caged.</p>')


def pg_sal(B: Base, c: str) -> str:
    S = B.sal
    n, p25, p50, p75 = S["br"][c]
    nome = sal_nome(S, c)
    periodo = sal_meses_txt(S)
    ufs = S["uf"].get(c, {})
    lu = sorted([kv for kv in ufs.items() if kv[0] in UFS], key=lambda kv: -kv[1][1])
    cidades = []
    for m6, d in S["mun"].items():
        v = d["c"].get(c)
        if v:
            cidades.append((m6, v))
    cidades.sort(key=lambda x: -x[1][0])
    fora = SAL_FORA_CLT.get(c)
    clt = " com carteira assinada" if fora else ""
    hero = card(f'<span class="eyebrow">Salário · {esc(periodo)}</span><h1>Salário de {esc(sal_min(nome))}{clt}: R$ {nf(p50, 0)}</h1>'
                f'<p class="lede">Metade das {nf(n, 0)} pessoas contratadas como {esc(sal_min(nome))} no Brasil de {periodo} começou ganhando até '
                f'<strong>R$ {nf(p50, 0)}</strong> por mês. A faixa do meio vai de R$ {nf(p25, 0)} a R$ {nf(p75, 0)}: um quarto ganhou menos e um quarto ganhou mais.</p>')
    tiles_ = ('<div class="tiles">' + tile("Salário mediano", f"R$ {nf(p50, 0)}", "por mês", "", "a") + tile("Faixa do meio", f"R$ {nf(p25, 0)} a {nf(p75, 0)}", "", "", "g")
              + tile("Contratações", nf(n, 0), "em 12 meses", "", "k") + "</div>")
    tu = card(cab("Por estado", '<span class="src">estados com pelo menos 20 contratações</span>') +
              tabela(["Estado", "Salário mediano", "Contratados"], [[esc(UFS[u][1]) if u in UFS else u, f"R$ {nf(v[1], 0)}", nf(v[0], 0)] for u, v in lu], ["l", "r", "r"])) if lu else ""
    lc = []
    for m6, v in cidades[:30]:
        m = S["m6"].get(m6)
        if not m:
            continue
        nomec = f'{m["nome"]} ({m["sigla"]})'
        lc.append([f'<a href="{mun_url(m)}">{esc(nomec)}</a>' if m["ficha"] else esc(nomec), f"R$ {nf(v[1], 0)}", nf(v[0], 0)])
    tc = card(cab("Cidades que mais contrataram", '<span class="src">com pelo menos 10 contratações</span>') +
              tabela(["Cidade", "Salário mediano", "Contratados"], lc, ["l", "r", "r"])) if lc else ""
    fam = [x for x in S["br"] if x[:4] == c[:4] and x != c]
    fam.sort(key=lambda x: -S["br"][x][0])
    rel = card("<h2>Profissões parecidas</h2><ul class=\"plain\">" + "".join(f'<li>{sal_link(S, x)} · R$ {nf(S["br"][x][2], 0)}</li>' for x in fam[:10]) + "</ul>") if fam else ""
    nota = card("<p class=\"small\">Salário de contratação com carteira assinada (Novo Caged), contratos com salário mensal e jornada de 30 horas ou mais. "
                f"Não é a média de quem já trabalha na profissão. Código CBO {c[:4]}-{c[4:]}. Fonte: {F_SAL}. "
                f'<a href="{SAL_URL}">Ver outras profissões →</a></p>')
    aviso = (card(f'<h2>Atenção: estes números são só das contratações com carteira assinada</h2><p>{esc(fora)} '
                  f'O Novo Caged registra apenas quem é contratado pela CLT, por isso os {nf(n, 0)} casos abaixo são uma parte pequena da profissão '
                  'e o valor não representa o salário típico de quem a exerce.</p>') if fora else "")
    if c in SAL_OFICIAL:
        # A página abre com o salário do cargo (lei ou tabela do tribunal); o número do Caged fica como dado secundário, logo abaixo.
        hero = card(f'<span class="eyebrow">Salário · {esc(periodo)}</span><h1>Salário de {esc(sal_min(nome))}{clt}: R$ {nf(p50, 0)}</h1>'
                    f'<p class="lede">{SAL_OFICIAL[c]["lede"]}</p>'
                    f'<p class="small">Os R$ {nf(p50, 0)} do título são outra coisa: a mediana das {nf(n, 0)} contratações com carteira assinada registradas no '
                    f'Novo Caged de {periodo}, que não incluem quem passou no concurso. Esses dados estão mais abaixo.</p>')
        aviso = card('<h2>Contratações com carteira assinada (Novo Caged)</h2>'
                     f'<p>{esc(fora)} Abaixo estão só as {nf(n, 0)} contratações pela CLT com este código de profissão: metade começou ganhando até '
                     f'R$ {nf(p50, 0)}, e a faixa do meio vai de R$ {nf(p25, 0)} a R$ {nf(p75, 0)}. O valor não representa o salário de quem está no cargo.</p>')
        corpo = hero + sal_oficial(c) + aviso + tiles_ + sal_fontes_publicas(c) + f'<div class="cols">{tu}{tc}</div>' + rel + nota
    else:
        corpo = hero + aviso + tiles_ + (sal_fontes_publicas(c) if fora else "") + f'<div class="cols">{tu}{tc}</div>' + rel + nota
    # Teste A/B de título (começou em 05/12/2026): metade das profissões, sorteada pelo endereço, usa a variante B,
    # no formato da busca ("quanto ganha um operador de caixa") e curta o bastante para não ser cortada no Google.
    # Medir no Search Console (Páginas, 28 dias, CTR e posição) separando por sal_variante(); manter a que ganhar.
    ano = S["meses"][-1][:4]
    if sal_variante(S["slug"][c]) == "B":
        titulo = (f"Quanto ganha {sal_min(nome)} com carteira assinada em {ano}: R$ {nf(p50, 0)}" if fora
                  else f"Quanto ganha {sal_min(nome)} em {ano}: R$ {nf(p50, 0)} por mês")
        desc = (f"Salário de {sal_min(nome)}: metade dos contratados em {periodo} começou ganhando até R$ {nf(p50, 0)}; "
                f"a faixa do meio vai de R$ {nf(p25, 0)} a R$ {nf(p75, 0)}. Por estado e cidade, com dados do Novo Caged."
                + (" Veja também onde consultar o salário de quem é servidor." if fora else ""))
    elif fora:
        titulo = f"Salário de {sal_min(nome)} com carteira assinada (CLT): R$ {nf(p50, 0)} de mediana"
        desc = (f"Quanto ganha {sal_min(nome)} contratado pela CLT: mediana de R$ {nf(p50, 0)} em {nf(n, 0)} contratações ({periodo}). "
                f"{fora} Veja por que o valor é diferente.")
    else:
        titulo = f"Salário de {sal_min(nome)}: R$ {nf(p50, 0)} (mediana de contratação) por estado e cidade"
        desc = (f"Quanto ganha {sal_min(nome)}: salário mediano de contratação de R$ {nf(p50, 0)} no Brasil ({periodo}), "
                f"com {nf(n, 0)} contratações. Por estado e nas cidades que mais contratam.")
    return pagina(B, sal_url(S, c), titulo, desc,
                  corpo, "/emprego/", [("/emprego/", "Emprego"), (SAL_URL, "Salários"), (None, nome)],
                  noindex=bool(SAL_INDEXAR) and S["slug"][c] not in SAL_INDEXAR)


def card_sal_mun(B: Base, m: dict) -> str:
    S = getattr(B, "sal", None)
    if not S:
        return ""
    d = S["mun"].get(m["cod"][:6])
    if not d or not d.get("c"):
        return ""
    top = list(d["c"].items())[:15]
    return card(cab(f"Salário de quem foi contratado em {esc(m['nome'])}", f'<span class="src">{sal_meses_txt(S)}</span>') +
                f'<p>Metade das {nf(d["t"][0], 0)} pessoas contratadas com carteira assinada na cidade começou ganhando até <strong>R$ {nf(d["t"][1], 0)}</strong> por mês. '
                'Profissões que mais contrataram:</p>' +
                tabela(["Profissão", "Salário mediano", "Contratados"], [[sal_link(S, cc), f"R$ {nf(v[1], 0)}", nf(v[0], 0)] for cc, v in top], ["l", "r", "r"]) +
                f'<span class="src">Salário de contratação (Novo Caged), jornada de 30 horas ou mais. Fonte: {F_SAL}. <a href="{SAL_URL}">Salário por profissão no Brasil →</a></span>')


# ------------------------------------------------------------------ emprego por município e setor (Novo Caged)
EMP_URL = "/emprego/cidades/"
F_EMP = "Ministério do Trabalho e Emprego, Novo Caged (movimentações, declarações fora do prazo e exclusões)"


def emp_prepara(E: dict, mun: dict | None) -> dict:
    m6 = {cod[:6]: m for cod, m in mun["mun"].items()} if mun else {}
    return {**E, "m6": m6}


def emp_tot(b: dict) -> tuple[int, int, int]:
    a = sum(x[0] for x in b["m"])
    d = sum(x[1] for x in b["m"])
    return a, d, a - d


def emp_ym(E: dict, i: int) -> str:
    p = E["meses"][i]
    return f"{p[:4]}-{p[4:]}"


def emp_periodo(E: dict) -> str:
    return f"{mes_nome(emp_ym(E, 0))} a {mes_nome(emp_ym(E, -1))}"


def emp_setores(E: dict, b: dict, lim: int | None = None) -> str:
    sec = [(k, v) for k, v in b["s"].items() if v[0] or v[1]]
    sec.sort(key=lambda kv: -(kv[1][0] - kv[1][1]))
    if lim and len(sec) > lim:
        sec = sec[:lim // 2] + [kv for kv in sec[-(lim - lim // 2):] if kv not in sec[:lim // 2]]
    rows = [[esc(E["secoes"].get(k, k)), f"<strong>{saldo_txt(a - d)}</strong>", nf(a, 0), nf(d, 0)] for k, (a, d) in sec]
    return (tabela(["Setor", "Saldo", "Adm.", "Desl."], rows, ["l", "r", "r", "r"]) +
            '<p class="small">Adm. = admissões; Desl. = desligamentos (inclui pedidos de demissão e aposentadorias).</p>')


def emp_ranking_uf(E: dict, uf2: str) -> list:
    out = []
    for k, b in E["mun"].items():
        m = E["m6"].get(k)
        if m and m["uf2"] == uf2:
            out.append((emp_tot(b)[2], k))
    out.sort(reverse=True)
    return [k for _, k in out]


def card_emp_mun(B: Base, m: dict) -> str:
    E = getattr(B, "emp", None)
    if not E:
        return ""
    b = E["mun"].get(m["cod"][:6])
    if not b:
        return ""
    a, d, sd = emp_tot(b)
    ult_a, ult_d = b["m"][-1]
    rk = emp_ranking_uf(E, m["uf2"])
    pos = rk.index(m["cod"][:6]) + 1 if m["cod"][:6] in rk else None
    uf = B.mun["uf"][m["uf2"]]
    verbo = "criou" if sd > 0 else "fechou" if sd < 0 else "manteve"
    txt = (f'<p>De {emp_periodo(E)}, {esc(m["nome"])} teve {nf(a, 0)} admissões e {nf(d, 0)} desligamentos com carteira assinada: '
           + (f'<strong>{verbo} {nf(abs(sd), 0)} vagas</strong>' if sd else "<strong>saldo zero</strong>")
           + (f' ({nf(abs(sd) / m["pop"] * 1000, 1)} por mil habitantes)' if sd and m.get("pop") else "") + "."
           + (f' É o {pos}º saldo {uf_de(m["uf2"], esc(uf["nome"]))}, entre {len(rk)} municípios.' if pos else "")
           + f' Em {mes_nome(emp_ym(E, -1))}, o saldo foi de {saldo_txt(ult_a - ult_d)}.</p>')
    vals = [x[0] - x[1] for x in b["m"]]
    rot = [mes_curtinho(emp_ym(E, i)) for i in range(len(vals))]
    linhas = [(emp_ym(E, i), x[0], x[1], x[0] - x[1]) for i, x in enumerate(b["m"])]
    graf = grafico(B, f"emp-{m['cod']}", f"Empregos com carteira em {esc(m['nome'])}", F_EMP,
                   svg_barras(vals, rot, f"Gráfico de barras do saldo mensal de empregos com carteira em {m['nome']} nos últimos 12 meses", unidade="Saldo de vagas no mês"),
                   ["Mês", "Admissões", "Desligamentos", "Saldo"], linhas, "Municípios", casas=0, nota=txt,
                   ultimo=f"{mes_nome(emp_ym(E, -1))}: {saldo_txt(ult_a - ult_d)}",
                   csv_href="/dados/emprego-municipios.csv", csv_rotulo="CSV de todas as cidades")
    setores = card(cab(f"Setores que mais contrataram e demitiram em {esc(m['nome'])}", f'<span class="src">{emp_periodo(E)}</span>') +
                   emp_setores(E, b, 12) +
                   f'<span class="src">Saldo = admissões menos desligamentos, empregos com carteira assinada. Fonte: {esc(F_EMP)}. '
                   f'<a href="/emprego/{UFS[m["uf2"]][0]}/">Cidades {uf_de(m["uf2"], esc(uf["nome"]))} que mais criaram empregos →</a></span>')
    return graf + setores


def emp_csv(B: Base) -> None:
    E = B.emp
    linhas = []
    for k, b in E["mun"].items():
        m = E["m6"].get(k)
        if not m:
            continue
        for i, x in enumerate(b["m"]):
            linhas.append((m["cod"], m["nome"], m["sigla"], emp_ym(E, i), x[0], x[1], x[0] - x[1]))
    linhas.sort()
    B.csvs["emprego-municipios"] = {"titulo": "Emprego com carteira por município e mês (admissões, desligamentos e saldo, Novo Caged)", "fonte": F_EMP,
                                    "ultimo": mes_curto(emp_ym(E, -1)), "grupo": "Emprego",
                                    "cab": ["Código IBGE", "Município", "UF", "Mês", "Admissões", "Desligamentos", "Saldo"], "linhas": linhas}


def emp_linha_mun(E: dict, k: str, com_uf=True) -> list:
    m = E["m6"][k]
    a, d, sd = emp_tot(E["mun"][k])
    nome = f'{m["nome"]} ({m["sigla"]})' if com_uf else m["nome"]
    lk = f'<a href="{mun_url(m)}">{esc(nome)}</a>' if m.get("ficha") else esc(nome)
    pm = nf(sd / m["pop"] * 1000, 1) if m.get("pop") else "–"
    return [lk, f"<strong>{saldo_txt(sd)}</strong>", pm]


EMP_CAB = (["Cidade", "Saldo de vagas", "Por mil hab."], ["l", "r", "r"])


def card_emp_uf(B: Base, u: dict) -> str:
    """Bloco das páginas /emprego/<estado>/: cidades do estado que mais criaram e fecharam vagas, e setores."""
    E = getattr(B, "emp", None)
    if not E:
        return ""
    uf2 = u["cod"]
    rk = [k for k in emp_ranking_uf(E, uf2) if k in E["m6"]]
    b = E["uf"].get(str(int(uf2)))
    if not rk or not b:
        return ""
    a, d, sd = emp_tot(b)
    top = [emp_linha_mun(E, k, False) for k in rk[:30]]
    pior = [emp_linha_mun(E, k, False) for k in rk[::-1][:10] if emp_tot(E["mun"][k])[2] < 0]
    t1 = card(cab(f"Cidades {uf_de(uf2, esc(u['nome']))} que mais criaram empregos com carteira", f'<span class="src">{emp_periodo(E)}</span>') +
              f'<p>No estado, foram {nf(a, 0)} admissões e {nf(d, 0)} desligamentos: saldo de <strong>{saldo_txt(sd)} vagas</strong> em 12 meses.</p>' +
              tabela(EMP_CAB[0], top, EMP_CAB[1]))
    t2 = card(cab("Cidades que mais fecharam vagas") + tabela(EMP_CAB[0], pior, EMP_CAB[1])) if pior else ""
    t3 = card(cab(f"Por setor {EM[u['sigla']]}", f'<span class="src">{emp_periodo(E)}</span>') + emp_setores(E, b) +
              f'<span class="src">Fonte: {esc(F_EMP)}. <a href="{EMP_URL}">Ranking das cidades do Brasil →</a></span>')
    return t1 + t2 + t3


def pg_emp_cidades(B: Base) -> str:
    E = B.emp
    a, d, sd = emp_tot(E["br"])
    todos = sorted((k for k in E["mun"] if k in E["m6"]), key=lambda k: -emp_tot(E["mun"][k])[2])
    top = [emp_linha_mun(E, k) for k in todos[:50]]
    pior = [emp_linha_mun(E, k) for k in todos[::-1][:20] if emp_tot(E["mun"][k])[2] < 0]
    grandes = [k for k in todos if (E["m6"][k].get("pop") or 0) >= 100000]
    grandes.sort(key=lambda k: -emp_tot(E["mun"][k])[2] / E["m6"][k]["pop"])
    prop = [emp_linha_mun(E, k) for k in grandes[:30]]
    k0 = todos[0]
    m0 = E["m6"][k0]
    lede = (f"De {emp_periodo(E)}, o Brasil teve {nf(a, 0)} admissões e {nf(d, 0)} desligamentos com carteira assinada, "
            f"um saldo de <strong>{saldo_txt(sd)} vagas</strong>. A cidade que mais criou empregos foi <strong>{esc(m0['nome'])} ({m0['sigla']})</strong>, "
            f"com saldo de {saldo_txt(emp_tot(E['mun'][k0])[2])}.")
    hero = card(f'<span class="eyebrow">Emprego · Novo Caged</span><h1>Cidades que mais criaram empregos com carteira assinada</h1><p class="lede">{lede}</p>')
    busca = mun_busca_html(B, "Veja a sua cidade") if B.tem_mun else ""
    t1 = card(cab("As 50 cidades com maior saldo de vagas", f'<span class="src">{emp_periodo(E)}</span>') + tabela(EMP_CAB[0], top, EMP_CAB[1]))
    t2 = card(cab("Cidades grandes que mais criaram vagas por habitante", '<span class="src">100 mil habitantes ou mais</span>') + tabela(EMP_CAB[0], prop, EMP_CAB[1]))
    t3 = card(cab("Cidades que mais fecharam vagas") + tabela(EMP_CAB[0], pior, EMP_CAB[1])) if pior else ""
    ufs = []
    for u in B.uf_lista() if B.tem_emprego else []:
        bu = E["uf"].get(str(int(u["cod"])))
        if bu:
            ua, ud, us = emp_tot(bu)
            ufs.append((us, [f'<a href="/emprego/{u["slug"]}/">{esc(u["nome"])} ({u["sigla"]})</a>', f"<strong>{saldo_txt(us)}</strong>", nf(ua, 0), nf(ud, 0)]))
    ufs.sort(key=lambda x: -x[0])
    t4 = card(cab("Por estado", '<span class="src">clique para ver as cidades do estado</span>') +
              tabela(["Estado", "Saldo", "Adm.", "Desl."], [r for _, r in ufs], ["l", "r", "r", "r"])) if ufs else ""
    t5 = card(cab("Por setor no Brasil", f'<span class="src">{emp_periodo(E)}</span>') + emp_setores(E, E["br"]))
    nota = card("<h2>De onde vêm os números</h2>"
                "<p>São os microdados do Novo Caged, do Ministério do Trabalho e Emprego: cada admissão e cada desligamento de emprego com carteira assinada, "
                "pelo município do estabelecimento. Entram também as declarações feitas fora do prazo, no mês a que se referem, e saem as exclusões, como faz o Ministério. "
                "Por isso os números podem diferir um pouco dos divulgados no dia do anúncio de cada mês.</p>"
                "<p>O saldo mostra quantas vagas com carteira foram criadas ou fechadas, não quantas pessoas trabalham na cidade. "
                "Trabalho informal, servidores estatutários e quem trabalha por conta própria não entram no Caged.</p>"
                '<p class="small"><a href="/dados/emprego-municipios.csv" download>Baixar CSV com todos os municípios, mês a mês</a> · '
                f'<a href="{SAL_URL}">Salário por profissão</a> · <a href="/emprego/">Desemprego no Brasil</a></p>')
    corpo = hero + busca + t1 + t2 + t3 + t4 + t5 + nota
    return pagina(B, EMP_URL, f"Cidades que mais criaram empregos com carteira em 12 meses ({emp_periodo(E)})",
                  f"Ranking das cidades que mais criaram e fecharam vagas com carteira assinada, de {emp_periodo(E)}, pelo Novo Caged. Saldo, admissões e desligamentos de {nf(len(todos), 0)} municípios, por estado e setor.",
                  corpo, "/emprego/", [("/emprego/", "Emprego"), (None, "Cidades")])


def link_emp(B: Base) -> str:
    return (f'<p class="ir-p"><a class="ir" href="{EMP_URL}" data-goatcounter-click="emprego-cidades-botao">Cidades que mais criaram empregos</a></p>'
            if getattr(B, "emp", None) else "")


# ------------------------------------------------------------------ FPM por município (Tesouro Nacional, transferências constitucionais)
FPM_URL = "/fpm/"
F_FPM = "Tesouro Nacional (transferências constitucionais)"
FPM_MESES_PAG = 36        # meses no gráfico e na tabela da cidade
FPM_MIN_UFS = 25          # mês só entra na série quando quase todos os estados já vieram (senão o total do Brasil sai baixo)


def brl_curto(v: float) -> str:
    """Para tabelas estreitas (celular): 88 mil / 2,8 mi / 1,2 bi, sem o "R$" (que vai no cabeçalho)."""
    if v >= 1e9:
        return f"{nf(v / 1e9, 1)} bi"
    if v >= 1e6:
        return f"{nf(v / 1e6, 1)} mi"
    if v >= 1e3:
        return f"{nf(v / 1e3, 0)} mil"
    return nf(v, 0)


# outros repasses da União que vêm no mesmo arquivo do Tesouro (o Fundeb fica de fora: é dinheiro da educação, com regra própria)
FPM_OUTROS_CAT = {"ITR/ITR": "itr", "Royalties/ANP": "petroleo", "Royalties/FEP": "petroleo", "Royalties/CFEM": "mineracao",
                  "Royalties/CFH": "energia", "Royalties/ITA": "energia", "LC 176/2020 (ADO25)/LC 176/2020 (ADO25)": "kandir",
                  "IOF-Ouro/IOF Ouro": "iof_ouro"}
FPM_OUTROS_ORDEM = ["petroleo", "itr", "mineracao", "energia", "kandir", "iof_ouro"]
FPM_OUTROS_NOME = {"petroleo": ("Royalties do petróleo", "direto da ANP e pelo Fundo Especial do Petróleo"),
                   "itr": ("ITR", "parte do imposto sobre propriedade rural"),
                   "mineracao": ("Royalties da mineração (CFEM)", "compensação pela extração de minérios"),
                   "energia": ("Compensação de hidrelétricas", "pelo uso da água na geração de energia, inclusive Itaipu"),
                   "kandir": ("Lei Kandir (LC 176)", "compensação pela isenção de ICMS nas exportações"),
                   "iof_ouro": ("IOF-Ouro", "imposto sobre o ouro usado como ativo financeiro")}


def fpm_url(m: dict) -> str:
    return f"{mun_url(m)}fpm/"


def _e_fpm(parcela: str) -> bool:
    """"FPM/FPM" e "FPM 1%/FPM 1%" (adicional de julho, setembro e dezembro) entram; "FUNDEB/FPM" é Fundeb e fica de fora."""
    return parcela.split("/")[0].strip().upper().startswith("FPM")


FPM_LACUNAS_2024 = {"2024-01", "2024-02", "2024-08", "2024-10", "2024-11"}


def fpm_nota_lacunas(ms: list) -> str:
    """Nota sob o gráfico do FPM quando a janela mostrada cobre meses que ficaram de fora por defeito do arquivo do Tesouro."""
    if not ms:
        return ""
    falta = sorted(k for k in FPM_LACUNAS_2024 if ms[0] < k < ms[-1] and k not in ms)
    if not falta:
        return ""
    nomes = [MES_CURTO[int(k[5:]) - 1] for k in falta]
    lista = (", ".join(nomes[:-1]) + " e " + nomes[-1]) if len(nomes) > 1 else nomes[0]
    return (f'<p class="small">Sem dado em {lista} de 2024: nos arquivos do Tesouro Nacional desses meses, o 3º decêndio do FPM veio zerado '
            f'para todos os municípios, e o Tesouro não republicou. Para o gráfico não mostrar uma queda que não aconteceu, esses meses ficam de fora. '
            f'Em parte deles, o 1º decêndio do mês seguinte veio maior que o normal, sinal de que o crédito caiu no começo do mês seguinte; '
            f'por isso setembro e dezembro de 2024 aparecem acima do habitual.</p>')


def fpm_prepara(pasta: Path, mun: dict | None, hoje: dt.date):
    """data/transferencias/AAAA-MM.json.gz (scripts/fpm.py) -> FPM por município e mês, com os três decêndios.
    Conta como FPM as parcelas "FPM/..." e "FPM 1%/..."; "FUNDEB/FPM" fica de fora, porque é o Fundeb.
    Só municípios com ficha ganham página. None se não houver dado."""
    if not mun or not pasta.exists():
        return None
    cod6 = {c[:6]: c for c in mun["mun"]}
    serie, meses, parcelas = {}, [], set()
    extra1, outros, tot_outros = {}, {}, {}   # adicional de 1% por mês; outros repasses da União por mês e categoria
    atual = f"{hoje.year}-{hoje.month:02d}"
    pub = {}   # mês -> data em que o Tesouro publicou o arquivo dele
    for arq in sorted(pasta.glob("*.json.gz")):
        try:
            ob = json.loads(gzip.decompress(arq.read_bytes()))
        except Exception:  # noqa: BLE001
            continue
        ym = ob.get("mes") or arq.name[:7]
        if len(ob.get("ufs") or {}) < FPM_MIN_UFS:
            continue
        pub[ym] = (ob.get("publicado") or "")[:10]
        tem = False
        for cod, parc in (ob.get("mun") or {}).items():
            c = cod if cod in mun["mun"] else cod6.get(cod[:6])
            if not c:
                continue
            d = [0.0, 0.0, 0.0, 0.0]
            for nome, v in parc.items():
                if nome.startswith("_"):
                    continue
                cat = FPM_OUTROS_CAT.get(nome)
                if cat:
                    o = outros.setdefault(c, {}).setdefault(ym, {})
                    o[cat] = o.get(cat, 0.0) + v[3]
                    tot_outros.setdefault(ym, {})[cat] = tot_outros.get(ym, {}).get(cat, 0.0) + v[3]
                if not _e_fpm(nome):
                    continue
                if nome.upper().startswith("FPM 1%"):
                    extra1.setdefault(c, {})[ym] = extra1.get(c, {}).get(ym, 0.0) + v[3]
                parcelas.add(nome)
                for k in range(4):
                    d[k] += v[k]
            if d[3] > 0:
                serie.setdefault(c, {})[ym] = d
                tem = True
        if tem:
            meses.append(ym)
    meses = sorted(meses)
    # mês com defeito na base do Tesouro fica de fora (vira lacuna, não queda nem pico): total do Brasil muito fora da mediana
    # (set/2024 veio em centavos) ou 3º decêndio zerado no país inteiro (jan, fev, ago, out e nov/2024 vieram assim)
    tot = {k: sum(s.get(k, [0, 0, 0, 0])[3] for s in serie.values()) for k in meses}
    d3 = {k: sum(s.get(k, [0, 0, 0, 0])[2] for s in serie.values()) for k in meses}
    if len(meses) >= 6:
        mt, md3 = statistics.median(tot.values()), statistics.median(d3.values())
        ruins = {k for k in meses if not (0.4 * mt <= tot[k] <= 3 * mt) or (k < atual and d3[k] < 0.1 * md3)}
        for s in serie.values():
            for k in ruins:
                s.pop(k, None)
        meses = [k for k in meses if k not in ruins]
    fechados = [m_ for m_ in meses if m_ < atual]
    if len(fechados) < 2:
        return None
    ult = fechados[-1]
    ano = int(ult[:4])
    out = {"mun": {}, "meses": meses, "fechados": fechados, "ult": ult, "atual": atual if atual in meses else None, "parcelas": sorted(parcelas),
           "br": {k: sum(s.get(k, [0, 0, 0, 0])[3] for s in serie.values()) for k in meses}, "publicado": pub.get(ult, "")}

    def soma(s, ini, fim):
        return sum(v[3] for k, v in s.items() if ini <= k <= fim)
    # outros repasses: soma dos 12 últimos meses fechados; categoria que não veio em algum desses meses no país inteiro
    # (o Tesouro às vezes publica o mês sem uma linha) fica de fora, para não mostrar um total menor do que o real
    ult12 = fechados[-12:]
    seguidos = len(ult12) == 12 and (int(ult12[-1][:4]) * 12 + int(ult12[-1][5:])) - (int(ult12[0][:4]) * 12 + int(ult12[0][5:])) == 11
    cats_ok = [k for k in FPM_OUTROS_ORDEM if seguidos and all((tot_outros.get(ym) or {}).get(k) for ym in ult12)]
    out["outros_meses"] = (ult12[0], ult12[-1]) if seguidos else None
    out["extra1_br"] = {}
    for c_, ex in extra1.items():
        for ym, v in ex.items():
            if ym in meses:
                out["extra1_br"][ym] = out["extra1_br"].get(ym, 0.0) + v
    for c, s in serie.items():
        m = mun["mun"][c]
        u = s.get(ult, [0, 0, 0, 0])[3]
        a12 = f"{ano - 1}{ult[4:]}"
        ytd = soma(s, f"{ano}-01", ult)
        ytd0 = soma(s, f"{ano - 1}-01", a12)
        t12 = soma(s, f"{ano - 1}-{int(ult[5:]) + 1:02d}" if ult[5:] != "12" else f"{ano}-01", ult)
        tem_ytd0 = all(f"{ano - 1}-{k:02d}" in s for k in range(1, int(ult[5:]) + 1))
        o12 = {k: sum((outros.get(c, {}).get(ym) or {}).get(k, 0.0) for ym in ult12) for k in cats_ok}
        out["mun"][c] = {"serie": s, "u": u, "u12": s.get(a12, [0, 0, 0, 0])[3] or None, "ytd": ytd, "ytd0": ytd0 if tem_ytd0 else None,
                         "t12": t12, "pc12": t12 / m["pop"] if m["pop"] else None, "extra1": extra1.get(c, {}),
                         "outros12": {k: v for k, v in o12.items() if v > 0}}
    for u2 in mun["uf"]:
        cods = [c for c in out["mun"] if mun["mun"][c]["uf2"] == u2]
        for pos, c in enumerate(sorted(cods, key=lambda c: -out["mun"][c]["t12"]), 1):
            out["mun"][c]["pos_uf"], out["mun"][c]["n_uf"] = pos, len(cods)
        com_pc = [c for c in cods if out["mun"][c]["pc12"]]
        for pos, c in enumerate(sorted(com_pc, key=lambda c: -out["mun"][c]["pc12"]), 1):
            out["mun"][c]["pos_pc_uf"] = pos
    out["fichas"] = sorted((c for c in out["mun"] if mun["mun"][c]["ficha"]), key=lambda c: -out["mun"][c]["t12"])
    return out if out["fichas"] else None


def fpm_datas(hoje: dt.date, n: int = 6) -> list[dt.date]:
    """Próximas datas de crédito do FPM: dias 10, 20 e 30 (no fim de fevereiro, o último dia); em sábado ou domingo, o dia útil anterior."""
    out = []
    a, m = hoje.year, hoje.month
    while len(out) < n:
        ultimo = (dt.date(a + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)).day
        for d in (10, 20, min(30, ultimo)):
            x = dt.date(a, m, d)
            while x.weekday() >= 5:
                x -= dt.timedelta(days=1)
            if x >= hoje and len(out) < n:
                out.append(x)
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    return out


FPM_TEXTO = ('<h2>Como ler</h2><p>O <strong>Fundo de Participação dos Municípios (FPM)</strong> é a parte do Imposto de Renda e do IPI que a União '
             'repassa às prefeituras, como manda a Constituição. Cada cidade recebe conforme um coeficiente que depende principalmente do tamanho da '
             'população; nas cidades pequenas, o FPM costuma ser a maior receita da prefeitura.</p>'
             '<p>O dinheiro sai em três parcelas por mês, os <strong>decêndios</strong>: créditos nos dias 10, 20 e 30 (ou no dia útil anterior). '
             'Como acompanha a arrecadação do IR e do IPI, o valor varia de mês para mês.</p>'
             '<p class="small">Valores como divulgados pelo Tesouro Nacional (transferências constitucionais), somando as parcelas do FPM do mês, '
             'inclusive os adicionais de 1% de julho, setembro e dezembro. O Tesouro informa o FPM já sem a parte que vai para o Fundeb, '
             'que aparece à parte nos dados. Os números de cada mês saem por volta do dia 8 do mês seguinte.</p>')


def card_fpm_mun(B: Base, m: dict) -> str:
    """Resumo do FPM na ficha da cidade, com link para a página completa."""
    F = getattr(B, "fpm", None)
    f = F and F["mun"].get(m["cod"])
    if not f or m["cod"] not in F["fichas"]:
        return ""
    ult = F["ult"]
    txt = (f'<p>Em {mes_nome(ult)}, {esc(m["nome"])} recebeu <strong>{brl_abrev(f["u"])}</strong> do Fundo de Participação dos Municípios'
           + (f' ({sinal((f["u"] / f["u12"] - 1) * 100, 1)}% sobre {mes_curto(f"{int(ult[:4]) - 1}{ult[4:]}")})' if f["u12"] else "")
           + f'. Em 12 meses, foram {brl_abrev(f["t12"])}' + (f', ou R$ {nf(f["pc12"], 0)} por habitante' if f["pc12"] else "") + '.</p>')
    return card(cab("FPM: repasse da União", f'<span class="src">{mes_curto(ult)}</span>') + txt
                + f'<p><a href="{fpm_url(m)}">FPM de {esc(m["nome"])} mês a mês e por decêndio →</a></p>')


def pg_fpm_mun(B: Base, m: dict) -> str:
    F, x = B.fpm, B.mun
    f = F["mun"][m["cod"]]
    uf = x["uf"][m["uf2"]]
    nome = f'{m["nome"]} ({m["sigla"]})'
    ult, s = F["ult"], f["serie"]
    ano = ult[:4]
    lede = f'Em {mes_nome(ult)}, {esc(m["nome"])} recebeu <strong>{brl_abrev(f["u"])}</strong> do Fundo de Participação dos Municípios (FPM)'
    if f["u12"]:
        lede += f', {sinal((f["u"] / f["u12"] - 1) * 100, 1)}% em relação a {mes_nome(f"{int(ano) - 1}{ult[4:]}")}'
    lede += f'. De janeiro a {MESES[int(ult[5:]) - 1]} de {ano}, foram <strong>{brl_abrev(f["ytd"])}</strong>'
    if f["ytd0"]:
        lede += f' ({sinal((f["ytd"] / f["ytd0"] - 1) * 100, 1)}% sobre o mesmo período de {int(ano) - 1})'
    lede += "."
    if f["pc12"]:
        lede += (f' Em 12 meses, o FPM somou R$ {nf(f["pc12"], 0)} por habitante, o {f["pos_pc_uf"]}º maior valor por habitante entre os {f["n_uf"]} municípios '
                 f'{uf_de(m["uf2"], esc(uf["nome"]))}.')
    hero = card(f'<span class="eyebrow">FPM · {esc(uf["nome"])}</span><h1>FPM de {esc(nome)}: repasses mês a mês</h1><p class="lede">{lede}</p>')
    tiles = [tile(f"FPM de {mes_curtinho(ult)}", *brl_partes(f["u"]), chg((f["u"] / f["u12"] - 1) * 100, 1, "%", " em 12 meses") if f["u12"] else "", "a"),
             tile(f"Acumulado de {ano}", *brl_partes(f["ytd"]), chg((f["ytd"] / f["ytd0"] - 1) * 100, 1, "%", f" sobre {int(ano) - 1}") if f["ytd0"] else "", "b"),
             tile("Últimos 12 meses", *brl_partes(f["t12"]), f'<span class="chg flat">● {f["pos_uf"]}º {uf_de(m["uf2"], esc(uf["nome"]))}</span>', "g"),
             tile("Por habitante (12 meses)", nf(f["pc12"], 0) if f["pc12"] else "–", "R$", "", "k")]
    ms = [k for k in F["fechados"] if k in s][-FPM_MESES_PAG:]
    svg = svg_barras([s[k][3] / 1e6 for k in ms], [mes_curtinho(k) for k in ms], f"FPM recebido por {m['nome']} ({m['sigla']}) mês a mês, em R$ milhões", unidade="R$ milhões")
    linhas = [(k, s[k][0], s[k][1], s[k][2], s[k][3]) for k in ms]
    g = grafico(B, "fpm-municipio", f"FPM de {esc(m['nome'])} ({m['sigla']}) mês a mês", F_FPM, svg,
                ["Mês", "1º decêndio (R$)", "2º decêndio (R$)", "3º decêndio (R$)", "Total do mês (R$)"], linhas, "FPM", casas=0,
                nota=f'<p class="small">Soma dos três repasses de cada mês, nos últimos {len(ms)} meses. A tabela abre cada mês por decêndio.</p>',
                ultimo=f"{brl_abrev(f['u'])} ({mes_curto(ult)})", csv_href="/dados/fpm-municipios.csv", csv_rotulo="Baixar CSV do FPM de todas as cidades")
    nota = fpm_nota_lacunas(ms)
    if nota:
        i_ = g.rfind("</")
        g = g[:i_] + nota + g[i_:]
    # decêndios dos meses mais recentes, com o mês em andamento quando já houver crédito
    rec = [k for k in F["meses"] if k in s][-4:][::-1]
    dec_rows = []
    for k in rec:
        d = s[k]
        rot = mes_curto(k) + ("*" if k == F["atual"] else "")
        dec_rows.append([esc(rot)] + [brl_curto(v) if v else "–" for v in d[:3]] + [f"<strong>{brl_curto(d[3])}</strong>"])
    datas = fpm_datas(B.hoje, 3)
    dec = card(cab("Repasses por decêndio", '<span class="src">dias 10, 20 e 30</span>') +
               tabela(["Mês", "Dia 10", "Dia 20", "Dia 30", "Total"], dec_rows, ["l", "r", "r", "r", "r"]) +
               '<p class="small">Valores em reais.' + (' * Mês em andamento: só os repasses já feitos.' if F["atual"] in rec else "") + '</p>' +
               f'<p class="small">Próximos créditos previstos: {", ".join(data_br(d_) for d_ in datas)} (em feriado, o crédito sai no dia útil anterior). '
               'O valor de cada decêndio só é conhecido perto da data, porque depende da arrecadação do IR e do IPI.</p>')
    # comparação com cidades do mesmo estado e porte parecido
    viz = [c for c in F["mun"] if x["mun"][c]["uf2"] == m["uf2"] and c != m["cod"] and x["mun"][c]["ficha"]]
    viz = sorted(viz, key=lambda c: abs(math.log(max(x["mun"][c]["pop"], 1) / max(m["pop"], 1))))[:6]
    comp_rows = [[f'<strong>{esc(m["nome"])}</strong>', brl_curto(m["pop"]).replace(" mil", " mil"), brl_curto(f["t12"]), nf(f["pc12"], 0) if f["pc12"] else "–"]]
    for c in sorted(viz, key=lambda c: -F["mun"][c]["t12"]):
        mm, ff = x["mun"][c], F["mun"][c]
        comp_rows.append([f'<a href="{fpm_url(mm)}">{esc(mm["nome"])}</a>', brl_curto(mm["pop"]), brl_curto(ff["t12"]), nf(ff["pc12"], 0) if ff["pc12"] else "–"])
    comp = card(cab(f'Cidades {uf_de(m["uf2"], esc(uf["nome"]))} de tamanho parecido', '<span class="src">FPM em 12 meses</span>') +
                tabela(["Cidade", "Habitantes", "R$", "R$ por hab."], comp_rows, ["l", "r", "r", "r"]))
    peso = ""
    c_ = m["contas"]
    if c_ and c_["rec"].get("destaques", {}).get("fpm") and c_["rec"]["total"]:
        p = c_["rec"]["destaques"]["fpm"] / c_["rec"]["total"] * 100
        peso = (f'<p>Nas contas que a prefeitura entregou ao Tesouro, o FPM foi <strong>{nf(p, 0)}% da receita de {c_["ano"]}</strong>. '
                f'<a href="{mun_url(m)}">Veja de onde vem e para onde vai o dinheiro da prefeitura</a>.</p>')
    texto = card(peso + FPM_TEXTO + f'<p class="small"><a href="{FPM_URL}">FPM de todos os municípios</a> · <a href="{mun_url(m)}">PIB e contas de {esc(m["nome"])}</a></p>')
    rel = B.rel["card"](m, mun_url(m), m["cod"] in B.rel["pdf"], "fpm") if getattr(B, "rel", None) and m["cod"] in B.rel["cods"] else ""
    corpo = f'{hero}<div class="tiles">{"".join(tiles)}</div>{rel}{fpm_extra_card(B, m, f)}{g}{radar_card(m, "fpm")}{colunas([dec, comp])}{fpm_outros_card(B, m, f)}{fpm_busca_html(B)}{texto}'
    desc = (f"{nome} recebeu {brl_abrev(f['u'])} de FPM em {mes_nome(ult)} e {brl_abrev(f['ytd'])} em {ano}. "
            "Repasses mês a mês e por decêndio (dias 10, 20 e 30), comparação com cidades vizinhas e dados do Tesouro Nacional.")
    cont = [("economia", mun_url(m), f"População e PIB de {m['nome']}", "De onde vem e para onde vai o dinheiro da prefeitura"),
            ("economia", FPM_URL, "FPM de todos os municípios", "Calendário dos repasses e ranking por estado")]
    if m["links"].get("oleo"):
        cont.append(("oleo", m["links"]["oleo"], f"Royalties de petróleo em {m['nome']}", "Quanto a prefeitura recebe de royalties"))
    return pagina(B, fpm_url(m), f"FPM de {nome}: {brl_abrev(f['u'])} em {mes_nome(ult)}", desc, corpo, "/municipios/",
                  [(FPM_URL, "FPM"), (f"/municipios/{uf['slug']}/", uf["nome"]), (mun_url(m), m["nome"]), (None, "FPM")], continuar=cont)


def fpm_extra_proximo(hoje: dt.date):
    """Próximo adicional de 1% (julho, setembro e dezembro, no crédito do dia 10) a partir de hoje, ou None se passou há pouco."""
    for a in (hoje.year, hoje.year + 1):
        for mes in (7, 9, 12):
            d = dt.date(a, mes, 10)
            while d.weekday() >= 5:
                d -= dt.timedelta(days=1)
            if d >= hoje:
                return d
    return None


def fpm_extra_card(B: Base, m: dict, f: dict) -> str:
    """Adicional de 1% do FPM (julho, setembro e dezembro): os últimos valores da cidade e a data do próximo."""
    ex = sorted(f.get("extra1", {}).items())[-4:]
    if not ex:
        return ""
    prox = fpm_extra_proximo(B.hoje)
    linhas = [[mes_nome(k).capitalize(), f"<strong>{brl_abrev(v)}</strong>"] for k, v in ex[::-1]]
    txt = (f'<p>Três vezes por ano, em julho, setembro e dezembro, as prefeituras recebem um FPM extra de 1%, junto com o crédito do dia 10. '
           f'Na última vez, em {mes_nome(ex[-1][0])}, {esc(m["nome"])} recebeu <strong>{brl_abrev(ex[-1][1])}</strong> de adicional.')
    if prox and (prox - B.hoje).days <= 45:
        txt += (f' O próximo sai em <strong>{data_br(prox)}</strong>. O valor depende da arrecadação do IR e do IPI e só é conhecido perto da data; '
                'esta página mostra o número quando o Tesouro publicar o mês.')
    txt += "</p>"
    return card(cab("Adicional de 1% do FPM", '<span class="src">julho, setembro e dezembro</span>') + txt +
                tabela(["Mês", "Adicional de 1%"], linhas, ["l", "r"]) +
                '<p class="small">O adicional já está somado ao FPM do mês no gráfico e nas tabelas desta página. '
                'O de dezembro vem da Emenda Constitucional 55, de 2007; o de julho, da Emenda 84, de 2014; o de setembro, da Emenda 112, de 2021.</p>')


def fpm_outros_card(B: Base, m: dict, f: dict) -> str:
    """Outros repasses da União para a prefeitura em 12 meses, ao lado do FPM (mesmo arquivo do Tesouro)."""
    o, per = f.get("outros12") or {}, B.fpm.get("outros_meses")
    if not o or not per:
        return ""
    linhas = [[f"<strong>FPM</strong>", f"<strong>{brl_abrev(f['t12'])}</strong>"]]
    for k in FPM_OUTROS_ORDEM:
        if k not in o:
            continue
        nome, desc = FPM_OUTROS_NOME[k]
        rot = esc(nome)
        if k == "petroleo" and m["links"].get("oleo"):
            rot = f'<a href="https://oleoemnumeros.com.br{m["links"]["oleo"]}" data-goatcounter-click="continue/economia-oleo">{rot}</a>'
        linhas.append([f'{rot}<br><span class="small">{esc(desc)}</span>', brl_abrev(o[k])])
    total = f["t12"] + sum(o.values())
    linhas.append(["Total", f"<strong>{brl_abrev(total)}</strong>"])
    return card(cab(f"Outros repasses da União para {esc(m['nome'])}", f'<span class="src">{mes_curto(per[0])} a {mes_curto(per[1])}</span>') +
                f'<p>Além do FPM, a prefeitura recebeu {brl_abrev(sum(o.values()))} em outros repasses constitucionais nos últimos 12 meses. '
                f'O FPM é {nf(f["t12"] / total * 100, 0)}% do total.</p>' +
                tabela(["Repasse", "12 meses"], linhas, ["l", "r"]) +
                '<p class="small">Fonte: Tesouro Nacional, transferências constitucionais aos municípios. Não inclui o Fundeb, que é dinheiro carimbado '
                'para a educação, nem convênios e emendas parlamentares. Repasse que o Tesouro deixou de publicar em algum dos 12 meses não aparece.</p>')


def fpm_busca_html(B: Base, titulo="FPM de outra cidade") -> str:
    return card(f'<span class="eyebrow">Busca</span><h2>{titulo}</h2>'
                '<label class="small" for="bf-busca">Digite o nome da cidade (sem precisar de acento)</label>'
                f'<div class="search"><input id="bf-busca" type="search" autocomplete="off" placeholder="Ex.: Santo Amaro, Frutal, Petrolina" data-indice="{FPM_URL}busca.json" aria-controls="bf-res"></div>'
                '<ul id="bf-res" class="busca-res" aria-live="polite"></ul>'
                f'<script src="/assets/busca.js?v={B.d["gerado_em"][:10]}" defer></script>')


def fpm_indice(B: Base) -> str:
    F, x = B.fpm, B.mun
    itens = [[x["mun"][c]["nome"], x["mun"][c]["sigla"], fpm_url(x["mun"][c]), f'FPM de {brl_abrev(F["mun"][c]["u"])} em {mes_curto(F["ult"])}'] for c in F["fichas"]]
    return json.dumps(itens, ensure_ascii=False, separators=(",", ":"))


def fpm_por_que_mes(F: dict, hoje: dt.date) -> str:
    """Explica por que o último mês da página é aquele: o Tesouro publica um arquivo por mês, com o mês anterior,
    e às vezes atrasa. Diz quando saiu o último arquivo e quais meses ainda faltam publicar."""
    ult = F["ult"]
    a, m = int(ult[:4]), int(ult[5:])
    # o arquivo de cada mês costuma sair até o dia 10 do mês seguinte: depois disso, o mês anterior já era esperado
    esp = (hoje.replace(day=1) - dt.timedelta(days=1)) if hoje.day > 10 else (hoje.replace(day=1) - dt.timedelta(days=1)).replace(day=1) - dt.timedelta(days=1)
    faltam = []
    while (a, m) < (esp.year, esp.month):
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
        faltam.append(MESES[m - 1])
    pub = F.get("publicado") or ""
    quando = f" O último arquivo saiu em {data_br(dt.date.fromisoformat(pub))}, com os dados de {MESES[int(ult[5:]) - 1]}." if pub else ""
    if faltam:
        lista = faltam[0] if len(faltam) == 1 else ", ".join(faltam[:-1]) + " e " + faltam[-1]
        resto = (f" Os dados de {lista} ainda não foram publicados pelo Tesouro. "
                 "Nosso robô confere todo dia e atualiza a página assim que o arquivo sair.")
    else:
        resto = " O arquivo de cada mês costuma sair no começo do mês seguinte; nosso robô confere todo dia."
    return (f'<p class="small"><strong>Por que o último mês é {mes_nome(ult)}?</strong> Os valores por cidade vêm de um arquivo mensal do Tesouro Nacional, '
            f'publicado depois que o mês termina.{quando}{resto} As datas dos próximos créditos estão no calendário abaixo.</p>')


def pg_fpm(B: Base) -> str:
    F, x = B.fpm, B.mun
    ult, ano = F["ult"], F["ult"][:4]
    br_u = F["br"][ult]
    br_12 = F["br"].get(f"{int(ano) - 1}{ult[4:]}")
    ytd = sum(v for k, v in F["br"].items() if k[:4] == ano and k <= ult)
    lede = (f'Em {mes_nome(ult)}, a União repassou <strong>{brl_abrev(br_u)}</strong> de FPM às prefeituras'
            + (f', {sinal((br_u / br_12 - 1) * 100, 1)}% em relação a {mes_nome(f"{int(ano) - 1}{ult[4:]}")}' if br_12 else "")
            + f'. Em {ano}, até {MESES[int(ult[5:]) - 1]}, foram {brl_abrev(ytd)}. Busque sua cidade para ver os repasses mês a mês e por decêndio.')
    hero = card(f'<span class="eyebrow">FPM · {mes_curto(ult)}</span><h1>FPM por município: quanto cada cidade recebe</h1><p class="lede">{lede}</p>'
                + fpm_por_que_mes(F, B.hoje))
    datas = fpm_datas(B.hoje, 6)
    prox1 = fpm_extra_proximo(B.hoje)
    cal = card(cab("Próximos repasses", '<span class="src">datas previstas</span>') +
               tabela(["Data", "Dia da semana"], [[data_br(d_) + (' <span class="small">+ adicional de 1%</span>' if d_ == prox1 else ""),
                                                   ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"][d_.weekday()] + "-feira" * (d_.weekday() < 5)] for d_ in datas], ["l", "l"]) +
               '<p class="small">O FPM é creditado nos dias 10, 20 e 30 de cada mês; em fim de semana ou feriado, no dia útil anterior.</p>')
    ex_br = sorted(F.get("extra1_br", {}).items())[-4:]
    extra = ""
    if ex_br:
        extra = card(cab("Adicional de 1% do FPM", '<span class="src">julho, setembro e dezembro</span>') +
                     f'<p>Em julho, setembro e dezembro, as prefeituras recebem um FPM extra de 1%, junto com o crédito do dia 10. '
                     f'Na última vez, em {mes_nome(ex_br[-1][0])}, foram <strong>{brl_abrev(ex_br[-1][1])}</strong> para todos os municípios.'
                     + (f' O próximo sai em <strong>{data_br(prox1)}</strong>; o valor só é conhecido perto da data.' if prox1 and (prox1 - B.hoje).days <= 45 else "")
                     + ' Busque sua cidade para ver quanto ela recebeu em cada adicional.</p>' +
                     tabela(["Mês", "Todos os municípios"], [[mes_nome(k).capitalize(), brl_abrev(v)] for k, v in ex_br[::-1]], ["l", "r"]))
    ms = F["fechados"][-FPM_MESES_PAG:]
    g = grafico(B, "fpm-brasil", "FPM repassado a todos os municípios, mês a mês", F_FPM,
                svg_barras([F["br"][k] / 1e9 for k in ms], [mes_curtinho(k) for k in ms], "FPM repassado aos municípios do Brasil por mês, em R$ bilhões", unidade="R$ bilhões"),
                ["Mês", "FPM (R$)"], [(k, F["br"][k]) for k in ms], "FPM", casas=0, ultimo=f"{brl_abrev(br_u)} ({mes_curto(ult)})")
    nota = fpm_nota_lacunas(ms)
    if nota:   # dentro do quadro do gráfico, logo antes do fechamento
        i = g.rfind("</")
        g = g[:i] + nota + g[i:]
    top = F["fichas"][:30]
    linhas = [[f'<a href="{fpm_url(x["mun"][c])}">{esc(x["mun"][c]["nome"])}</a> ({x["mun"][c]["sigla"]})', brl_curto(F["mun"][c]["u"]),
               brl_curto(F["mun"][c]["t12"]), nf(F["mun"][c]["pc12"], 0) if F["mun"][c]["pc12"] else "–"] for c in top]
    rk = card(cab("Cidades que mais recebem", '<span class="src">valores em R$</span>') +
              tabela(["Cidade", mes_curto(ult), "12 meses", "Por hab."], linhas, ["l", "r", "r", "r"]))
    ufs = sorted({x["mun"][c]["uf2"] for c in F["fichas"]}, key=lambda u: x["uf"][u]["nome"])
    por_uf = []
    for u in ufs:
        cods = [c for c in F["fichas"] if x["mun"][c]["uf2"] == u][:8]
        por_uf.append(f'<p><strong>{esc(x["uf"][u]["nome"])}:</strong> ' + ", ".join(f'<a href="{fpm_url(x["mun"][c])}">{esc(x["mun"][c]["nome"])}</a>' for c in cods) + "</p>")
    est = card(cab("Por estado", '<span class="src">cidades com mais FPM</span>') + "".join(por_uf))
    corpo = f'{hero}{fpm_busca_html(B, "Busque sua cidade")}{colunas([g, cal])}{extra}{rk}{est}{card(FPM_TEXTO)}'
    desc = (f"FPM por município: {brl_abrev(br_u)} repassados às prefeituras em {mes_nome(ult)}. Busque sua cidade e veja os repasses mês a mês, "
            "por decêndio (dias 10, 20 e 30) e o calendário dos próximos créditos, com dados do Tesouro Nacional.")
    return pagina(B, FPM_URL, f"FPM por município: repasses de {mes_nome(ult)} e calendário", desc, corpo, "/municipios/",
                  [("/municipios/", "Municípios"), (None, "FPM")],
                  continuar=[("economia", "/municipios/", "PIB e contas da sua cidade", "População, PIB e de onde vem o dinheiro da prefeitura"),
                             ("oleo", "/royalties/", "Royalties de petróleo por cidade", "Quanto cada município recebe da produção de petróleo e gás")])


def fpm_csv(B: Base) -> None:
    F, x = B.fpm, B.mun
    linhas = []
    for c in sorted(F["fichas"]):
        m = x["mun"][c]
        for k in F["meses"]:
            d = F["mun"][c]["serie"].get(k)
            if d:
                linhas.append((c, m["nome"], m["sigla"], k, round(d[0], 2), round(d[1], 2), round(d[2], 2), round(d[3], 2)))
    B.csvs["fpm-municipios"] = {"titulo": "FPM por município e mês, por decêndio", "fonte": F_FPM, "ultimo": mes_curto(F["ult"]), "grupo": "FPM",
                                "cab": ["Código IBGE", "Município", "UF", "Mês", "1º decêndio (R$)", "2º decêndio (R$)", "3º decêndio (R$)", "Total do mês (R$)"],
                                "linhas": linhas}


DIVIDA_LIMITE, DIVIDA_ALERTA = 120.0, 108.0


def brl_sinal(v: float) -> str:
    return ("−" + brl_abrev(-v)) if v < 0 else brl_abrev(v)


def card_divida_mun(B: Base, m: dict) -> str:
    """Dívida da prefeitura (RGF, Anexo 2): dívida total, dívida líquida, % da receita corrente líquida e composição."""
    d = (B.divida or {}).get(m["cod"])
    if not d:
        return ""
    dc, dcl, pct, rcl = d["dc"], d["dcl"], d["pct"], d["rcl"]
    if dcl <= 0:
        situ = (f'Descontado o dinheiro em caixa, a dívida líquida é <strong>negativa ({brl_sinal(dcl)})</strong>: a prefeitura tem mais recursos '
                f'do que dívidas. O limite do Senado, de {nf(DIVIDA_LIMITE, 0)}% da receita corrente líquida, está longe.')
        chip = '<span class="chg up">● caixa maior que a dívida</span>'
    else:
        faixa = ("acima do limite do Senado" if pct > DIVIDA_LIMITE else "acima do limite de alerta da LRF" if pct > DIVIDA_ALERTA
                 else "dentro do limite")
        situ = (f'Descontado o dinheiro em caixa, a dívida líquida é de <strong>{brl_abrev(dcl)}</strong>, ou <strong>{nf(pct, 1)}%</strong> '
                f'da receita corrente líquida ({brl_abrev(rcl)} em 12 meses). O limite do Senado para municípios é {nf(DIVIDA_LIMITE, 0)}%, '
                f'com alerta em {nf(DIVIDA_ALERTA, 0)}%: a cidade está {faixa}.')
        k = "down" if pct > DIVIDA_ALERTA else "flat"
        chip = f'<span class="chg {k}">● limite: {nf(DIVIDA_LIMITE, 0)}%</span>'
    pct_txt = nf(pct, 1) + "%"   # negativa quando o caixa é maior que a dívida (o RGF publica assim)
    v_dcl, u_dcl = brl_partes(abs(dcl))
    hab = abs(dcl) / m["pop"]
    tiles = [tile("Dívida total", *brl_partes(dc), f'<span class="chg flat">● R$ {nf(dc / m["pop"], 0)} por habitante</span>', "r"),
             tile("Dívida líquida (menos o caixa)", ("−" if dcl < 0 else "") + v_dcl, u_dcl,
                  f'<span class="chg flat">● {"−" if dcl < 0 and round(hab) else ""}R$ {nf(hab, 0)} por habitante</span>', "k"),
             tile("Dívida líquida / receita", pct_txt, "da receita corrente líquida", chip, "b")]
    w = min(max(pct, 0), 150) / 150 * 100
    cor = "var(--down)" if pct > DIVIDA_ALERTA else "var(--eco)"
    barra = (f'<div class="divbar" role="img" aria-label="Dívida líquida em {pct_txt} da receita; limite de {nf(DIVIDA_LIMITE, 0)}%">'
             f'<span class="fill" style="width:{w:.1f}%;background:{cor}"></span><span class="lim" style="left:{DIVIDA_LIMITE / 150 * 100:.1f}%"></span>'
             f'<span class="alerta" style="left:{DIVIDA_ALERTA / 150 * 100:.1f}%"></span></div>'
             f'<div class="divbar-leg small"><span>0%</span><span>alerta {nf(DIVIDA_ALERTA, 0)}% · limite {nf(DIVIDA_LIMITE, 0)}%</span><span>150%</span></div>')
    comp = ""
    if d.get("comp"):
        tc = sum(d["comp"].values()) or 1
        linhas = sorted(d["comp"].items(), key=lambda kv: -kv[1])
        comp = ('<h3 class="sub">Do que é feita a dívida</h3>' +
                hbarras([(esc(n), v, brl_abrev(v), f"{nf(v / tc * 100, 0)}% da dívida total") for n, v in linhas]))
    antes = ""
    if d.get("dc_ant"):
        v = (dc / d["dc_ant"] - 1) * 100 if d["dc_ant"] > 0 else None
        antes = (f' No fim de {d["ano"] - 1}, a dívida total era de {brl_abrev(d["dc_ant"])}'
                 + (f' ({"alta" if v > 0 else "queda"} de {nf(abs(v), 1)}%)' if v is not None and abs(v) >= 0.05 else "") + ".")
    texto = (f'<p>A prefeitura de {esc(m["nome"])} devia <strong>{brl_abrev(dc)}</strong> ao fim do {esc(d["periodo"])}, somando empréstimos, '
             f'financiamentos, parcelamentos e precatórios vencidos.{antes} {situ}</p>')
    return card(cab(f"Dívida da prefeitura de {esc(m['nome'])}", f'<span class="src">{esc(d["periodo"])}</span>') + texto +
                f'<div class="tiles t3">{"".join(tiles)}</div>' + barra + comp +
                '<span class="src">Fonte: Tesouro Nacional, Siconfi (Relatório de Gestão Fiscal, Anexo 2), com os números informados pela prefeitura. '
                'A dívida consolidada não inclui as contas do dia a dia ainda não pagas (restos a pagar). '
                '<a href="/dados/municipios-divida.csv" download>Baixar CSV da dívida das cidades</a></span>')


def pg_mun(B: Base, m: dict) -> str:
    x = B.mun
    uf = x["uf"][m["uf2"]]
    nome = f'{m["nome"]} ({m["sigla"]})'
    lede = (f'{esc(m["nome"])} tem <strong>{nf(m["pop"], 0)} habitantes</strong> (estimativa do IBGE para {esc(x["pop_ano"])}) e um PIB de <strong>{brl_abrev(m["pib"])}</strong> em {esc(x["pib_ano"])}, '
            f'{"o maior" if m["pos_pib"] == 1 else "o " + str(m["pos_pib"]) + "º maior"} {uf_de(m["uf2"], esc(uf["nome"]))} entre {uf["n"]} municípios. O PIB per capita é de <strong>R$ {nf(m["pc"], 0)}</strong>.')
    c = m["contas"]
    if c:
        t = c["rec"]["total"]
        bl = _bloco_receita(c["rec"]["grupos"])
        fun0 = next(iter(c["des"]["funcoes"]))
        lede += (f' Em {c["ano"]}, a prefeitura arrecadou {brl_abrev(t)}, dos quais {nf(bl["transf"] / t * 100, 0)}% vieram de transferências de outros governos, '
                 f'e a área em que mais gastou foi {esc(fun0)}.')
    hero = card(f'<span class="eyebrow">Município · {esc(uf["nome"])}</span><h1>População e PIB de {esc(m["nome"])} ({m["sigla"]})</h1><p class="lede">{lede}</p>')
    pcv = (m["pc"] / x["br"]["pc"] - 1) * 100
    tiles = [tile("População", nf(m["pop"], 0), "habitantes", f'<span class="chg flat">● {m["pos_pop"]}º {uf_de(m["uf2"], esc(uf["nome"]))}</span>', "a"),
             tile(f'PIB de {x["pib_ano"]}', *brl_partes(m["pib"]), f'<span class="chg flat">● {m["pos_pib"]}º {uf_de(m["uf2"], esc(uf["nome"]))} · {m["pos_pib_br"]}º do Brasil</span>', "b"),
             tile("PIB per capita", nf(m["pc"], 0), "R$ por habitante", chg(pcv, 0, "%", " frente à média do Brasil"), "k")]
    if c:
        t, d = c["rec"]["total"], c["des"]["total"]
        pc = tiles.pop()  # PIB per capita vai para o fim: receita e despesa ficam lado a lado
        tiles.append(tile(f'Receita da prefeitura · {c["ano"]}', *brl_partes(t), f'<span class="chg flat">● R$ {nf(t / m["pop"], 0)} por habitante</span>', "g"))
        tiles.append(tile(f'Despesa da prefeitura · {c["ano"]}', *brl_partes(d), f'<span class="chg flat">● R$ {nf(d / m["pop"], 0)} por habitante</span>', "r"))
        tiles.append(pc)
    graf = []
    if m["set"]:
        graf.append(mun_setores_card(B, m))
    if c:
        graf += [mun_receita_card(B, m), mun_despesa_card(B, m)]
    comp = card(cab("Comparação") + mun_comparacao(B, m) +
                f'<span class="src">PIB per capita de {esc(x["pib_ano"])}' + (f', com a população de {esc(x["pop_pib_ano"])}' if x["pop_pib_ano"] else "") + f'; setores do PIB de {esc(x["set_ano"])}; para o Brasil e o estado, a soma dos municípios. {m["pos_pc"]}º maior PIB per capita {uf_de(m["uf2"], esc(uf["nome"]))} (entre {uf["n"]} municípios).</span>')
    dest = ""
    if c and c["rec"].get("destaques"):
        t = c["rec"]["total"]
        rows = [[esc(rot), brl_abrev(c["rec"]["destaques"][k]), nf(c["rec"]["destaques"][k] / t * 100, 1) + "%", f'R$ {nf(c["rec"]["destaques"][k] / m["pop"], 0)}']
                for k, rot in DESTAQUES_MUN if k in c["rec"]["destaques"]]
        if rows:
            dest = card(cab("Principais tributos e repasses", f'<span class="src">{c["ano"]}</span>') +
                        tabela(["Item", "Valor", "% da receita", "Por habitante"], rows, ["l", "r", "r", "r"]) +
                        '<span class="src">Valores informados pela prefeitura ao Tesouro; cada linha é uma parte da receita total, não uma soma completa.</span>')
    if not c:
        aviso = card('<h2>Contas da prefeitura</h2><p>A prefeitura ainda não tem as contas anuais utilizáveis no Tesouro Nacional, ou entregou fora do padrão. '
                     'Assim que houver dado, a ficha mostra de onde vem e para onde vai o dinheiro.</p>')
        dest = aviso
    rel = B.rel["card"](m, mun_url(m), m["cod"] in B.rel["pdf"], "ficha") if getattr(B, "rel", None) and m["cod"] in B.rel["cods"] else ""
    corpo = (f'{hero}<div class="tiles{" t5" if len(tiles) == 5 else ""}">{"".join(tiles)}</div>{rel}'
             f'{colunas(graf) if len(graf) > 1 else "".join(graf)}{radar_card(m, "ficha")}{comp}{dest}{card_divida_mun(B, m)}{card_fpm_mun(B, m)}{card_emp_mun(B, m)}{card_sal_mun(B, m)}{mun_busca_html(B, "Busque outra cidade")}{mun_mesmo_porte(B, m)}{mun_links_irmaos(B, m)}'
             + card(mun_texto(B) + f'<p class="small"><a href="/municipios/{uf["slug"]}/">Ver as cidades {uf_de(m["uf2"], esc(uf["nome"]))}</a> · <a href="/municipios/">Municípios do Brasil</a></p>'))
    desc = (f"A população de {nome} é de {nf(m['pop'], 0)} habitantes ({x['pop_ano']}) e o PIB é de {brl_abrev(m['pib'])} em {x['pib_ano']} (R$ {nf(m['pc'], 0)} per capita)"
            + (f", receita da prefeitura de {brl_abrev(c['rec']['total'])} e gastos por área" if c else "")
            + (f", dívida de {brl_abrev(B.divida[m['cod']]['dc'])}" if (B.divida or {}).get(m["cod"]) else "") + ". Dados oficiais do IBGE e do Tesouro Nacional.")
    cidade = []
    if m["links"].get("voo"):
        cidade.append(("voo", m["links"]["voo"], f"Voos de {m['nome']}", "Atrasos e cancelamentos no aeroporto da cidade"))
    if m["links"].get("comex"):
        cidade.append(("comex", m["links"]["comex"], f"O que {m['nome']} exporta e importa", "Produtos e países do comércio exterior da cidade"))
    if m["links"].get("oleo"):
        cidade.append(("oleo", m["links"]["oleo"], f"Royalties de petróleo em {m['nome']}", "Quanto a prefeitura recebe de royalties e participação especial"))
    # título no formato da busca ("população de Itumbiara", "PIB de Porto Alegre")
    return pagina(B, mun_url(m), f"População e PIB de {nome}: {nf(m['pop'], 0)} habitantes e PIB de {brl_abrev(m['pib'])}", desc, corpo, "/municipios/",
                  [("/municipios/", "Municípios"), (f"/municipios/{uf['slug']}/", uf["nome"]), (None, m["nome"])], continuar=cidade)


def pg_mun_uf(B: Base, a: dict) -> str:
    x = B.mun
    fichas = a["fichas"]
    lede = (f'{esc(a["nome"])} tem <strong>{nf(a["pop"], 0)} habitantes</strong> e um PIB de <strong>{brl_abrev(a["pib"])}</strong> em {esc(x["pib_ano"])}, '
            f'ou R$ {nf(a["pc"], 0)} por habitante. Veja as {len(fichas)} cidades com ficha, em ordem de PIB.')
    hero = card(f'<span class="eyebrow">Municípios · {esc(a["sigla"])}</span><h1>Cidades {uf_de(a["cod"], esc(a["nome"]))}: PIB, população e contas da prefeitura</h1><p class="lede">{lede}</p>')
    tiles = [tile("População", nf(a["pop"], 0), "habitantes", "", "a"), tile(f'PIB de {x["pib_ano"]}', *brl_partes(a["pib"]), "", "b"),
             tile("PIB per capita", nf(a["pc"], 0), "R$ por habitante", chg((a["pc"] / x["br"]["pc"] - 1) * 100, 0, "%", " frente à média do Brasil"), "k"),
             tile("Cidades com ficha", nf(len(fichas), 0), f'de {a["n"]} municípios', "", "g")]
    linhas = []
    for c in fichas:
        m = x["mun"][c]
        cc = m["contas"]
        linhas.append([f'<a href="{mun_url(m)}">{esc(m["nome"])}</a>', nf(m["pop"], 0), brl_abrev(m["pib"]), nf(m["pc"], 0),
                       (f'R$ {nf(cc["rec"]["total"] / m["pop"], 0)}' if cc else "–")])
    tab = card(cab(f'Cidades {uf_de(a["cod"], esc(a["nome"]))} com ficha', f'<span class="src">PIB de {esc(x["pib_ano"])}</span>') +
               tabela(["Cidade", "Habitantes", "PIB", "PIB per capita (R$)", "Receita da prefeitura por habitante"], linhas, ["l", "r", "r", "r", "r"]) +
               f'<span class="src">Em ordem de PIB. Fonte: {esc(x["fonte"])}.</span>')
    corpo = f'{hero}<div class="tiles">{"".join(tiles)}</div>{mun_busca_html(B, "Busque uma cidade")}{tab}{card(mun_texto(B) + "<p class=small><a href=/municipios/>Voltar aos municípios do Brasil</a></p>")}'
    return pagina(B, f"/municipios/{a['slug']}/", f"Cidades {uf_de(a['cod'], a['nome'])}: são {nf(a['n'], 0)} municípios, com PIB, população e contas",
                  f"{nf(a['pop'], 0)} habitantes e PIB de {brl_abrev(a['pib'])} {uf_de(a['cod'], a['nome'])}. Fichas de {len(fichas)} cidades com PIB, população e contas da prefeitura, com dados do IBGE e do Tesouro Nacional.",
                  corpo, "/municipios/", [("/municipios/", "Municípios"), (None, a["nome"])])


def pg_mun_hub(B: Base) -> str:
    x = B.mun
    br = x["br"]
    n_contas = sum(1 for c in x["fichas"] if x["mun"][c]["contas"])
    lede = (f'O Brasil tem {nf(br["n"], 0)} municípios, com <strong>{milh(br["pop"] / 1e6, 1)} de habitantes</strong> e um PIB de <strong>{brl_abrev(br["pib"])}</strong> em {esc(x["pib_ano"])}. '
            f'Aqui estão as fichas de {nf(len(x["fichas"]), 0)} cidades: quanto produzem, quantos habitantes têm, de onde vem o dinheiro da prefeitura e para onde ele vai.')
    hero = card(f'<span class="eyebrow">Municípios</span><h1>Municípios do Brasil: PIB, população e contas da prefeitura</h1><p class="lede">{lede}</p>')
    tiles = [tile("Cidades com ficha", nf(len(x["fichas"]), 0), "", "", "a"), tile("População do país", milh(br["pop"] / 1e6, 1), "", "", "g"),
             tile(f'PIB do Brasil · {x["pib_ano"]}', *brl_partes(br["pib"]), "", "b"), tile("Prefeituras com contas", nf(n_contas, 0), "cidades", "", "k")]
    top = sorted((x["mun"][c] for c in x["mun"]), key=lambda m: -m["pib"])[:15]
    t1 = card(cab("Os 15 maiores PIBs do país", f'<span class="src">{esc(x["pib_ano"])}</span>') +
              tabela(["#", "Município", "PIB", "Habitantes"], [[str(i), f'{_link_mun(m)} <span class="small">{m["sigla"]}</span>', brl_abrev(m["pib"]), nf(m["pop"], 0)] for i, m in enumerate(top, 1)], ["l", "l", "r", "r"]) +
              '<span class="src">O PIB soma o valor de tudo o que o município produz; cidades grandes e com indústria, porto ou petróleo lideram.</span>')
    pcs = sorted((x["mun"][c] for c in x["fichas"] if x["mun"][c]["pop"] >= 50_000), key=lambda m: -m["pc"])[:15]
    t2 = card(cab("Maior PIB per capita entre as cidades com 50 mil habitantes ou mais") +
              tabela(["#", "Município", "PIB per capita (R$)", "PIB"], [[str(i), f'{_link_mun(m)} <span class="small">{m["sigla"]}</span>', nf(m["pc"], 0), brl_abrev(m["pib"])] for i, m in enumerate(pcs, 1)], ["l", "l", "r", "r"]) +
              '<span class="src">PIB dividido pela população. Em cidades com um grande campo de petróleo ou uma fábrica, ele sobe sem refletir a renda das famílias.</span>')
    ufs = sorted(x["uf"].values(), key=lambda a: a["nome"])
    por_uf = card(cab("Cidades por estado") + '<ul class="list">' + "".join(
        f'<li><a href="/municipios/{a["slug"]}/"><span>{esc(a["nome"])}</span><span>{len(a["fichas"])} cidades</span></a></li>' for a in ufs if a["fichas"]) + "</ul>")
    corpo = f'{hero}<div class="tiles">{"".join(tiles)}</div>{mun_busca_html(B)}{colunas([t1, t2])}{por_uf}{card(mun_texto(B))}'
    return pagina(B, "/municipios/", f"Municípios do Brasil: PIB, população e contas das prefeituras ({len(x['fichas'])} cidades)",
                  f"PIB, PIB per capita, população, receitas e despesas das prefeituras de {len(x['fichas'])} cidades brasileiras, com dados oficiais do IBGE e do Tesouro Nacional.",
                  corpo, "/municipios/", [(None, "Municípios")])


def mun_csvs(B: Base):
    x = B.mun
    pib_linhas = []
    for c in sorted(x["mun"]):
        m = x["mun"][c]
        s = m["set"] or {}
        pib_linhas.append((c, m["nome"], m["sigla"], m["pop"], m["pib"], m["pc"], s.get("agro"), s.get("ind"), s.get("serv"), s.get("adm"), s.get("imp"), x["set_ano"] if s else None))
    B.csvs["municipios-pib"] = {"titulo": "PIB, PIB per capita e setores de todos os municípios", "fonte": "IBGE (PIB dos Municípios, SIDRA 5938; população, SIDRA 6579)",
                                "ultimo": f'PIB de {x["pib_ano"]}', "grupo": "Municípios",
                                "cab": ["Código IBGE", "Município", "UF", "População", "PIB (R$)", "PIB per capita (R$)", "Agropecuária (R$)", "Indústria (R$)",
                                        "Serviços, exceto administração pública (R$)", "Administração pública (R$)", "Impostos sobre produtos (R$)", "Ano dos setores"], "linhas": pib_linhas}
    ct = []
    for c in sorted(x["mun"]):
        m = x["mun"][c]
        cc = m["contas"]
        if not cc:
            continue
        for k, v in sorted(cc["rec"]["grupos"].items()):
            ct.append((c, m["nome"], m["sigla"], cc["ano"], "Receita", RECEITA_ROTULOS.get(k, k), v))
        for n, v in cc["des"]["funcoes"].items():
            ct.append((c, m["nome"], m["sigla"], cc["ano"], "Despesa", n, v))
    if ct:
        B.csvs["municipios-contas"] = {"titulo": "Receitas e despesas das prefeituras (cidades com ficha)", "fonte": "Tesouro Nacional, Siconfi (DCA, anexos I-C e I-E)",
                                       "ultimo": f'exercício de {x["contas_ano"]}', "grupo": "Municípios",
                                       "cab": ["Código IBGE", "Município", "UF", "Exercício", "Tipo", "Item", "Valor (R$)"], "linhas": ct}



# ------------------------------------------------------------------ resumos: da semana (Boletim Focus) e do mês (IPCA e companhia)
# O Focus sai toda segunda-feira e o IPCA uma vez por mês, então cada um tem o seu ritmo: um resumo por semana e um por mês.
# Cada resumo é guardado em data/resumos/ na primeira vez em que é gerado: o histórico cresce sozinho, semana a semana e mês a mês.
FOCUS_ESCALA = {"IPCA": 0.10, "Selic": 0.25, "PIB Total": 0.10, "Câmbio": 0.05}   # mudança que "conta como notícia", por indicador


def focus_frase(it: dict, verbo: str) -> str:
    ind, ano, v = it["indicador"], it["ano"], it["mediana"]
    if ind == "IPCA":
        return f"Mercado {verbo} a projeção de inflação para {ano}: {pct(v, 2)}"
    if ind == "Selic":
        return f"Mercado {verbo} a projeção da Selic para o fim de {ano}: {pct(v, 2)} ao ano"
    if ind == "PIB Total":
        return f"Mercado {verbo} a projeção de crescimento do PIB em {ano}: {pct(v, 2)}"
    return f"Mercado {verbo} a projeção do dólar para o fim de {ano}: R$ {nf(v, 2)}"


def focus_manchete(itens: list) -> str:
    cand = []
    for it in itens:
        if it["indicador"] in FOCUS_ESCALA and it.get("semana_anterior") is not None:
            d = it["mediana"] - it["semana_anterior"]
            cand.append((abs(d) / FOCUS_ESCALA[it["indicador"]], d, it))
    cand.sort(key=lambda c: -c[0])
    if cand and cand[0][0] >= 0.5:
        _, d, it = cand[0]
        return focus_frase(it, "eleva" if d > 0 else "reduz")
    ano = min((it["ano"] for it in itens), default=None)
    pri = {it["indicador"]: it for it in itens if it["ano"] == ano}
    partes = []
    if "IPCA" in pri:
        partes.append(f"inflação em {pct(pri['IPCA']['mediana'], 2)}")
    if "Selic" in pri:
        partes.append(f"Selic em {pct(pri['Selic']['mediana'], 2)}")
    return f"Mercado mantém as projeções para {ano}: " + " e ".join(partes) if partes else "Mercado mantém as projeções da semana"


def resumo_semana(B: Base) -> dict | None:
    f = B.focus
    if not f or not f.get("itens") or not f.get("data"):
        return None
    itens = [it for it in f["itens"] if it["indicador"] in FOCUS_PRINCIPAL]
    if not itens:
        return None
    dia = dt.date.fromisoformat(f["data"])
    manchete = focus_manchete(itens)
    linhas = []
    for ind, (rot, fm) in FOCUS_PRINCIPAL.items():
        for it in sorted((i for i in itens if i["indicador"] == ind), key=lambda i: i["ano"]):
            ant = it.get("semana_anterior")
            linhas.append([f'{esc(rot)} em {it["ano"]}', fm(it["mediana"]), fm(ant) if ant is not None else "–",
                           chg(it["mediana"] - ant, 2, "") if ant is not None else "–"])
    tab = tabela(["Projeção para o ano", "Esta semana", "Semana anterior", "Mudança"], linhas, ["l", "r", "r", "r"])
    ctx = [f"A meta da Selic está em <strong>{pct(B.selic, 2)} ao ano</strong>, em vigor desde {data_br(B.selic_desde)}."]
    p = B.proxima()
    if p:
        ctx.append(f"A próxima reunião do Copom é em <strong>{periodo_reuniao(p['ini'], p['fim'])}</strong>.")
    ctx.append(f"O IPCA acumulou <strong>{pct(B.ipca_12[B.ref], 2)}</strong> em 12 meses até {mes_nome(B.ref)}.")
    quando = data_br(dia)
    post = "\n".join([f"Boletim Focus de {quando}", "", manchete + ".", ""] +
                     [f"{FOCUS_PRINCIPAL[it['indicador']][0]} {it['ano']}: {FOCUS_PRINCIPAL[it['indicador']][1](it['mediana'])}"
                      for it in sorted(itens, key=lambda i: (list(FOCUS_PRINCIPAL).index(i["indicador"]), i["ano"])) if it["ano"] == min(i["ano"] for i in itens)] +
                     ["", "Todas as projeções, com a mudança desde a semana passada:", f"{BASE}/resumo/semana/{f['data']}/", "", "#focus #economia #selic #ipca"])
    corpo = (card(f'<span class="eyebrow">Resumo da semana · Boletim Focus de {quando}</span><h1>{esc(manchete)}</h1>'
                  f'<p class="lede">Toda segunda-feira o Banco Central publica a mediana das projeções de mais de cem instituições do mercado. '
                  f'Abaixo, o que mudou desde o boletim anterior.</p>') +
             card(cab("O que o mercado espera") + tab +
                  f'<span class="src">Mediana das projeções, Boletim Focus de {quando}. Fonte: Banco Central do Brasil.</span>') +
             card(cab("E a economia hoje") + "<ul class=\"destaques\">" + "".join(f"<li>{x}</li>" for x in ctx) + "</ul>") +
             resumo_compartilhar(post, montar_x(f"{BASE}/resumo/semana/{f['data']}/", f"Boletim Focus de {quando}: {manchete}.", [], ""),
                                 (f"economia-em-numeros-focus-{f['data']}.png", f"Boletim Focus de {quando}: projeções do mercado para Selic, IPCA, PIB e dólar")))
    return {"tipo": "semana", "chave": f["data"], "titulo": manchete, "rotulo": f"Boletim Focus de {quando}", "gerado_em": B.d["gerado_em"],
            "descricao": f"Boletim Focus de {quando}: {manchete}. O que o mercado espera para Selic, inflação, PIB e dólar, e o que mudou na semana.",
            "corpo": corpo}


LIMITE_X = 280       # caracteres do post no X
PESO_LINK_X = 23     # o X conta qualquer link como 23 caracteres
MIN_EXTREMO = 6      # "a maior/menor em N meses" só aparece quando N chega a isso
MIN_JANELA = 12      # recorde desde o início da série só vale com pelo menos um ano de histórico
META_IPCA, TOLERANCIA_IPCA = 3.0, 1.5   # meta de inflação do CMN e a tolerância para mais e para menos, em p.p.


def _extremo(valores: list, idx: int):
    """Diz se o valor de `idx` é o maior ou o menor em N meses: {'tipo', 'n', 'janela'} ou None.
    N é quantos meses para trás ele se sustenta como o mais alto (ou o mais baixo); se nenhum mês da série o supera,
    N é o tamanho da série ('janela': True)."""
    v = valores[idx]
    if v is None:
        return None
    melhor = None
    for tipo, bate in (("maior", lambda x: x >= v), ("menor", lambda x: x <= v)):
        j = next((k for k in range(idx - 1, -1, -1) if valores[k] is not None and bate(valores[k])), None)
        if j is None:
            n, janela = idx + 1, True
            if n < MIN_JANELA:
                continue
        else:
            n, janela = idx - j, False
            if n < MIN_EXTREMO:
                continue
        if melhor is None or n > melhor["n"]:
            melhor = {"tipo": tipo, "n": n, "janela": janela}
    return melhor


def _mes_antes(p: str, n: int) -> str:
    k = int(p[:4]) * 12 + int(p[5:]) - 1 - n
    return f"{k // 12}-{k % 12 + 1:02d}"


def montar_x(url: str, cabeca: str, extras: list[str], tags: str) -> str:
    """Post curto para o X: cabe em 280 caracteres (o link conta 23). Tira os extras, do último para o primeiro, e por fim as hashtags."""
    for n in range(len(extras), -1, -1):
        for com_tags in (True, False):
            texto = " ".join([cabeca] + extras[:n]) + f"\n\n{url}" + (f"\n{tags}" if com_tags and tags else "")
            if len(texto.replace(url, "x" * PESO_LINK_X)) <= LIMITE_X:
                return texto
    return f"{cabeca}\n\n{url}"


def resumo_compartilhar(post: str, post_x: str = "", img: tuple[str, str] | None = None) -> str:
    """Bloco recolhido com a imagem do resumo (img = (nome do arquivo para baixar, texto alternativo)) e os textos prontos:
    o do X (curto) e o do LinkedIn, WhatsApp ou e-mail (maior). Sem card.png, a página tira a imagem (sem_imagem)."""
    x = (f'<h3>Para o X</h3><textarea id="post-x" class="fam-post" readonly rows="6">{esc(post_x)}</textarea>'
         '<div><button type="button" class="fam-btn" data-copiar="post-x"><span>Copiar texto do X</span></button> '
         '<span class="small" data-copiar-msg aria-live="polite"></span></div>') if post_x else ""
    return card('<details class="compartilhe"><summary><h2>Compartilhe este resumo</h2></summary>'
                f'<p class="small">{TEXTO_COMPARTILHE}</p>' + (bloco_imagem(*img) if img else "") +
                f'{x}<h3>Para o LinkedIn</h3>'
                f'<textarea id="post" class="fam-post" readonly rows="12">{esc(post)}</textarea>'
                '<div><button type="button" class="fam-btn" data-copiar="post"><span>Copiar texto do LinkedIn</span></button> '
                '<span class="small" data-copiar-msg aria-live="polite"></span></div></details>')


def _pp(dif: float) -> str:
    return sinal(dif, 2) + " p.p."


def resumo_ipca_dados(B: Base) -> dict | None:
    try:
        ref = B.ref
        meses = sorted(B.ipca_12)
        ant = meses[-2]
        d = {"ref": ref, "ant": ant, "ano": _mes_antes(ref, 12), "im": B.ipca_m[ref], "im0": B.ipca_m[ant], "i12": B.ipca_12[ref],
             "i12_0": B.ipca_12[ant]}
    except (KeyError, IndexError):
        return None
    d["i12_ano"] = B.ipca_12.get(d["ano"])
    d["ext12"] = _extremo([B.ipca_12[m] for m in meses], len(meses) - 1)
    mm = sorted(B.ipca_m)
    d["extm"] = _extremo([B.ipca_m[m] for m in mm], len(mm) - 1) if mm and mm[-1] == ref else None
    d["desde"] = meses[0]
    c = B.comp
    d["comp"] = c if c and c.get("mes") == ref else None
    return d


def resumo_ipca_abertura(B: Base, d: dict) -> str:
    """Parágrafo de abertura: IPCA do mês, comparação com o mês anterior, IPCA em 12 meses (e sua mudança), meta e recorde."""
    mes, ref_ant = mes_nome(d["ref"]), mes_nome(d["ant"])
    cmp_m = "acima do" if d["im"] > d["im0"] + 0.004 else "abaixo do" if d["im"] < d["im0"] - 0.004 else "igual ao"
    txt = f"O IPCA de {mes} foi de {pct(d['im'])}, {cmp_m} {pct(d['im0'])} de {ref_ant}."
    dif = d["i12"] - d["i12_0"]
    sentido = "alta" if dif > 0.004 else "queda" if dif < -0.004 else "estabilidade"
    txt += f" Em 12 meses, a inflação está em {pct(d['i12'])}, {sentido}"
    txt += f" de {nf(abs(dif), 2)} p.p. frente a {ref_ant}" if sentido != "estabilidade" else f" frente a {ref_ant}"
    if d.get("i12_ano") is not None:
        txt += f" ({pct(d['i12_ano'])} um ano antes)"
    txt += "."
    e = d.get("ext12")
    if e:
        txt += (f" É o {'maior' if e['tipo'] == 'maior' else 'menor'} acumulado em 12 meses "
                + (f"da série, que começa em {mes_nome(d['desde'])}." if e["janela"] else f"em {e['n']} meses."))
    return txt


def resumo_ipca_pressao(d: dict) -> tuple[list, list]:
    """Os 5 itens que mais pressionaram e os 5 que mais seguraram o IPCA do mês (pelo impacto em p.p.)."""
    c = d.get("comp")
    if not c or not c.get("subs"):
        return [], []
    subs = [s for s in c["subs"] if s["imp"]]
    return ([s for s in sorted(subs, key=lambda s: -s["imp"]) if s["imp"] > 0][:5],
            [s for s in sorted(subs, key=lambda s: s["imp"]) if s["imp"] < 0][:5])


def resumo_ipca_grupos(d: dict) -> list[dict]:
    """2 ou 3 grupos em destaque: o que mais pressionou, o que mais aliviou e o de maior alta em 12 meses."""
    c = d.get("comp")
    if not c:
        return []
    g = [{"nome": x["nome"], "v": x["v"][-1], "imp": x["imp"][-1], "w": x["w"][-1], "acum12": x.get("acum12")} for x in c["grupos"]]
    out, vistos = [], set()

    def add(x, nota):
        if x["nome"] in vistos:
            return
        vistos.add(x["nome"])
        a12 = f" e {pct_sinal(x['acum12'], 2)} em 12 meses" if x["acum12"] is not None else ""
        impacto = f", com impacto de {_pp(x['imp'])} no IPCA" if abs(x["imp"]) >= 0.005 else ""
        out.append({"nome": x["nome"], "texto": f"{x['nome']}: {pct_sinal(x['v'], 2)} no mês{a12}{impacto} (peso de {nf(x['w'], 1)}%); {nota}."})
    top, baixo = max(g, key=lambda x: x["imp"]), min(g, key=lambda x: x["imp"])
    if top["imp"] > 0:
        add(top, "maior pressão do mês")
    if baixo["imp"] < 0:
        add(baixo, "maior alívio do mês")
    com12 = [x for x in g if x["acum12"] is not None]
    if com12:
        add(max(com12, key=lambda x: x["acum12"]), "maior alta em 12 meses entre os grupos")
    return out[:3]


def resumo_ipca_insight(B: Base, d: dict) -> str:
    """Uma ou duas frases sobre o que explica o mês, pela primeira regra que se aplica."""
    achados = []
    c = d.get("comp")
    if c and d["im"] > 0:
        g = max(c["grupos"], key=lambda x: x["imp"][-1])
        imp = g["imp"][-1]
        if imp > 0:
            if imp / d["im"] > 1:
                achados.append(f"{g['nome']} pressionou o índice em {_pp(imp)}, mais do que o IPCA do mês ({pct(d['im'])}), "
                               "compensado por quedas em outros grupos.")
            elif imp / d["im"] >= 0.5:
                achados.append(f"{g['nome']} respondeu por {nf(imp / d['im'] * 100, 0)}% do IPCA do mês ({_pp(imp)} de {pct(d['im'])}).")
    i12 = d["i12"]
    teto, piso = META_IPCA + TOLERANCIA_IPCA, META_IPCA - TOLERANCIA_IPCA
    if i12 > teto:
        achados.append(f"Com {pct(i12)}, o IPCA em 12 meses está acima do teto da meta ({pct(teto)}).")
    elif i12 < piso:
        achados.append(f"Com {pct(i12)}, o IPCA em 12 meses está abaixo do piso da meta ({pct(piso)}).")
    else:
        achados.append(f"Com {pct(i12)}, o IPCA em 12 meses está dentro do intervalo da meta ({pct(piso)} a {pct(teto)}; centro em {pct(META_IPCA)}).")
    try:
        real = ((1 + B.selic / 100) / (1 + i12 / 100) - 1) * 100
        achados.append(f"Com a Selic em {pct(B.selic)} ao ano, o juro real ex-post é de {pct(real)}.")
    except (TypeError, ZeroDivisionError):
        pass
    return " ".join(achados[:2])


def resumo_ipca_post(B: Base, d: dict, manchete: str, altas: list, baixas: list, grupos: list, insight: str, url: str) -> str:
    l = [f"Inflação em {mes_nome(d['ref'])}", "", resumo_ipca_abertura(B, d), ""]
    if altas:
        l.append("O que mais pressionou: " + "; ".join(f"{s['nome'].lower()} ({pct_sinal(s['v'], 1)}, {_pp(s['imp'])})" for s in altas[:3]) + ".")
    if baixas:
        l.append("O que mais ajudou a segurar: " + "; ".join(f"{s['nome'].lower()} ({pct_sinal(s['v'], 1)}, {_pp(s['imp'])})" for s in baixas[:3]) + ".")
    if altas or baixas:
        l.append("")
    if grupos:
        l.append("Grupos em destaque:")
        l += [f"• {g['texto']}" for g in grupos]
        l.append("")
    if insight:
        l += [insight, ""]
    l += ["Números completos, com fonte e data:", url, "", "#ipca #inflacao #selic #economia", "Fonte: IBGE e Banco Central, organizados pelo Economia em Números."]
    return "\n".join(l)


def resumo_mes(B: Base) -> dict | None:
    d = resumo_ipca_dados(B)
    if not d:
        return None
    ref, mes = d["ref"], MESES[int(d["ref"][5:]) - 1]
    im, im0, i12 = d["im"], d["im0"], d["i12"]
    manchete = f"Inflação de {mes}: IPCA de {pct(im, 2)} no mês e {pct(i12, 2)} em 12 meses"
    url = f"{BASE}/resumo/mes/{ref}/"
    altas, baixas = resumo_ipca_pressao(d)
    grupos, insight = resumo_ipca_grupos(d), resumo_ipca_insight(B, d)
    abertura = resumo_ipca_abertura(B, d)
    contexto = [f"<b>Juros:</b> a meta da Selic está em {pct(B.selic, 2)} ao ano, em vigor desde {data_br(B.selic_desde)}."]
    if B.tem_emprego:
        try:
            m = B.des["movel"][-1]
            txt = f"<b>Emprego:</b> a desocupação está em {pct(m[2], 1)} no trimestre {rot_movel(m[0])}."
            cg = B.caged_serie()
            if cg:
                txt += f" O Caged registrou saldo de {saldo_txt(cg[-1][1])} vagas formais em {mes_nome(cg[-1][0])}."
            contexto.append(txt)
        except (IndexError, KeyError, TypeError):
            pass
    tiles = [tile("IPCA em 12 meses", nf(i12, 2), "%", chg(i12 - d["i12_0"], 2, " p.p.", " no mês"), "b", "/inflacao/"),
             tile(f"IPCA em {mes}", nf(im, 2), "%", chg(im - im0, 2, " p.p.", " vs. mês anterior"), "k", "/inflacao/"),
             tile("Meta da Selic", nf(B.selic, 2), "% ao ano", "", "a", "/juros/")]

    def tab(lista):
        linhas = [[f'{esc(s["nome"])}<br><span class="small">{esc(s["grupo"])}</span>', pct_sinal(s["v"], 2), _pp(s["imp"])] for s in lista]
        return tabela(["Item", "Variação no mês", "Impacto no IPCA"], linhas, ["l", "r", "r"])
    tabelas = ""
    if altas or baixas:
        tabelas = ('<div class="cols">'
                   + card(cab("Maiores altas") + '<p class="small">Itens que mais pressionaram o IPCA do mês</p>' + (tab(altas) if altas else '<p class="small">Nenhum item pressionou o índice neste mês.</p>'))
                   + card(cab("Maiores quedas") + '<p class="small">Itens que mais seguraram o IPCA do mês</p>' + (tab(baixas) if baixas else '<p class="small">Nenhum item segurou o índice neste mês.</p>'))
                   + '</div>')
    destaque = (card(cab("Grupos em destaque") + '<p class="small">Os movimentos mais relevantes entre os nove grupos do IPCA</p><ul class="destaques">'
                     + "".join(f"<li>{esc(g['texto'])}</li>" for g in grupos) + "</ul>") if grupos else "")
    ins = card(cab("Em resumo") + f"<p>{esc(insight)}</p>") if insight else ""
    links = [("/inflacao/", "Inflação: séries e composição"), ("/juros/", "Juros e Copom"), ("/calculadora/", "Calculadora de correção"), ("/resumo/", "Todos os resumos")]
    if B.tem_emprego:
        links.insert(2, ("/emprego/", "Emprego"))
    mais = card(cab("Para ir além") + '<ul class="links-resumo">' + "".join(f'<li><a href="{h}">{esc(t)}</a></li>' for h, t in links) + "</ul>")
    post = resumo_ipca_post(B, d, manchete, altas, baixas, grupos, insight, url)
    ext = d.get("ext12")
    extra = []
    if ext:
        extra.append(f"Acumulado em 12 meses: o {'maior' if ext['tipo'] == 'maior' else 'menor'} em {ext['n']} meses.")
    if altas:
        extra.append(f"Maior pressão: {altas[0]['nome'].lower()} ({pct_sinal(altas[0]['v'], 1)}).")
    post_x = montar_x(url, f"Inflação em {mes_nome(ref)}: IPCA de {pct(im)} no mês e {pct(i12)} em 12 meses.", extra, "")  # X sem hashtags
    corpo = (card(f'<span class="eyebrow">Resumo do mês · {mes_nome(ref)}</span><h1>{esc(manchete)}</h1><p class="lede">{esc(abertura)}</p>') +
             f'<div class="tiles">{"".join(tiles)}</div>' + tabelas + destaque + ins +
             card(cab("E a economia hoje") + '<ul class="destaques">' + "".join(f"<li>{x}</li>" for x in contexto) + "</ul>") +
             mais + resumo_compartilhar(post, post_x, (f"economia-em-numeros-ipca-{ref}.png", f"IPCA de {mes_nome(ref)}: {pct(im, 2)} no mês e {pct(i12, 2)} em 12 meses")))
    return {"tipo": "mes", "chave": ref, "titulo": manchete, "rotulo": cap_mes(ref), "gerado_em": B.d["gerado_em"],
            "descricao": f"{cap_mes(ref)}: IPCA de {pct(im, 2)} no mês e {pct(i12, 2)} em 12 meses. Maiores altas e quedas, grupos em destaque, juros e emprego, com fonte oficial.",
            "corpo": corpo}


def cap_mes(p: str) -> str:
    s = mes_nome(p)
    return s[:1].upper() + s[1:]


def _curto(p: str) -> str:
    return f"{MES_CURTO[int(p[5:]) - 1]}/{p[2:4]}"


def card_resumo(B: Base, snap: dict, destino: Path) -> bool:
    """Imagem do resumo, guardada ao lado do JSON em data/resumos/ (mesmo desenho dos outros portais da família).
    Mês: IPCA no mês, em 12 meses e Selic, com as barras do IPCA mensal. Semana: as projeções do Focus para o ano."""
    cor = PORTAIS["economia"][2]
    if snap["tipo"] == "mes":
        d = resumo_ipca_dados(B)
        if not d or d["ref"] != snap["chave"]:
            return False
        ref, ant = d["ref"], _curto(d["ant"])

        def var(v, v0):
            dif = round(v - v0, 2)
            return (f"{seta(dif)} {nf(abs(dif), 2)} p.p. sobre {ant}", None if dif == 0 else dif < 0)   # inflação caindo é boa notícia
        meses = [m for m in sorted(B.ipca_m) if m <= ref][-13:]
        barras = [(MES_CURTO[int(m[5:]) - 1], [B.ipca_m[m]]) for m in meses]
        return gera_card(destino, "Economia em Números", cor, f"Inflação (IPCA) · {mes_nome(ref)}",
                         [("IPCA no mês", pct(d["im"], 2), *var(d["im"], d["im0"])),
                          ("IPCA em 12 meses", pct(d["i12"], 2), *var(d["i12"], d["i12_0"])),
                          ("Meta da Selic (ao ano)", pct(B.selic, 2), f"desde {data_br(B.selic_desde)}", None)],
                         barras, None, f"IPCA no mês (%), mês a mês · Fonte: IBGE · {DOMINIO}/resumo/mes/{ref}/",
                         [nf(v[0], 2) for _, v in barras])
    f = B.focus or {}
    itens = [it for it in f.get("itens", []) if it["indicador"] in FOCUS_PRINCIPAL]
    if not itens or f.get("data") != snap["chave"]:
        return False
    ano = min(it["ano"] for it in itens)
    rotulo = {"Selic": f"Selic no fim de {ano}", "IPCA": f"IPCA em {ano}", "PIB Total": f"PIB em {ano}", "Câmbio": f"Dólar no fim de {ano}"}
    nums = []
    for ind, (_, fm) in FOCUS_PRINCIPAL.items():
        it = next((i for i in itens if i["indicador"] == ind and i["ano"] == ano), None)
        if not it:
            continue
        cambio = ind == "Câmbio"
        val = f"R$ {nf(it['mediana'], 2)}" if cambio else fm(it["mediana"])
        var = ""
        if it.get("semana_anterior") is not None:
            dif = round(it["mediana"] - it["semana_anterior"], 2)
            var = ("igual à semana anterior" if dif == 0 else
                   f"{seta(dif)} {'R$ ' if cambio else ''}{nf(abs(dif), 2)}{'' if cambio else ' p.p.'} na semana")
        nums.append((rotulo.get(ind, ind), val, var, None))
    dia = dt.date.fromisoformat(f["data"])
    return gera_card(destino, "Economia em Números", cor, f"Boletim Focus · {data_br(dia)}", nums, None, None,
                     f"Mediana das projeções do mercado · Fonte: Banco Central · {DOMINIO}/resumo/semana/{f['data']}/")


def resumo_png(B: Base, s: dict) -> Path:
    return B.resumos_pasta / f"{s['tipo']}-{s['chave']}.png"


def resumos_preparar(B: Base, pasta: Path) -> None:
    """Gera o resumo da semana e o do mês, guarda os de cada período em data/resumos/ (texto e imagem) e carrega o histórico."""
    pasta.mkdir(parents=True, exist_ok=True)
    B.resumos_pasta = pasta
    for snap in (resumo_semana(B), resumo_mes(B)):
        if snap:
            arq = pasta / f"{snap['tipo']}-{snap['chave']}.json"
            if arq.exists():   # mantém a data da primeira publicação
                snap["gerado_em"] = json.loads(arq.read_text(encoding="utf-8")).get("gerado_em", snap["gerado_em"])
            arq.write_text(json.dumps(snap, ensure_ascii=False, indent=0), encoding="utf-8")
            try:
                card_resumo(B, snap, resumo_png(B, snap))
            except Exception as e:  # noqa: BLE001 - sem a imagem, o resumo sai igual
                print(f"AVISO: imagem do resumo {snap['tipo']}-{snap['chave']} não gerada ({type(e).__name__}: {e}).")
    B.resumos_pub = {"semana": [], "mes": []}
    for tipo in B.resumos_pub:
        B.resumos_pub[tipo] = sorted((json.loads(f.read_text(encoding="utf-8")) for f in pasta.glob(f"{tipo}-*.json")), key=lambda s: s["chave"], reverse=True)


def resumo_url(s: dict) -> str:
    return f"/resumo/{s['tipo']}/{s['chave']}/"


def pg_resumo(B: Base, s: dict) -> str:
    cam = resumo_url(s)
    img = BASE + cam + "card.png" if resumo_png(B, s).exists() else None
    ld = '<script type="application/ld+json">' + json.dumps({"@context": "https://schema.org", "@type": "Article", "headline": s["titulo"], "inLanguage": "pt-BR",
                                                            "datePublished": s["gerado_em"], "author": {"@type": "Organization", "name": "Economia em Números", "url": BASE + "/"},
                                                            "mainEntityOfPage": BASE + cam, **({"image": img} if img else {})},
                                                           ensure_ascii=False) + "</script>"
    html_ = pagina(B, cam, f"{s['titulo']} | Economia em Números", s["descricao"], s["corpo"] if img else sem_imagem(s["corpo"]), "/resumo/",
                   migalhas=[("/resumo/", "Resumos"), (None, s["rotulo"])], imagem=img)
    return html_.replace("</head>", ld + "\n</head>", 1)


def pg_resumos(B: Base) -> str:
    def lista(tipo, vazio):
        itens = "".join(f'<li><a href="{resumo_url(s)}"><b>{esc(s["rotulo"])}</b><span>{esc(s["titulo"])}</span></a></li>' for s in B.resumos_pub[tipo])
        return f'<ul class="lista-resumos">{itens}</ul>' if itens else f'<p class="small">{vazio}</p>'
    corpo = (card('<span class="eyebrow">Resumos</span><h1>Economia da semana e do mês, em uma manchete</h1>'
                  '<p class="lede">Toda segunda-feira, o que o mercado espera para juros, inflação, PIB e dólar (Boletim Focus). '
                  'Todo mês, o que o IPCA mostrou e o que mais pesou. O histórico começa em novembro de 2026 e cresce a cada semana.</p>') +
             f'<div class="cols">{card(cab("Resumo da semana") + lista("semana", "O primeiro resumo sai na próxima segunda-feira."))}'
             f'{card(cab("Resumo do mês") + lista("mes", "O primeiro resumo sai com o próximo IPCA."))}</div>')
    return pagina(B, "/resumo/", "Resumos da economia: semana e mês | Economia em Números",
                  "Resumo semanal do Boletim Focus e resumo mensal do IPCA, com manchete, o que mudou e a fonte oficial.", corpo, "/resumo/",
                  migalhas=[(None, "Resumos")])


def resumos_home(B: Base) -> str:
    cards = []
    for tipo, rot in (("semana", "Resumo da semana"), ("mes", "Resumo do mês")):
        if B.resumos_pub.get(tipo):
            s = B.resumos_pub[tipo][0]
            cards.append(card(f'<span class="eyebrow">{rot} · {esc(s["rotulo"])}</span><h2>{esc(s["titulo"])}</h2>'
                              f'<p><a href="{resumo_url(s)}">Ler o resumo →</a></p>'))
    return f'<div class="cols">{"".join(cards)}</div>' if cards else ""


LLMS_TXT = '# Economia em Números\n\n> Indicadores da economia brasileira (juros, inflação, emprego, atividade, câmbio, contas públicas, crédito) e dados por município, como Bolsa Família e PIB, em páginas simples e atualizadas a partir de fontes oficiais.\n\nCada indicador tem página própria com valor mais recente, variação, série histórica e link para a fonte oficial. As páginas de município juntam população, PIB, contas da prefeitura, emprego formal e Bolsa Família.\n\n## Principais páginas\n- [Resumo](__BASE__/resumo/): os principais números da economia hoje\n- [Sumário](__BASE__/sumario/): o que tem em cada aba do site, por assunto\n- [Juros e Selic](__BASE__/juros/): meta da Selic, decisões e atas do Copom, expectativas do Boletim Focus\n- [Histórico do Boletim Focus](__BASE__/juros/focus/): como as projeções do mercado para IPCA, Selic, PIB e dólar mudaram semana a semana\n- [Inflação](__BASE__/inflacao/): IPCA do Brasil, por região e por grupo e item\n- [Emprego](__BASE__/emprego/): desocupação (PNAD) e vagas formais (Novo Caged)\n- [Cidades que mais criaram empregos](__BASE__/emprego/cidades/): saldo de vagas com carteira em 12 meses em cada município, por estado e setor (Novo Caged)\n- [Salário por profissão](__BASE__/salarios/): salário de contratação de cada profissão no Brasil, por estado e cidade (Novo Caged)\n- [Atividade](__BASE__/atividade/): PIB e IBC-Br\n- [Indústria e varejo](__BASE__/industria-e-varejo/): produção industrial e vendas no varejo\n- [Câmbio](__BASE__/cambio/): dólar\n- [Crédito](__BASE__/credito/): crédito e inadimplência das famílias\n- [Contas públicas](__BASE__/contas-publicas/)\n- [Setor externo](__BASE__/setor-externo/)\n- [Bolsa Família por município](__BASE__/bolsa-familia/): famílias e valor pago em cada município\n- [Municípios](__BASE__/municipios/): PIB, população, contas e dívida das prefeituras\n- [Calculadora](__BASE__/calculadora/): correção de valores por indicadores\n- [Reajuste de aluguel](__BASE__/calculadora/reajuste-de-aluguel/): IGP-M, IPCA, INPC e IGP-DI acumulados em 12 meses para cada mês de aniversário do contrato\n- [Dados abertos](__BASE__/dados/): tabelas para baixar\n- [Como funciona](__BASE__/sobre/): fonte de cada série\n\n## Fontes\n- IBGE (SIDRA), Banco Central (SGS, Focus, Copom), Ministério do Trabalho e Emprego (Novo Caged), MDS e CGU (Bolsa Família) e Tesouro Nacional (Siconfi).\n- A lista completa de séries e tabelas está em __BASE__/sobre/.\n\n## Como citar\n- Cite o nome do portal e o link da página usada. Os dados são públicos e os links levam à fonte oficial.\n- Cada página mostra o período dos dados. Informe o período ao usar um número.\n- O portal é independente e não tem ligação com governo, empresas ou instituições financeiras.\n\n## Família em Números\nPortais independentes de dados públicos do Brasil: Óleo em Números (https://oleoemnumeros.com.br), Comex em Números (https://comexemnumeros.com.br), Voo em Números (https://vooemnumeros.com.br), Economia em Números (https://economiaemnumeros.com.br), Imóveis em Números (https://imoveisemnumeros.com.br) e Investimento em Números (https://investimentoemnumeros.com.br).\n\n## Contato\n- Erros, sugestões e pedidos de dados: __BASE__/contato/\n'


# ---------------------------------------------------------------- Juros dos bancos (Banco Central, taxaJuros v2)

JUROS_NOMES_BANCO = {
    "BCO DO BRASIL S.A.": "Banco do Brasil", "CAIXA ECONOMICA FEDERAL": "Caixa", "BCO BRADESCO S.A.": "Bradesco", "ITAÚ UNIBANCO S.A.": "Itaú",
    "BCO SANTANDER (BRASIL) S.A.": "Santander", "NU FINANCEIRA S.A. CFI": "Nubank", "BANCO INTER": "Inter", "BCO C6 S.A.": "C6 Bank",
    "BCO C6 CONSIG": "C6 Consig", "PICPAY BANK - BANCO MÚLTIPLO S.A": "PicPay", "MERCADO CRÉDITO SCFI S.A.": "Mercado Pago",
    "BANCO PAN": "Banco Pan", "PAN FINAN": "Pan Financeira", "BCO BMG S.A.": "BMG", "BCO DO ESTADO DO RS S.A.": "Banrisul",
    "BCO DO NORDESTE DO BRASIL S.A.": "Banco do Nordeste", "BCO DA AMAZONIA S.A.": "Banco da Amazônia", "BRB - BCO DE BRASILIA S.A.": "BRB",
    "BCO DO EST. DE SE S.A.": "Banese", "BCO DO EST. DO PA S.A.": "Banpará", "BCO BANESTES S.A.": "Banestes", "BANCO SICOOB S.A.": "Sicoob",
    "BANCO COOPERATIVO SICREDI": "Sicredi", "BANCO BTG PACTUAL S.A.": "BTG Pactual", "BCO XP S.A.": "XP", "BCO SAFRA S.A.": "Safra",
    "BCO DAYCOVAL S.A": "Daycoval", "BCO AGIBANK S.A.": "Agibank", "BANCO ORIGINAL": "Original", "BANCO DIGIO": "Digio", "BCO BV S.A.": "BV",
    "BCO VOTORANTIM S.A.": "Banco Votorantim", "BCO CREFISA S.A.": "Crefisa", "CREFISA S.A. CFI": "Crefisa Financeira", "NEON FINANCEIRA - SCFI S.A.": "Neon",
    "BCO MERCANTIL DO BRASIL S.A.": "Mercantil do Brasil", "BANCO BRADESCARD": "Bradescard", "BCO BRADESCO FINANC. S.A.": "Bradesco Financiamentos",
    "ITAÚ UNIBANCO HOLDING S.A.": "Itaú Unibanco Holding", "SANTANDER SCFI S.A.": "Santander Financiamentos", "BCO CSF S.A.": "Banco Carrefour",
    "LUIZACRED S.A. SCFI": "Luizacred", "MAGALUPAY SCFI S.A.": "MagaluPay", "99PAY SCFI": "99Pay", "STONE CFI S.A.": "Stone",
    "CLOUDWALK FINANCEIRA S.A. CFI": "InfinitePay (CloudWalk)", "PORTOSEG S.A. CFI": "Porto Seguro", "BANCO GENIAL": "Genial", "BCO PINE S.A.": "Pine",
    "BCO SOFISA S.A.": "Sofisa", "BCO ABC BRASIL S.A.": "ABC Brasil", "BCO CITIBANK S.A.": "Citibank", "BCO HSBC S.A.": "HSBC",
    "BCO J.P. MORGAN S.A.": "J.P. Morgan", "APE POUPEX": "Poupex", "BCO DES. DE MG S.A.": "BDMG", "PARANA BCO S.A.": "Paraná Banco",
    "BCO TOYOTA DO BRASIL S.A.": "Banco Toyota", "BCO VOLKSWAGEN S.A": "Banco Volkswagen", "BCO GM S.A.": "Banco GM", "BCO HONDA S.A.": "Banco Honda",
    "BCO STELLANTIS S.A.": "Banco Stellantis", "BCO MERCEDES-BENZ S.A.": "Banco Mercedes-Benz", "BCO YAMAHA MOTOR S.A.": "Banco Yamaha",
    "BCO RCI BRASIL S.A.": "Banco RCI (Renault/Nissan)", "BANCO HYUNDAI CAPITAL BRASIL": "Banco Hyundai", "BMW SA CFI": "BMW Financeira",
    "BANCO JOHN DEERE S.A.": "Banco John Deere", "BCO CATERPILLAR S.A.": "Banco Caterpillar", "BANCO CNH INDUSTRIAL CAPITAL S.A": "Banco CNH",
    "DEUTSCHE BANK S.A.BCO ALEMAO": "Deutsche Bank", "BOFA MERRILL LYNCH BM S.A.": "Bank of America", "SCOTIABANK BRASIL": "Scotiabank",
    "BCO CRÉDIT AGRICOLE BR S.A.": "Crédit Agricole", "BBVA BRASIL BI S.A.": "BBVA", "BCO BNP PARIBAS BRASIL S A": "BNP Paribas",
    "BCO. J.SAFRA S.A.": "Banco J. Safra", "PEFISA S.A. - C.F.I.": "Pefisa", "FIN. ITAU CBD CFI": "Financeira Itaú CBD", "SUMUP SCFI S.A": "SumUp",
    "VIA CERTA FINANCIADORA S.A. - CFI": "Via Certa Financiadora", "SCFI EFÍ S.A.": "Efí", "BCO RIBEIRAO PRETO S.A.": "Banco Ribeirão Preto",
    "BCO INDUSCRED DE INVESTIM. S/A": "Banco Induscred", "BCO MUFG BRASIL S.A.": "Banco MUFG", "BCO XCMG BRASIL S.A.": "Banco XCMG",
    "BCO RABOBANK INTL BRASIL S.A.": "Rabobank", "BCO SUMITOMO MITSUI BRASIL S.A.": "Banco Sumitomo Mitsui", "BCO TRIANGULO S.A.": "Banco Triângulo",
}
JUROS_TITULO = {"emprestimo-pessoal": "empréstimo pessoal", "consignado-inss": "consignado", "consignado-clt": "consignado",
                "consignado-servidor-publico": "consignado", "cartao-de-credito-rotativo": "cartão", "cartao-de-credito-parcelado": "cartão",
                "cheque-especial": "cheque especial", "financiamento-de-veiculos": "financiamento de veículos"}
JUROS_ATIPICA = 0.2   # taxa abaixo de 20% da mediana: em geral poucas operações ou crédito especial; fica no ranking, marcada
JUROS_MOD = {  # modalidade do Banco Central -> (slug, nome curto, nome com artigo para títulos)
    "Crédito pessoal não consignado - Prefixado": ("emprestimo-pessoal", "Empréstimo pessoal", "do empréstimo pessoal"),
    "Crédito pessoal consignado INSS - Prefixado": ("consignado-inss", "Consignado INSS", "do consignado INSS"),
    "Crédito pessoal consignado privado - Prefixado": ("consignado-clt", "Consignado CLT (privado)", "do consignado CLT"),
    "Crédito pessoal consignado público - Prefixado": ("consignado-servidor-publico", "Consignado de servidor público", "do consignado de servidor público"),
    "Cartão de crédito - rotativo total - Prefixado": ("cartao-de-credito-rotativo", "Rotativo do cartão de crédito", "do rotativo do cartão de crédito"),
    "Cartão de crédito - parcelado - Prefixado": ("cartao-de-credito-parcelado", "Parcelamento da fatura do cartão", "do parcelamento da fatura do cartão"),
    "Cheque especial - Prefixado": ("cheque-especial", "Cheque especial", "do cheque especial"),
    "Aquisição de veículos - Prefixado": ("financiamento-de-veiculos", "Financiamento de veículos", "do financiamento de veículos"),
    "Arrendamento mercantil de veículos - Prefixado": ("leasing-de-veiculos", "Leasing de veículos", "do leasing de veículos"),
    "Aquisição de outros bens - Prefixado": ("financiamento-de-outros-bens", "Financiamento de outros bens", "do financiamento de outros bens"),
    "Desconto de cheques - Prefixado": ("desconto-de-cheques", "Desconto de cheques", "do desconto de cheques"),
}
JUROS_ORDEM_PF = ["emprestimo-pessoal", "consignado-inss", "consignado-clt", "consignado-servidor-publico", "cartao-de-credito-rotativo",
                  "cartao-de-credito-parcelado", "cheque-especial", "financiamento-de-veiculos", "leasing-de-veiculos",
                  "financiamento-de-outros-bens", "desconto-de-cheques"]
JUROS_SIMULA = {"emprestimo-pessoal", "consignado-inss", "consignado-clt", "consignado-servidor-publico", "financiamento-de-veiculos",
                "financiamento-de-outros-bens", "cartao-de-credito-parcelado"}
JUROS_URL = "/juros-dos-bancos/"
# simulação: (valor, prazo padrão, prazo máximo do campo)
JUROS_SIM_PADRAO = {"consignado-inss": (10000, 84, 108), "consignado-clt": (10000, 48, 96), "consignado-servidor-publico": (10000, 96, 120),
                    "financiamento-de-veiculos": (40000, 48, 72), "financiamento-de-outros-bens": (10000, 24, 60)}
# Regras de cada consignado. Conferido em dezembro de 2026: ao mudar uma regra (CNPS, MTE ou decreto), atualize aqui e a data.
JUROS_REGRAS_DATA = "dezembro de 2026"
JUROS_TETO = {"consignado-inss": 1.85}   # % ao mês, teto do CNPS para o empréstimo consignado do INSS (desde março de 2025)
JUROS_REGRAS = {
    "consignado-inss": [
        ("Teto de juros", "1,85% ao mês no empréstimo, fixado pelo Conselho Nacional de Previdência Social (CNPS) em março de 2025; "
                          "no cartão consignado, 2,46% ao mês. O Supremo confirmou em agosto de 2026 que o INSS pode fixar o teto."),
        ("Prazo", "até 108 parcelas (nove anos), desde maio de 2026."),
        ("Quem pode", "aposentados, pensionistas e beneficiários do INSS. A contratação precisa ser confirmada com biometria no Meu INSS."),
    ],
    "consignado-clt": [
        ("Teto de juros", "não há um teto geral. Desde abril de 2026, uma resolução do Ministério do Trabalho limita o custo efetivo total (CET) "
                          "a no máximo 1 ponto percentual acima da taxa de juros e cria uma taxa de referência para identificar cobranças abusivas. "
                          "Quem dá parte do FGTS como garantia (opção aberta em julho de 2026) paga no máximo 1,99% ao mês."),
        ("Quem pode", "empregados com carteira assinada, inclusive domésticos e rurais, pelo programa Crédito do Trabalhador, com a parcela descontada do salário."),
    ],
}


def juros_nome_banco(n: str) -> str:
    """Nome curto e legível: o Banco Central publica a razão social abreviada ("BCO DO BRASIL S.A.")."""
    if n in JUROS_NOMES_BANCO:
        return JUROS_NOMES_BANCO[n]
    t = re.sub(r"\s*[-–]?\s*\b(S\.?\s?/?A\.?|SA|S A|BM|CFI|C\.F\.I\.|SCFI|BI|AM)\b\.?", " ", n)
    t = re.sub(r"\bBCO\.?\b", "Banco", t)
    t = re.sub(r"\s+", " ", t).strip(" -.")
    pequenas = {"de", "do", "da", "dos", "das", "e"}
    out = []
    for i, w in enumerate(t.split(" ")):
        lw = w.lower()
        out.append(lw if (i and lw in pequenas) else (w if len(w) <= 3 and w.isupper() and w not in ("BCO",) else w[:1].upper() + w[1:].lower()))
    return " ".join(out) or n


def juros_mod_info(seg: str, mod: str):
    if seg.upper().startswith("PESSOA F") and mod in JUROS_MOD:
        return JUROS_MOD[mod]
    base = re.sub(r" - Prefixado$", "", mod)
    base = base.replace(" - Pós-fixado referenciado em juros flutuantes", " (pós-fixado)").replace(" - Pós-fixado referenciado em moeda estrangeira", " (em moeda estrangeira)")
    base = base.replace("com prazo até 365 dias", "até 1 ano").replace("com prazo superior a 365 dias", "acima de 1 ano")
    if seg.upper().startswith("PESSOA J"):
        return ("empresas-" + slugify(base), f"Empresas: {base}", f"de {base[:1].lower() + base[1:]} para empresas")
    return (slugify(base), base, f"de {base[:1].lower() + base[1:]}")


def juros_prepara(j: dict) -> dict:
    """Agrupa as linhas por modalidade (com o nome que as pessoas usam) e por banco."""
    def chave(seg, mod):
        return juros_mod_info(seg, mod)[0]
    ant = {}
    for seg, mod, _pos, inst, _c, am, _aa in j.get("anterior", []):
        ant[(chave(seg, mod), inst)] = am
    mods, bancos = {}, {}
    for seg, mod, _pos, inst, cnpj, am, aa in j["atual"]:
        slug, nome, art = juros_mod_info(seg, mod)
        m = mods.setdefault(slug, {"slug": slug, "nome": nome, "art": art, "pf": seg.upper().startswith("PESSOA F"), "orig": mod, "linhas": []})
        b_nome = juros_nome_banco(inst)
        b_slug = slugify(b_nome) or slugify(inst)
        m["linhas"].append({"banco": b_nome, "bslug": b_slug, "am": am, "aa": aa, "ant": ant.get((slug, inst))})
        b = bancos.setdefault(b_slug, {"slug": b_slug, "nome": b_nome, "razao": inst, "cnpj8": cnpj, "itens": []})
        b["itens"].append(slug)
    for m in mods.values():
        m["linhas"].sort(key=lambda x: x["am"])
        for i, x in enumerate(m["linhas"], 1):
            x["pos"] = i
        v = [x["am"] for x in m["linhas"]]
        m["n"], m["min"], m["max"] = len(v), v[0], v[-1]
        m["med"] = v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2
        for x in m["linhas"]:
            x["atipica"] = m["n"] >= 5 and x["am"] < m["med"] * JUROS_ATIPICA
        m["barato"] = next((x for x in m["linhas"] if not x["atipica"]), m["linhas"][0])
    imob = []
    for _seg, mod, _pos, inst, _c, am, aa in j.get("mensal", []):
        if mod.startswith("Financiamento imobiliário"):
            imob.append({"mod": mod, "banco": juros_nome_banco(inst), "bslug": slugify(juros_nome_banco(inst)), "am": am, "aa": aa})
    imob_mods = {}
    for x in imob:
        imob_mods.setdefault(x["mod"], []).append(x)
    for L in imob_mods.values():
        L.sort(key=lambda x: x["aa"])
    imob_principal = max(imob_mods, key=lambda k: (len(imob_mods[k]), "reguladas" in k)) if imob_mods else None
    ini, fim = dt.date.fromisoformat(j["inicio"][:10]), dt.date.fromisoformat(j["fim"][:10])
    return {"mods": mods, "bancos": bancos, "imob": imob, "imob_mods": imob_mods, "imob_principal": imob_principal, "mes_imob": j.get("mes"), "ini": ini, "fim": fim,
            "periodo": f"{ini.day:02d}/{ini.month:02d} a {fim.day:02d}/{fim.month:02d}/{fim.year}",
            "mes": f"{MESES[fim.month - 1]} de {fim.year}", "ini_ant": j.get("inicio_anterior")}


def _pct(v, d=2) -> str:
    return nf(v, d) + "%"


def _parcela(pv, taxa_am, n) -> float:
    i = taxa_am / 100
    return pv / n if i == 0 else pv * i / (1 - (1 + i) ** -n)


def juros_nota(J) -> str:
    return (f'<span class="src">Banco Central. Taxa média cobrada por cada instituição nas operações feitas de {J["periodo"]}, '
            f'com juros e encargos. É uma média: a taxa oferecida a você depende do seu perfil e do prazo.</span>')


def juros_chamada(B: Base) -> str:
    """Card que leva às taxas de cada banco (páginas de Selic e de crédito)."""
    J = getattr(B, "juros", None)
    if not J:
        return ""
    ep = J["mods"].get("emprestimo-pessoal")
    txt = (f'No empréstimo pessoal, a taxa vai de {_pct(ep["barato"]["am"])} a {_pct(ep["max"])} ao mês, conforme o banco. ' if ep else "")
    return card(cab("Juros de cada banco") + f'<p>{txt}Veja o ranking do mais barato ao mais caro no empréstimo pessoal, consignado, cartão, cheque especial e financiamento.</p>'
                f'<p><a href="{JUROS_URL}">Comparar os juros dos bancos →</a></p>')


JUROS_GRANDES = ["banco-do-brasil", "caixa", "bradesco", "itau", "santander", "btg-pactual"]
JUROS_PRINCIPAIS = ["emprestimo-pessoal", "consignado-inss", "consignado-clt", "cartao-de-credito-rotativo", "cheque-especial", "financiamento-de-veiculos"]
JUROS_CURTO = {"emprestimo-pessoal": "Pessoal", "consignado-inss": "INSS", "consignado-clt": "Consig. CLT",
               "cartao-de-credito-rotativo": "Rotativo", "cheque-especial": "Cheque especial", "financiamento-de-veiculos": "Veículos"}


def imob_nome(mod: str) -> str:
    s = (mod.replace("Financiamento imobiliário com ", "").replace("taxas reguladas", "taxas reguladas (SFH)")
         .replace(" - Prefixado", ", prefixado").replace(" - Pós-fixado referenciado em ", ", mais "))
    return s[:1].upper() + s[1:]


def _tx(v, un, banco) -> str:
    """Taxa com a unidade e o banco embaixo (cabe numa coluna estreita no celular)."""
    u = f' <span class="small">{un}</span>' if un else ""
    return f'<strong>{_pct(v)}</strong>{u}<br><span class="small">{esc(banco)}</span>'


def _mm(lo, lo_b, hi, hi_b, un="") -> str:
    """Menor e maior taxa numa célula só, uma embaixo da outra, com o banco: cabe no celular sem esconder nenhuma."""
    u = f' <span class="small">{un}</span>' if un else ""
    return (f'<span class="mm"><span class="small">menor</span> <strong>{_pct(lo)}</strong>{u} <span class="small">{esc(lo_b)}</span></span>'
            f'<span class="mm"><span class="small">maior</span> <strong>{_pct(hi)}</strong>{u} <span class="small">{esc(hi_b)}</span></span>')


def juros_minmax_linhas(J) -> list:
    """Menor e maior taxa (com o banco) nos juros mais procurados, imobiliário incluído."""
    out = []
    for s in JUROS_PRINCIPAIS:
        m = J["mods"].get(s)
        if m:
            out.append([f'<a href="{JUROS_URL}{s}/">{esc(m["nome"])}</a>',
                        _mm(m["barato"]["am"], m["barato"]["banco"], m["linhas"][-1]["am"], m["linhas"][-1]["banco"])])
    k = J.get("imob_principal")
    if k:
        L = J["imob_mods"][k]
        out.append([f'<a href="{JUROS_URL}financiamento-imobiliario/">Financiamento imobiliário</a><br><span class="small">{esc(imob_nome(k))}</span>',
                    _mm(L[0]["aa"], L[0]["banco"], L[-1]["aa"], L[-1]["banco"], "ao ano")])
    return out


def _mais(titulo: str, inner: str) -> str:
    """Bloco que abre ao clicar: o detalhe fica disponível sem poluir a página."""
    return f'<details class="mais"><summary>{titulo}</summary><div class="mais-in">{inner}</div></details>'


def _grandes_da(m: dict) -> list:
    por = {x["bslug"]: x for x in m["linhas"]}
    return [por[s] for s in JUROS_GRANDES if s in por]


def _nome_grande(x) -> str:
    return f'<a href="{JUROS_URL}banco/{x["bslug"]}/"><strong>{esc(x["banco"])}</strong></a>'


def pg_juros_hub(B: Base) -> str:
    J = B.juros
    principais = [J["mods"][s] for s in JUROS_PRINCIPAIS if s in J["mods"]]
    ep = J["mods"].get("emprestimo-pessoal")
    lede = "Quanto os grandes bancos cobram em cada tipo de crédito, com dados do Banco Central (" + J["periodo"] + ")."
    if ep:
        g = sorted(_grandes_da(ep), key=lambda x: x["am"])
        if g:
            lede += (f' No empréstimo pessoal, o mais barato entre os grandes é o <strong>{esc(g[0]["banco"])}</strong> ({_pct(g[0]["am"])} ao mês) '
                     f'e o mais caro, o <strong>{esc(g[-1]["banco"])}</strong> ({_pct(g[-1]["am"])}).')
    hero = card(f'<span class="eyebrow">Juros dos bancos</span><h1>Juros dos bancos: quanto cobram Banco do Brasil, Caixa, Bradesco, Itaú, Santander e BTG</h1><p class="lede">{lede}</p>')
    # grandes bancos lado a lado, só nos juros mais buscados
    cols = [J["mods"][s] for s in ("emprestimo-pessoal", "consignado-inss", "financiamento-de-veiculos") if s in J["mods"]]  # + imóvel: 4 colunas cabem no celular
    linhas = []
    for s in JUROS_GRANDES:
        b = J["bancos"].get(s)
        if not b:
            continue
        cel = [f'<a href="{JUROS_URL}banco/{s}/"><strong>{esc(b["nome"])}</strong></a>']
        for m in cols:
            x = next((x for x in m["linhas"] if x["bslug"] == s), None)
            cel.append(_pct(x["am"]) if x else '<span class="small">–</span>')
        if J.get("imob_principal"):
            x = next((x for x in J["imob_mods"][J["imob_principal"]] if x["bslug"] == s), None)
            cel.append(_pct(x["aa"]) if x else '<span class="small">–</span>')
        linhas.append(cel)
    cabs = ["Banco"] + [f'<a href="{JUROS_URL}{m["slug"]}/">{JUROS_CURTO[m["slug"]]}</a>' for m in cols]
    if J.get("imob_principal"):
        cabs.append(f'<a href="{JUROS_URL}financiamento-imobiliario/">Imóvel</a>')
    t0 = card(cab("Juros mais procurados: menor e maior taxa", f'<span class="src">{J["periodo"]}</span>') +
              '<div class="jt">' + tabela(["Tipo de crédito", "Menor e maior taxa (% ao mês)"], juros_minmax_linhas(J), ["l", "l"]) + "</div>" +
              '<span class="src">Menor taxa sem contar as atípicas (muito abaixo das demais, de poucas operações). Imobiliário: média do mês, em % ao ano, mais a TR.</span>')
    t1 = card(cab("Grandes bancos lado a lado", '<span class="src">% ao mês; imóvel em % ao ano</span>') +
              '<div class="jt jt-mini">' + tabela(cabs, linhas, ["l"] + ["r"] * (len(cabs) - 1)) + "</div>" +
              '<span class="src">“–”: o banco não informou operações nesse tipo de crédito no período.</span>' + juros_nota(J))
    # juros mais buscados: um botão para cada
    t2 = card(cab("Escolha o tipo de crédito") + '<div class="chips">' +
              "".join(f'<a class="chip" href="{JUROS_URL}{m["slug"]}/">{esc(m["nome"])}</a>' for m in principais) +
              (f'<a class="chip" href="{JUROS_URL}financiamento-imobiliario/">Financiamento imobiliário</a>' if J["imob"] else "") + "</div>")
    outros_pf = [J["mods"][s] for s in JUROS_ORDEM_PF if s in J["mods"] and s not in JUROS_PRINCIPAIS]
    pj = sorted((m for m in J["mods"].values() if not m["pf"]), key=lambda m: m["nome"])
    def lista(ms):
        return '<ul class="list">' + "".join(f'<li><a href="{JUROS_URL}{m["slug"]}/"><span>{esc(m["nome"])}</span><span>{m["n"]} instituições</span></a></li>' for m in ms) + "</ul>"
    outros = _mais("Outros tipos de crédito", (lista(outros_pf) if outros_pf else "") + ("<h3>Para empresas</h3>" + lista(pj) if pj else ""))
    resto = sorted((b for s, b in J["bancos"].items() if s not in JUROS_GRANDES), key=lambda b: b["nome"].lower())
    todos = _mais(f"Todas as {len(J['bancos'])} instituições", '<ul class="list">' + "".join(
        f'<li><a href="{JUROS_URL}banco/{b["slug"]}/"><span>{esc(b["nome"])}</span><span>{len(set(b["itens"]))} tipos</span></a></li>' for b in resto) + "</ul>")
    corpo = f"{hero}{t0}{t1}{t2}{card(outros + todos)}"
    return pagina(B, JUROS_URL, f"Juros dos bancos em {J['mes']}: Banco do Brasil, Caixa, Bradesco, Itaú, Santander e BTG",
                  f"Taxa de juros dos grandes bancos no empréstimo pessoal, consignado, cartão, cheque especial e financiamento, comparada com o mercado. Dados do Banco Central, {J['periodo']}.",
                  corpo, JUROS_URL, [(None, "Juros dos bancos")])


JUROS_SIM_JS = """<script>(function(){var s=document.currentScript.parentNode,f=s.querySelector('.sim-juros');if(!f)return;
var pv=f.querySelector('[data-campo=pv]'),n=f.querySelector('[data-campo=n]');
function br(v){return 'R$ '+v.toLocaleString('pt-BR',{minimumFractionDigits:2,maximumFractionDigits:2});}
function calc(){var P=parseFloat(pv.value),N=parseInt(n.value,10),mx=parseInt(n.max,10);if(!(P>0)||!(N>0))return;if(mx&&N>mx){N=mx;n.value=mx;}
s.querySelectorAll('[data-taxa]').forEach(function(e){var i=parseFloat(e.dataset.taxa)/100,par=i?P*i/(1-Math.pow(1+i,-N)):P/N;
e.textContent=br(e.dataset.q==='total'?par*N:par);});}
pv.addEventListener('input',calc);n.addEventListener('input',calc);})();</script>"""


def pg_juros_mod(B: Base, m: dict) -> str:
    J = B.juros
    L = m["linhas"]
    g = sorted(_grandes_da(m), key=lambda x: x["am"])
    b0 = m["barato"]
    simula = m["slug"] in JUROS_SIMULA
    pv, n, n_max = JUROS_SIM_PADRAO.get(m["slug"], (10000, 12, 60)) if simula else (0, 0, 0)
    teto = JUROS_TETO.get(m["slug"])
    if g:
        lede = (f'Entre os grandes bancos, o {esc(m["nome"][:1].lower() + m["nome"][1:])} mais barato é o do <strong>{esc(g[0]["banco"])}</strong>, '
                f'com <strong>{_pct(g[0]["am"])} ao mês</strong>, e o mais caro é o do <strong>{esc(g[-1]["banco"])}</strong>, com <strong>{_pct(g[-1]["am"])}</strong>. '
                f'No mercado todo, a taxa começa em {_pct(b0["am"])} ({esc(b0["banco"])}). Dados do Banco Central, {J["periodo"]}.')
    else:
        lede = f'A taxa {esc(m["art"])} começa em <strong>{_pct(b0["am"])} ao mês</strong> ({esc(b0["banco"])}), entre {m["n"]} instituições. Dados do Banco Central, {J["periodo"]}.'
    hero = card(f'<span class="eyebrow">Juros dos bancos · {"pessoa física" if m["pf"] else "empresas"}</span><h1>Juros {esc(m["art"])} nos grandes bancos</h1><p class="lede">{lede}</p>')
    b1 = L[-1]
    t_teto = tile("Teto do INSS", _pct(teto), "ao mês", '<span class="small">limite fixado pelo CNPS</span>', "b") if teto else ""
    blocos = [f'<div class="tiles">{tile("Menor taxa", _pct(b0["am"]), "ao mês", f'<span class="small">{esc(b0["banco"])}</span>', "g")}'
              f'{tile("Maior taxa", _pct(b1["am"]), "ao mês", f'<span class="small">{esc(b1["banco"])}</span>', "k")}'
              f'{tile("Mediana do mercado", _pct(m["med"]), "ao mês", f'<span class="small">{m["n"]} instituições</span>', "a")}{t_teto}</div>']
    if g:
        def sim_cels(taxa):
            if not simula:
                return []
            par = _parcela(pv, taxa, n)
            return [f'<span data-taxa="{taxa}" data-q="parcela">R$ {nf(par, 2)}</span>', f'<span data-taxa="{taxa}" data-q="total">R$ {nf(par * n, 2)}</span>']
        # com simulação, a posição sai da tabela (cabe no celular) e vai para baixo do nome do banco
        pos = (lambda x: f'<br><span class="small">{x["pos"]}º de {m["n"]}</span>') if simula else (lambda x: "")
        cab_g = ["Banco", "% ao mês"] + (["Parcela", "Total pago"] if simula else ["Posição"])
        lin = []
        for x in g:
            lin.append([_nome_grande(x) + pos(x), f'<strong>{_pct(x["am"])}</strong>'] + (sim_cels(x["am"]) if simula else [f'{x["pos"]}º de {m["n"]}']))
        mb = [f'<span class="small">Mais barato do mercado: {esc(b0["banco"])}</span>', _pct(b0["am"])] + (sim_cels(b0["am"]) if simula else [f'{b0["pos"]}º'])
        extra_l = [[f'<span class="small">No teto do INSS</span>', _pct(teto)] + sim_cels(teto)] if teto and simula else []
        form = ""
        if simula:
            form = (f'<div class="sim-juros" data-n="{n}" data-pv="{pv}"><label class="small">Valor (R$) <input type="number" inputmode="numeric" min="100" step="100" value="{pv}" data-campo="pv"></label> '
                    f'<label class="small">Parcelas <input type="number" inputmode="numeric" min="1" max="{n_max}" step="1" value="{n}" data-campo="n"></label></div>')
        blocos.append(card(cab("Grandes bancos", f'<span class="src">{J["periodo"]}</span>') + form +
                           '<div class="jt">' + tabela(cab_g, lin + [mb] + extra_l, ["l", "r", "r"] + (["r"] if simula else [])) + "</div>" +
                           (f'<span class="src">Parcela fixa (tabela Price) com a taxa média de cada banco. Mude o valor e o número de parcelas para recalcular. '
                            'Não inclui IOF nem seguro, que entram no custo efetivo total (CET) do contrato.</span>' if simula else "") + juros_nota(J) +
                           (JUROS_SIM_JS if simula else "")))
    if m["slug"] in JUROS_REGRAS:
        itens = "".join(f"<li><strong>{esc(k)}:</strong> {esc(v)}</li>" for k, v in JUROS_REGRAS[m["slug"]])
        acima = ""
        if teto:
            n_acima = sum(1 for x in L if x["am"] > teto + 1e-9)
            acima = (f'<p class="small">Nesta semana, {n_acima} das {m["n"]} instituições tiveram taxa média acima de {_pct(teto)}. '
                     'A taxa do Banco Central é a média das operações da semana e pode incluir encargos além dos juros, por isso aparece acima '
                     'do teto em alguns bancos. O teto vale para a taxa de juros do seu contrato.</p>') if n_acima else \
                    f'<p class="small">Nesta semana, todas as {m["n"]} instituições ficaram dentro do teto de {_pct(teto)} ao mês.</p>'
        blocos.append(card(cab(f"Regras {esc(m['art'])}", f'<span class="src">em vigor em {JUROS_REGRAS_DATA}</span>') + f'<ul class="regras">{itens}</ul>' + acima +
                           '<p class="small">Antes de contratar, compare o CET, que soma juros, IOF e seguro, e confira a proposta no aplicativo do banco ou no gov.br.</p>'))
    linhas = []
    for x in L:
        var = chg(x["am"] - x["ant"], 2, " p.p.") if x["ant"] is not None else '<span class="small">–</span>'
        marca = ' <span class="small" title="Taxa muito abaixo das outras">*</span>' if x["atipica"] else ""
        nome = _nome_grande(x) if x["bslug"] in JUROS_GRANDES else f'<a href="{JUROS_URL}banco/{x["bslug"]}/">{esc(x["banco"])}</a>'
        linhas.append([str(x["pos"]), nome + marca, _pct(x["am"]), _pct(x["aa"], 1), var])
    nota_at = ('<span class="src">* Taxa muito abaixo das demais (menos de um quinto da mediana): costuma vir de poucas operações ou de crédito com condição especial.</span>'
               if any(x["atipica"] for x in L) else "")
    blocos.append(card(_mais(f"Ranking completo: as {m['n']} instituições, do mais barato ao mais caro",
                             tabela(["#", "Instituição", "% ao mês", "% ao ano", "vs. 4 semanas antes"], linhas, ["l", "l", "r", "r", "r"]) + nota_at)))
    outras = [J["mods"][s] for s in JUROS_PRINCIPAIS if s in J["mods"] and s != m["slug"]]
    blocos.append(card(cab("Outros juros") + '<div class="chips">' + "".join(f'<a class="chip" href="{JUROS_URL}{o["slug"]}/">{esc(o["nome"])}</a>' for o in outras) +
                       f'<a class="chip" href="{JUROS_URL}">Ver todos</a></div>'))
    corpo = hero + "".join(blocos)
    t = f"Juros {m['art']} no Banco do Brasil, Caixa, Itaú, Bradesco, Santander e BTG em {J['mes']}" if g else f"Juros {m['art']} por banco em {J['mes']}"
    desc = (f"{m['nome']}: taxa de juros dos grandes bancos ({', '.join(x['banco'] + ' ' + _pct(x['am']) for x in g[:3])}…) e ranking de {m['n']} instituições. Banco Central, {J['periodo']}."
            if g else f"{m['nome']}: taxa de {m['n']} instituições, do mais barato ao mais caro. Banco Central, {J['periodo']}.")
    return pagina(B, f"{JUROS_URL}{m['slug']}/", t, desc, corpo, JUROS_URL, [(JUROS_URL, "Juros dos bancos"), (None, m["nome"])])


def pg_juros_imob(B: Base) -> str:
    J = B.juros
    mes = mes_nome(J["mes_imob"]) if J["mes_imob"] else ""
    k = J["imob_principal"]
    P = J["imob_mods"][k]
    g = [x for s in JUROS_GRANDES for x in P if x["bslug"] == s]
    g.sort(key=lambda x: x["aa"])
    nk = imob_nome(k)
    lede = (f'No financiamento mais comum ({esc(nk[:1].lower() + nk[1:])}), a menor taxa média de {mes} foi a do <strong>{esc(P[0]["banco"])}</strong>, '
            f'<strong>{_pct(P[0]["aa"])} ao ano</strong>, e a maior, a do <strong>{esc(P[-1]["banco"])}</strong>, {_pct(P[-1]["aa"])} ao ano. Dados do Banco Central.')
    hero = card(f'<span class="eyebrow">Juros dos bancos · casa própria</span><h1>Juros do financiamento imobiliário nos grandes bancos</h1><p class="lede">{lede}</p>')
    tiles_ = (f'<div class="tiles">{tile("Menor taxa", _pct(P[0]["aa"]), "ao ano", f'<span class="small">{esc(P[0]["banco"])}</span>', "g")}'
              f'{tile("Maior taxa", _pct(P[-1]["aa"]), "ao ano", f'<span class="small">{esc(P[-1]["banco"])}</span>', "k")}</div>')
    destaque = card(cab("Grandes bancos", f'<span class="src">{esc(imob_nome(k))} · {mes}</span>') +
                    '<div class="jt">' + tabela(["Banco", "% ao ano", "Posição"], [[_nome_grande(x), f'<strong>{_pct(x["aa"])}</strong>', f'{P.index(x) + 1}º de {len(P)}'] for x in g], ["l", "r", "r"]) + "</div>" +
                    '<span class="src">Além dos juros, o custo do financiamento inclui a correção (TR ou IPCA), seguros e tarifas.</span>') if g else ""
    resumo = '<div class="jt">' + tabela(["Tipo de financiamento", "Menor e maior taxa (% ao ano)"],
                                         [[esc(imob_nome(mod)), _mm(L[0]["aa"], L[0]["banco"], L[-1]["aa"], L[-1]["banco"])]
                                          for mod, L in sorted(J["imob_mods"].items(), key=lambda kv: -len(kv[1]))], ["l", "l"]) + "</div>"
    det = ""
    for mod, L in sorted(J["imob_mods"].items(), key=lambda kv: -len(kv[1])):
        det += f"<h3>{esc(imob_nome(mod))}</h3>" + tabela(["#", "Instituição", "% ao ano"],
                                                         [[str(i), (f'<strong>{esc(x["banco"])}</strong>' if x["bslug"] in JUROS_GRANDES else esc(x["banco"])), _pct(x["aa"])]
                                                          for i, x in enumerate(L, 1)], ["l", "l", "r"])
    simula = card(cab("Quanto fica a parcela?") +
                  "<p>Simule o financiamento com a taxa de cada banco: parcela na SAC e na Price, juros totais, renda mínima e quanto precisa de entrada e ITBI. "
                  "No Imóveis em Números, da mesma família, também dá para ver o preço real do metro quadrado em cada bairro.</p>"
                  '<p class="ir-p"><a class="ir" href="https://imoveisemnumeros.com.br/financiamento/" data-goatcounter-click="continue/economia-imoveis-simulador">Simular financiamento</a></p>')
    corpo = (hero + tiles_ + destaque + simula + card(cab("Menor e maior taxa em cada tipo", f'<span class="src">{mes}</span>') + resumo) +
             card(_mais("Todos os bancos, por tipo de financiamento", det)))
    return pagina(B, f"{JUROS_URL}financiamento-imobiliario/", f"Juros do financiamento imobiliário na Caixa, Banco do Brasil, Itaú, Bradesco e Santander em {mes}",
                  f"Taxa de juros de cada banco no financiamento da casa própria em {mes}: menor taxa {P[0]['banco']} ({_pct(P[0]['aa'])} ao ano), maior {P[-1]['banco']}. Dados do Banco Central.",
                  corpo, JUROS_URL, [(JUROS_URL, "Juros dos bancos"), (None, "Financiamento imobiliário")])

def pg_juros_banco(B: Base, b: dict) -> str:
    J = B.juros
    art = "da" if b["nome"].lower().startswith("caixa") else "do"
    ordem = {s: i for i, s in enumerate(JUROS_ORDEM_PF)}
    slugs = sorted(set(b["itens"]), key=lambda s: (not J["mods"][s]["pf"], ordem.get(s, 99), J["mods"][s]["nome"]))

    def linha(s):
        m = J["mods"][s]
        x = next(x for x in m["linhas"] if x["bslug"] == b["slug"])
        return [f'<a href="{JUROS_URL}{s}/">{esc(m["nome"])}</a>', f'<strong>{_pct(x["am"])}</strong><br><span class="small">{x["pos"]}º de {m["n"]}</span>',
                _mm(m["barato"]["am"], m["barato"]["banco"], m["linhas"][-1]["am"], m["linhas"][-1]["banco"])]
    cab_ = ["Tipo de crédito", esc(b["nome"]), "Mercado"]
    al = ["l", "r", "l"]
    princ = [s for s in JUROS_PRINCIPAIS if s in slugs]
    outros = [s for s in slugs if s not in princ]
    imob = [x for x in J["imob"] if x["bslug"] == b["slug"]]
    lede = f'Taxa média {art} {esc(b["nome"])} nos juros mais procurados e a posição entre os bancos, com dados do Banco Central ({J["periodo"]}).'
    hero = card(f'<span class="eyebrow">Juros dos bancos · instituição</span><h1>Juros {art} {esc(b["nome"])}</h1><p class="lede">{lede}</p>')
    blocos = []
    if princ:
        blocos.append(card(cab("Juros mais procurados", f'<span class="src">% ao mês · {J["periodo"]}</span>') + '<div class="jt jt-mini">' + tabela(cab_, [linha(s) for s in princ], al) + "</div>" + juros_nota(J)))
    if imob:
        li = []
        for x in imob:
            L = J["imob_mods"][x["mod"]]
            li.append([esc(imob_nome(x["mod"])), f'<strong>{_pct(x["aa"])}</strong><br><span class="small">{L.index(x) + 1}º de {len(L)}</span>',
                       _mm(L[0]["aa"], L[0]["banco"], L[-1]["aa"], L[-1]["banco"])])
        blocos.append(card(cab("Financiamento imobiliário (% ao ano)", f'<span class="src">média de {mes_nome(J["mes_imob"])}</span>' if J["mes_imob"] else "") +
                           '<div class="jt jt-mini">' + tabela(["Tipo", esc(b["nome"]), "Mercado"], li, ["l", "r", "l"]) + "</div>"))
    if outros:
        blocos.append(card(_mais(f"Outros tipos de crédito ({len(outros)})", '<div class="jt jt-mini">' + tabela(cab_, [linha(s) for s in outros], al) + "</div>" + ("" if princ else juros_nota(J)))))
    grandes = [J["bancos"][s] for s in JUROS_GRANDES if s in J["bancos"] and s != b["slug"]]
    blocos.append(card(cab("Compare com os grandes bancos") + '<div class="chips">' +
                       "".join(f'<a class="chip" href="{JUROS_URL}banco/{g["slug"]}/">{esc(g["nome"])}</a>' for g in grandes) +
                       f'<a class="chip" href="{JUROS_URL}">Todos os bancos</a></div>'))
    pfs = []
    for s in slugs:
        if s in JUROS_TITULO and JUROS_TITULO[s] not in pfs:
            pfs.append(JUROS_TITULO[s])
    pfs = pfs[:3]
    titulo = f"Juros {art} {b['nome']} em {J['mes']}" + (": " + (", ".join(pfs[:-1]) + " e " + pfs[-1] if len(pfs) > 1 else pfs[0]) if pfs else "")
    return pagina(B, f"{JUROS_URL}banco/{b['slug']}/", titulo,
                  f"Taxa de juros {art} {b['nome']} em cada tipo de crédito e a posição entre os bancos, com dados do Banco Central ({J['periodo']}).",
                  hero + "".join(blocos), JUROS_URL, [(JUROS_URL, "Juros dos bancos"), (None, b["nome"])])


def divida_prepara(caminho, B) -> dict | None:
    """data/dividas.json (scripts/dividas.py) -> {código IBGE: dívida da prefeitura}, só para cidades com ficha; também o CSV."""
    if not caminho or not Path(caminho).exists() or not B.tem_mun:
        return None
    d = json.loads(Path(caminho).read_text(encoding="utf-8")).get("mun") or {}
    mm = B.mun["mun"]
    out = {c: v for c, v in d.items() if c in mm and mm[c]["ficha"]}
    if not out:
        return None
    linhas = [(c, mm[c]["nome"], mm[c]["sigla"], v["periodo"], v["dc"], v["deducoes"], v["dcl"], v["rcl"], v["pct"])
              for c, v in sorted(out.items(), key=lambda kv: (mm[kv[0]]["sigla"], mm[kv[0]]["nome"]))]
    B.csvs["municipios-divida"] = {"titulo": "Dívida das prefeituras (cidades com ficha)", "fonte": "Tesouro Nacional, Siconfi (RGF, Anexo 2)",
                                   "ultimo": "último relatório de cada prefeitura", "grupo": "Municípios",
                                   "cab": ["Código IBGE", "Município", "UF", "Período", "Dívida consolidada (R$)", "Deduções: caixa e haveres (R$)",
                                           "Dívida consolidada líquida (R$)", "Receita corrente líquida ajustada (R$)", "% DCL / RCL"], "linhas": linhas}
    return out


PAISES_URL = "/paises/"
PAISES_FONTE = "Banco Mundial, World Development Indicators (CC BY 4.0)"
REGIOES_PT = {"ECS": "Europa e Ásia Central", "SSF": "África Subsaariana", "LCN": "América Latina e Caribe", "EAS": "Leste Asiático e Pacífico",
              "MEA": "Oriente Médio e Norte da África", "SAS": "Sul da Ásia", "NAC": "América do Norte"}
RENDA_PT = {"HIC": "renda alta", "UMC": "renda média-alta", "LMC": "renda média-baixa", "LIC": "renda baixa"}
# (código, rótulo, tipo de número, maior é "maior", explicação curta)
PAIS_IND = (
    ("SP.POP.TOTL", "População", "pessoas", True, ""),
    ("NY.GDP.MKTP.CD", "PIB", "usd", True, ""),
    ("NY.GDP.PCAP.CD", "PIB per capita", "usd", True, ""),
    ("NY.GDP.PCAP.PP.CD", "PIB per capita (PPC)", "usd", True, "paridade de poder de compra"),
    ("NY.GDP.MKTP.KD.ZG", "Crescimento do PIB", "pct", True, "real, no ano"),
    ("FP.CPI.TOTL.ZG", "Inflação", "pct", True, "ao consumidor, no ano"),
    ("SL.UEM.TOTL.ZS", "Desemprego", "pct", True, "% da força de trabalho"),
    ("NE.EXP.GNFS.CD", "Exportações", "usd", True, "bens e serviços"),
    ("NE.IMP.GNFS.CD", "Importações", "usd", True, "bens e serviços"),
    ("BX.KLT.DINV.CD.WD", "Investimento estrangeiro", "usd", True, "direto, entrada líquida"),
    ("GC.TAX.TOTL.GD.ZS", "Receita tributária", "pct_pib", True, "governo central, % do PIB"),
    ("SP.DYN.LE00.IN", "Expectativa de vida", "anos", True, ""),
    ("SI.POV.GINI", "Índice de Gini", "gini", True, "0 = igualdade, 100 = desigualdade máxima"),
)


def usd_abrev(v: float) -> str:
    a, sinal = abs(v), "−" if v < 0 else ""
    for lim, nome1, nome in ((1e12, "trilhão", "trilhões"), (1e9, "bilhão", "bilhões"), (1e6, "milhão", "milhões")):
        if a >= lim:
            x = a / lim
            return f"{sinal}US$ {nf(x, 1)} {nome1 if round(x, 1) < 2 else nome}"
    return f"{sinal}US$ {nf(a, 0)}"


def usd_curto(v: float) -> str:
    a, sinal = abs(v), "−" if v < 0 else ""
    for lim, suf in ((1e12, "tri"), (1e9, "bi"), (1e6, "mi")):
        if a >= lim:
            return f"{sinal}US$ {nf(a / lim, 1)} {suf}"
    return f"{sinal}US$ {nf(a, 0)}"


def pais_curto(tipo: str, v: float) -> str:
    if v is None:
        return "–"
    if tipo == "usd":
        return usd_curto(v)
    if tipo == "pessoas":
        return f"{nf(v / 1e6, 1)} mi" if v >= 1e6 else nf(v, 0)
    if tipo == "anos":
        return f"{nf(v, 1)} anos"
    return pais_fmt(tipo, v)


def pais_fmt(tipo: str, v: float) -> str:
    if v is None:
        return "–"
    if tipo == "pessoas":
        return (f"{nf(v / 1e6, 1)} milhões" if v >= 1e6 else nf(v, 0))
    if tipo == "usd":
        return usd_abrev(v)
    if tipo in ("pct", "pct_pib"):
        return f"{nf(v, 1)}%"
    if tipo == "anos":
        return f"{nf(v, 1)} anos"
    return nf(v, 1)


def paises_prepara(caminho_dados, caminho_nomes) -> dict | None:
    """data/paises.json (scripts/paises.py) + data/paises_nomes.json -> países com nome, endereço, últimos valores e posição no mundo."""
    if not caminho_dados or not Path(caminho_dados).exists() or not Path(caminho_nomes).exists():
        return None
    d = json.loads(Path(caminho_dados).read_text(encoding="utf-8"))
    nomes = json.loads(Path(caminho_nomes).read_text(encoding="utf-8"))["paises"]
    meta, ind = d.get("meta") or {}, d.get("indicadores") or {}
    isos = [i for i in nomes if i in meta and not meta[i].get("agregado")]
    if len(isos) < 150 or "NY.GDP.MKTP.CD" not in ind:
        return None
    P = {"pais": {}, "ind": {}, "gerado_em": d.get("gerado_em", "")}
    for iso in isos:
        nome, comex = nomes[iso]
        P["pais"][iso] = {"iso": iso, "nome": nome, "slug": slugify(nome), "comex": comex, "regiao": REGIOES_PT.get(meta[iso].get("regiao"), ""),
                          "renda": RENDA_PT.get(meta[iso].get("renda"), ""), "ult": {}, "serie": {}, "pos": {}}
    for cod, rot, tipo, _, _ in PAIS_IND:
        anos = (ind.get(cod) or {}).get("anos") or {}
        # ano de referência da posição no mundo: o mais recente com dado para pelo menos 70% dos países
        cont = {}
        for iso in isos:
            for a in anos.get(iso, {}):
                cont[a] = cont.get(a, 0) + 1
        ref = max((a for a, n in cont.items() if n >= 0.7 * len(isos)), default=None)
        P["ind"][cod] = {"ref": ref, "n": cont.get(ref, 0)}
        if ref:
            ordem = sorted((iso for iso in isos if anos.get(iso, {}).get(ref) is not None), key=lambda i: -anos[i][ref])
            for k, iso in enumerate(ordem, 1):
                P["pais"][iso]["pos"][cod] = (k, len(ordem), ref)
        for iso in isos:
            serie = {int(a): v for a, v in (anos.get(iso) or {}).items() if v is not None}
            if serie:
                a = max(serie)
                P["pais"][iso]["ult"][cod] = (a, serie[a])
                P["pais"][iso]["serie"][cod] = dict(sorted(serie.items()))
    P["por_slug"] = {p["slug"]: p for p in P["pais"].values()}
    return P


def pais_url(p: dict) -> str:
    return f"{PAISES_URL}{p['slug']}/"


def pais_val(p, cod):
    u = p["ult"].get(cod)
    return u[1] if u else None


def pais_chart(B, p, br, cod, titulo, unidade, escala=1.0, compara=True, casas=1):
    """Gráfico anual de um indicador (com o Brasil tracejado, quando faz sentido comparar)."""
    s1 = p["serie"].get(cod) or {}
    s2 = (br["serie"].get(cod) or {}) if (compara and br and br is not p) else {}
    anos = sorted(a for a in s1 if (not s2 or a in s2))
    if len(anos) < 3:
        return ""
    series = [{"vals": [s1[a] / escala for a in anos], "cor": "a"}]
    cab = ["Ano", p["nome"]]
    linhas = [[str(a), round(s1[a] / escala, casas)] for a in anos]
    if s2:
        series.append({"vals": [s2[a] / escala for a in anos], "cor": "b", "tracejada": True})
        cab.append("Brasil")
        for l, a in zip(linhas, anos):
            l.append(round(s2[a] / escala, casas))
    svg = svg_linhas(series, [str(a) for a in anos], f"{titulo}: {p['nome']}" + (" e Brasil" if s2 else ""), unidade=unidade)
    return grafico(B, f"pais-{p['slug']}-{cod.lower().replace('.', '-')}", titulo, PAISES_FONTE, svg, cab, linhas, "Países",
                   ultimo=str(anos[-1]), casas=casas, csv_href="/dados/paises.csv", csv_rotulo="Baixar CSV de todos os países")


def pg_pais(B: Base, p: dict) -> str:
    P = B.paises
    br = P["pais"].get("BRA")
    nome = p["nome"]

    def ano(cod):
        u = p["ult"].get(cod)
        return u[0] if u else None

    def pos_txt(cod, sufixo):
        q = p["pos"].get(cod)
        return f"{q[0]}º {sufixo} do mundo" if q else ""

    pop, pib, pc, cres, inf = (pais_val(p, c) for c in ("SP.POP.TOTL", "NY.GDP.MKTP.CD", "NY.GDP.PCAP.CD", "NY.GDP.MKTP.KD.ZG", "FP.CPI.TOTL.ZG"))
    frases = []
    if pop:
        frases.append(f"{esc(nome)} tem {pais_fmt('pessoas', pop)} de habitantes ({ano('SP.POP.TOTL')})" if pop >= 1e6
                      else f"{esc(nome)} tem {nf(pop, 0)} habitantes ({ano('SP.POP.TOTL')})")
    if pib:
        q = p["pos"].get("NY.GDP.MKTP.CD")
        frases.append(f"o PIB foi de {usd_abrev(pib)} em {ano('NY.GDP.MKTP.CD')}" + (f", o {q[0]}º maior do mundo" if q else "")
                      + (f", ou {usd_abrev(pc)} por habitante" if pc else ""))
    lede = "; ".join(frases) + "."
    if cres is not None:
        lede += f" Em {ano('NY.GDP.MKTP.KD.ZG')}, a economia {'cresceu' if cres >= 0 else 'encolheu'} {nf(abs(cres), 1)}%"
        lede += (f" e a inflação foi de {nf(inf, 1)}%." if inf is not None and ano('FP.CPI.TOTL.ZG') == ano('NY.GDP.MKTP.KD.ZG') else ".")
    if p["renda"]:
        lede += f" O Banco Mundial classifica o país como de {p['renda']}."
    eyebrow = f"País · {esc(p['regiao'])}" if p["regiao"] else "País"
    hero = card(f'<span class="eyebrow">{eyebrow}</span><h1>{esc(nome)}: economia em números</h1><p class="lede">{lede}</p>')

    def t(cod, rot, cor, sufixo_pos):
        u = p["ult"].get(cod)
        if not u:
            return ""
        tipo = next(x[2] for x in PAIS_IND if x[0] == cod)
        txt = pais_fmt(tipo, u[1])
        partes = txt.rsplit(" ", 1) if tipo in ("usd", "pessoas") and " " in txt.replace("US$ ", "") else [txt, ""]
        pt = pos_txt(cod, sufixo_pos) if sufixo_pos else ""
        extra = f'<span class="chg flat">● {u[0]}' + (f" · {pt}" if pt else "") + "</span>"
        return tile(rot, partes[0], partes[1] if len(partes) > 1 else "", extra, cor)

    tiles = [x for x in (t("SP.POP.TOTL", "População", "a", "maior"), t("NY.GDP.MKTP.CD", "PIB", "g", "maior"),
                         t("NY.GDP.PCAP.CD", "PIB per capita", "b", "maior"), t("NY.GDP.MKTP.KD.ZG", "Crescimento do PIB", "k", None)) if x]

    # tabela de todos os indicadores, com o Brasil ao lado
    linhas = []
    for cod, rot, tipo, _, expl in PAIS_IND:
        u = p["ult"].get(cod)
        if not u:
            continue
        b = br["ult"].get(cod) if br and br is not p else None
        q = p["pos"].get(cod)
        linhas.append([esc(rot) + (f'<br><span class="small">{esc(expl)}</span>' if expl else ""),
                       f'{pais_curto(tipo, u[1])}<br><span class="small">{u[0]}</span>']
                      + ([f'{pais_curto(tipo, b[1])}<br><span class="small">{b[0]}</span>' if b else "–"] if br and br is not p else [])
                      + [f"{q[0]}º" if q else "–"])
    cabs = ["Indicador", esc(nome)] + (["Brasil"] if br and br is not p else []) + ["No mundo"]
    alinh = ["l", "r"] + (["r"] if br and br is not p else []) + ["r"]
    tab = card(cab("Todos os indicadores", f'<span class="src">Banco Mundial</span>') + tabela(cabs, linhas, alinh) +
               '<p class="small">"No mundo" é a posição entre os países com dado no mesmo ano, do maior para o menor valor. '
               'O ano é o mais recente publicado pelo Banco Mundial para cada indicador.</p>')

    g = [pais_chart(B, p, br, "NY.GDP.MKTP.CD", "PIB", "US$ bilhões", 1e9, compara=False),
         pais_chart(B, p, br, "NY.GDP.MKTP.KD.ZG", "Crescimento do PIB", "% no ano"),
         pais_chart(B, p, br, "FP.CPI.TOTL.ZG", "Inflação ao consumidor", "% no ano"),
         pais_chart(B, p, br, "SL.UEM.TOTL.ZS", "Desemprego", "% da força de trabalho"),
         pais_chart(B, p, br, "NY.GDP.PCAP.CD", "PIB per capita", "US$ mil", 1e3),
         pais_chart(B, p, br, "SP.POP.TOTL", "População", "milhões", 1e6, compara=False, casas=2)]
    g = [x for x in g if x]
    graficos = "".join(colunas(g[k:k + 2]) for k in range(0, len(g), 2))

    comex = ""
    if p["comex"] and p["iso"] != "BRA":
        comex = card(f'<span class="eyebrow">Comércio com o Brasil</span><h2>Comércio entre Brasil e {esc(nome)}</h2>'
                     f'<p>Exportações e importações mês a mês, produtos e evolução desde 2015 no '
                     f'<a href="https://comexemnumeros.com.br/pais/{p["comex"]}/">Comex em Números</a>, com dados do Comex Stat (MDIC).</p>')
    vizinhos = sorted((x for x in P["pais"].values() if x["regiao"] == p["regiao"] and x is not p and pais_val(x, "NY.GDP.MKTP.CD")),
                      key=lambda x: -pais_val(x, "NY.GDP.MKTP.CD"))[:12]
    viz = (card(f'<h2>Outros países: {esc(p["regiao"])}</h2><p>' + " · ".join(f'<a href="{pais_url(x)}">{esc(x["nome"])}</a>' for x in vizinhos) +
                f'</p><p class="small"><a href="{PAISES_URL}">Ver todos os países</a></p>') if vizinhos else "")
    fonte = card('<p class="small">Fonte: Banco Mundial, World Development Indicators (licença CC BY 4.0). Os números em dólar estão em valores '
                 'correntes de cada ano. O Banco Mundial revisa as séries e publica os dados de cada país com atrasos diferentes.</p>')
    corpo = f'{hero}<div class="tiles">{"".join(tiles)}</div>{pais_busca_html(B, "Busque outro país")}{tab}{comex}{graficos}{viz}{fonte}'
    titulo = f"{nome}: PIB, inflação, população e economia"
    desc = (f"{nome} em números: " + (f"PIB de {usd_abrev(pib)}, " if pib else "")
            + (f"{pais_fmt('pessoas', pop)} de habitantes, " if pop and pop >= 1e6 else "")
            + "crescimento, inflação, desemprego e comparação com o Brasil. Dados do Banco Mundial.")
    return pagina(B, pais_url(p), titulo, desc, corpo, PAISES_URL, [(PAISES_URL, "Países"), (None, nome)], noindex=True)


def pais_busca_html(B: Base, rotulo="Busque um país") -> str:
    return card(f'<span class="eyebrow">Busca</span><h2>{rotulo}</h2>'
                '<label class="small" for="bf-busca">Digite o nome do país (sem precisar de acento)</label>'
                '<div class="search"><input id="bf-busca" type="search" autocomplete="off" placeholder="Ex.: Chile, Japão, Estados Unidos" data-indice="/paises/busca.json" aria-controls="bf-res"></div>'
                '<ul id="bf-res" class="busca-res" aria-live="polite"></ul>'
                f'<script src="/assets/busca.js?v={B.d["gerado_em"][:10]}" defer></script>')


def paises_indice(B: Base) -> str:
    itens = []
    for p in sorted(B.paises["pais"].values(), key=lambda p: -(pais_val(p, "NY.GDP.MKTP.CD") or 0)):
        pib = pais_val(p, "NY.GDP.MKTP.CD")
        itens.append([p["nome"], p["regiao"] or "país", pais_url(p), f"PIB de {usd_abrev(pib)}" if pib else "indicadores do Banco Mundial"])
    return json.dumps(itens, ensure_ascii=False, separators=(",", ":"))


def pg_paises(B: Base) -> str:
    P = B.paises
    lista = sorted(P["pais"].values(), key=lambda p: -(pais_val(p, "NY.GDP.MKTP.CD") or 0))
    ref = P["ind"]["NY.GDP.MKTP.CD"]["ref"]
    hero = card('<span class="eyebrow">Mundo</span><h1>Economia dos países em números</h1>'
                f'<p class="lede">PIB, PIB per capita, crescimento, inflação, desemprego, população, comércio exterior e outros indicadores '
                f'de {len(lista)} países, com comparação com o Brasil. Dados do Banco Mundial.</p>')
    linhas = []
    for k, p in enumerate(lista, 1):
        v = lambda c: pais_val(p, c)
        linhas.append([str(k), f'<a href="{pais_url(p)}">{esc(p["nome"])}</a>', pais_curto("usd", v("NY.GDP.MKTP.CD")) if v("NY.GDP.MKTP.CD") else "–",
                       pais_curto("usd", v("NY.GDP.PCAP.CD")) if v("NY.GDP.PCAP.CD") else "–",
                       pais_fmt("pct", v("NY.GDP.MKTP.KD.ZG")) if v("NY.GDP.MKTP.KD.ZG") is not None else "–"])
    tab = card(cab("Todos os países, do maior PIB para o menor", f'<span class="src">último ano de cada país</span>') +
               tabela(["#", "País", "PIB", "Per capita", "Cresc."], linhas, ["r", "l", "r", "r", "r"]) +
               '<p class="small"><a href="/dados/paises.csv" download>Baixar CSV com todos os indicadores e anos</a></p>', "paises-tab")
    por_reg = {}
    for p in lista:
        por_reg.setdefault(p["regiao"] or "Outros", []).append(p)
    regs = card('<h2>Países por região</h2>' + "".join(
        f'<h3 class="sub">{esc(r)}</h3><p>' + " · ".join(f'<a href="{pais_url(p)}">{esc(p["nome"])}</a>' for p in sorted(ps, key=lambda p: p["nome"])) + '</p>'
        for r, ps in sorted(por_reg.items())))
    corpo = f'{hero}{pais_busca_html(B)}{tab}{regs}'
    return pagina(B, PAISES_URL, "Economia dos países: PIB, inflação e população de cada país",
                  f"PIB, PIB per capita, crescimento, inflação, desemprego e população de {len(lista)} países, com comparação com o Brasil. Dados do Banco Mundial.",
                  corpo, PAISES_URL, [(None, "Países")])


def paises_csv(B: Base):
    linhas = []
    for p in sorted(B.paises["pais"].values(), key=lambda p: p["nome"]):
        for cod, rot, _, _, _ in PAIS_IND:
            for a, v in (p["serie"].get(cod) or {}).items():
                linhas.append((p["iso"], p["nome"], cod, rot, a, v))
    B.csvs["paises"] = {"titulo": "Indicadores dos países (Banco Mundial)", "fonte": PAISES_FONTE, "ultimo": "último ano de cada país", "grupo": "Países",
                        "cab": ["ISO3", "País", "Código do indicador", "Indicador", "Ano", "Valor"], "linhas": linhas}


def gerar(dados_path: Path, saida: Path, calendario_path: Path = RAIZ / "data" / "copom_calendario.json", hoje: dt.date | None = None,
          resumos_path: Path = RAIZ / "data" / "copom_resumos.json", bf_path: Path | None = None, mun_path: Path | None = None,
          juros_path: Path | None = None, salarios_path: Path | None = None,
          emprego_path: Path | None = None, transf_path: Path | None = None, divida_path: Path | None = None, paises_path: Path | None = None) -> list:
    dados = json.loads(dados_path.read_text(encoding="utf-8"))
    cal = json.loads(calendario_path.read_text(encoding="utf-8"))
    resumos = json.loads(resumos_path.read_text(encoding="utf-8")) if resumos_path.exists() else {}
    hoje = hoje or dt.datetime.fromisoformat(dados["gerado_em"]).date()
    bf = json.loads(Path(bf_path).read_text(encoding="utf-8")) if bf_path and Path(bf_path).exists() else None
    mun = json.loads(Path(mun_path).read_text(encoding="utf-8")) if mun_path and Path(mun_path).exists() else None
    B = Base(dados, cal, hoje, resumos, bf, mun)
    B.juros = juros_prepara(json.loads(Path(juros_path).read_text(encoding="utf-8"))) if juros_path and Path(juros_path).exists() else None
    _s = json.loads(Path(salarios_path).read_text(encoding="utf-8")) if salarios_path and Path(salarios_path).exists() else None
    B.sal = sal_prepara(_s, B.mun) if _s and _s.get("br") else None
    _e = json.loads(Path(emprego_path).read_text(encoding="utf-8")) if emprego_path and Path(emprego_path).exists() else None
    B.emp = emp_prepara(_e, B.mun) if _e and _e.get("mun") and B.tem_mun else None
    B.fpm = fpm_prepara(Path(transf_path), B.mun, hoje) if transf_path and B.tem_mun else None
    B.divida = divida_prepara(divida_path, B)
    B.paises = paises_prepara(paises_path, RAIZ / "data" / "paises_nomes.json")
    resumos_preparar(B, dados_path.parent / "resumos")
    if saida.exists():
        shutil.rmtree(saida)
    saida.mkdir(parents=True)
    paginas = [("/", pg_inicio(B)), ("/juros/", pg_juros(B))] + ([("/juros/focus/", pg_focus_hist(B))] if B.focus_hist else []) + [ ("/inflacao/", pg_inflacao(B)), ("/calculadora/", pg_calc(B))] + ([(ALUGUEL_URL, pg_aluguel(B))] if B.igpm_m else []) + [ ("/sobre/", pg_sobre(B)), ("/sugestoes/", pg_sugestoes(B)), ("/contato/", pg_contato(B)), ("/privacidade/", pg_privacidade(B)), (LINKS_URL, pg_links(B))]
    if B.sal:
        paginas.append((SAL_URL, pg_sal_hub(B)))
        for c in B.sal["slug"]:
            paginas.append((sal_url(B.sal, c), pg_sal(B, c)))
    if B.tem_emprego:
        paginas.append(("/emprego/", pg_emprego(B)))
        for u in B.uf_lista():
            paginas.append((f"/emprego/{u['slug']}/", pg_uf(B, u)))
    if B.emp:
        paginas.append((EMP_URL, pg_emp_cidades(B)))
        emp_csv(B)
    if B.tem_atividade:
        paginas.append(("/atividade/", pg_atividade(B)))
    if B.tem_ibge:
        paginas.append(("/industria-e-varejo/", pg_ind_var(B)))
    if B.tem_credito:
        paginas.append(("/credito/", pg_credito(B)))
    if B.tem_cambio:
        paginas.append(("/cambio/", pg_cambio(B)))
    if B.tem_externo:
        paginas.append(("/setor-externo/", pg_setor_externo(B)))
    if B.tem_fiscal:
        paginas.append(("/contas-publicas/", pg_fiscal(B)))
    if B.juros:
        paginas.append((JUROS_URL, pg_juros_hub(B)))
        for m in B.juros["mods"].values():
            paginas.append((f"{JUROS_URL}{m['slug']}/", pg_juros_mod(B, m)))
        if B.juros["imob"]:
            paginas.append((f"{JUROS_URL}financiamento-imobiliario/", pg_juros_imob(B)))
        for b in B.juros["bancos"].values():
            paginas.append((f"{JUROS_URL}banco/{b['slug']}/", pg_juros_banco(B, b)))
    extras = []   # páginas escritas na hora (são milhares: não vale guardar todas na memória)
    if B.tem_bf:
        paginas.append(("/bolsa-familia/", pg_bf(B)))
        paginas.append((BF_CAL_URL, pg_bf_cal(B)))
        for a in sorted(B.bf["uf"].values(), key=lambda a: a["nome"]):
            paginas.append((f"/bolsa-familia/{a['slug']}/", pg_bf_uf(B, a)))
        for m in sorted(B.bf["mun"].values(), key=lambda m: (m["uf_slug"], m["slug"])):
            c = f"/bolsa-familia/{m['uf_slug']}/{m['slug']}/"
            escrever(saida, c, pg_bf_mun(B, m))
            extras.append(c)
        escrever(saida, "/bolsa-familia/busca.json", bf_indice(B))
        B.csvs["bolsa-familia-municipios"] = {"titulo": "Bolsa Família por município e mês (famílias, pessoas quando disponíveis e valor repassado)", "fonte": B.bf["fonte"], "ultimo": mes_curto(B.bf["ult"]),
                                              "grupo": "Bolsa Família", "cab": ["Código IBGE", "Município", "UF", "Mês", "Famílias beneficiárias", "Pessoas beneficiárias", "Valor repassado (R$)"],
                                              "linhas": bf_painel_csv(B)}
    if B.paises:
        paginas.append((PAISES_URL, pg_paises(B)))
        for p in sorted(B.paises["pais"].values(), key=lambda p: p["slug"]):
            paginas.append((pais_url(p), pg_pais(B, p)))
        escrever(saida, "/paises/busca.json", paises_indice(B))
        paises_csv(B)
    B.rel = None
    if B.tem_mun:
        import relatorio_site
        rel_urls, rel_pdfs = relatorio_site.gerar(saida, {c: B.mun["mun"][c] for c in B.mun["fichas"]}, mun_url, dados["gerado_em"][:10], GOAT,
                                                  FONTES_GOOGLE, BASE, dados=(Path(mun_path).parent if mun_path else RAIZ / "data"))
        if rel_urls:
            feitos = set(rel_urls)
            B.rel = {"pdf": {x[2]: x[1] for x in rel_pdfs}, "card": relatorio_site.card_link,
                     "cods": {c for c in B.mun["fichas"] if mun_url(B.mun["mun"][c]) + relatorio_site.REL_URL in feitos}}
            # os relatórios ficam no ar, com noindex, e fora do sitemap
        paginas.append(("/municipios/", pg_mun_hub(B)))
        for a in sorted(B.mun["uf"].values(), key=lambda a: a["nome"]):
            if a["fichas"]:
                paginas.append((f"/municipios/{a['slug']}/", pg_mun_uf(B, a)))
        for c in B.mun["fichas"]:
            m = B.mun["mun"][c]
            escrever(saida, mun_url(m), pg_mun(B, m))
            extras.append(mun_url(m))
        escrever(saida, "/municipios/busca.json", mun_indice(B))
        mun_csvs(B)
    if B.fpm:
        paginas.append((FPM_URL, pg_fpm(B)))
        for c in B.fpm["fichas"]:
            m = B.mun["mun"][c]
            escrever(saida, fpm_url(m), pg_fpm_mun(B, m))
            extras.append(fpm_url(m))
        escrever(saida, f"{FPM_URL}busca.json", fpm_indice(B))
        fpm_csv(B)
    for a in B.ranking():
        paginas.append((f"/inflacao/{a['slug']}/", pg_area(B, a)))
    paginas.append(("/resumo/", pg_resumos(B)))
    for tipo in ("semana", "mes"):
        for s in B.resumos_pub[tipo]:
            paginas.append((resumo_url(s), pg_resumo(B, s)))
            if resumo_png(B, s).exists():   # a imagem vai ao lado da página: /resumo/<tipo>/<chave>/card.png
                (saida / resumo_url(s).strip("/")).mkdir(parents=True, exist_ok=True)
                shutil.copy(resumo_png(B, s), saida / resumo_url(s).strip("/") / "card.png")
                ig = resumo_png(B, s).with_name(resumo_png(B, s).stem + "-instagram.png")
                if ig.exists():
                    shutil.copy(ig, saida / resumo_url(s).strip("/") / "card-instagram.png")
    paginas.append(("/sumario/", pg_sumario(B, {c for c, _ in paginas} | {"/dados/", "/resumo/"})))
    paginas.append(("/dados/", pg_dados(B)))  # por último: lista os CSV de todos os gráficos já montados
    for caminho, conteudo in paginas:
        if caminho in TEMAS_PAGINAS:
            conteudo = temas_postar(B, saida, caminho, conteudo)
        escrever(saida, caminho, conteudo)
    for slug, c in B.csvs.items():
        (saida / "dados").mkdir(exist_ok=True)
        (saida / "dados" / f"{slug}.csv").write_bytes(csv_texto(c["cab"], c["linhas"]).encode("utf-8"))
    escrever(saida, "/404.html", pg_404(B))
    (saida / "busca-geral.json").write_text(busca_geral(B, paginas), encoding="utf-8")
    # arquivos estáticos
    (saida / "assets").mkdir(exist_ok=True)
    v = dados["gerado_em"][:10]
    for nome in ("radar.js", "relatorio.js", "relatorio.css", "estilo.css", "calc.js", "aluguel.js", "graficos.js", "busca.js", "familia.js", "familia-graficos.js", "familia-compartilhar.js", "familia-busca.js"):
        shutil.copy(SITE / nome, saida / "assets" / nome)
    shutil.copy(SITE / "favicon.svg", saida / "favicon.svg")
    if not desenhar_og(B, saida / "assets" / "og.png"):          # sem Pillow, usa a imagem pronta
        shutil.copy(SITE / "og.png", saida / "assets" / "og.png")
    (saida / "CNAME").write_text(DOMINIO + "\n", encoding="utf-8")
    (saida / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE}/sitemap.xml\n", encoding="utf-8")
    (saida / "ads.txt").write_text(f"google.com, {ADSENSE_CLIENT.removeprefix('ca-')}, DIRECT, f08c47fec0942fa0\n", encoding="utf-8")
    (saida / "llms.txt").write_text(LLMS_TXT.replace("__BASE__", BASE), encoding="utf-8")
    extras_set = set(extras)
    prio = {"/": "1.0", "/juros/": "0.9", "/emprego/": "0.9", "/atividade/": "0.9", "/cambio/": "0.9", "/contas-publicas/": "0.9", "/credito/": "0.9", "/industria-e-varejo/": "0.9", "/setor-externo/": "0.9", "/bolsa-familia/": "0.9", "/municipios/": "0.8", "/inflacao/": "0.9", "/calculadora/": "0.8", "/calculadora/reajuste-de-aluguel/": "0.8", "/dados/": "0.5", "/sobre/": "0.3", "/sugestoes/": "0.2", "/contato/": "0.2", "/privacidade/": "0.2"}
    todos = [c for c, h in paginas if 'name="robots" content="noindex' not in h[:3000]] + extras
    urls = "".join(f"<url><loc>{BASE}{c}</loc><lastmod>{v}</lastmod><priority>{prio.get(c, '0.4' if c in extras_set else '0.6')}</priority></url>" for c in todos)
    (saida / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + urls + "</urlset>\n", encoding="utf-8")
    return todos


_TIPO_BUSCA = {"resumo": "resumo", "inflacao": "inflação", "emprego": "emprego", "municipios": "municípios", "bolsa-familia": "Bolsa Família", "dados": "dados", "paises": "país"}


def busca_geral(B: Base, paginas: list) -> str:
    """Índice da busca do cabeçalho (familia-busca.js): [título, endereço, tipo], do mais procurado para o menos."""
    itens = []
    for caminho, html_pg in paginas:
        m = re.search(r"<title>(.*?)</title>", html_pg, re.S)
        if not m:
            continue
        titulo = html.unescape(m.group(1)).split(" | ")[0].strip()
        itens.append([titulo, caminho, _TIPO_BUSCA.get(caminho.strip("/").split("/")[0], "página")])
    if B.tem_mun:
        for m in sorted((B.mun["mun"][c] for c in B.mun["fichas"]), key=lambda m: -(m.get("pop") or 0)):
            itens.append([f'{m["nome"]} ({m["sigla"]})', mun_url(m), "município", "pib prefeitura populacao cidade"])
    if B.tem_bf:
        for m in sorted(B.bf["mun"].values(), key=lambda m: -(m.get("fam") or m.get("pop") or 0)):
            itens.append([f'Bolsa Família em {m["nome"]} ({m["sigla"]})', f"/bolsa-familia/{m['uf_slug']}/{m['slug']}/", "Bolsa Família"])
    return json.dumps(itens, ensure_ascii=False, separators=(",", ":"))


# ---------------------------------------------------------------- Sumário: o que tem em cada aba
# Grupos na ordem de quem chega: primeiro o bolso e a cidade, depois juros, trabalho, ritmo da economia e governo.
# Cada item: (caminho, título, o que responde, quando atualiza). Só aparece se a página existir.
SUMARIO = [
    ("No seu bolso", "Preços, juros que você paga, dólar e correção de valores", [
        ("/inflacao/", "Inflação (IPCA)", "Quanto os preços subiram no mês e em 12 meses, no Brasil e em 16 regiões, e o que mais pesou: alimentos, energia, combustível.", "todo mês"),
        ("/juros-dos-bancos/", "Juros dos bancos", "Quanto cada banco cobra no cheque especial, cartão, empréstimo pessoal, consignado e financiamento de imóvel e carro.", "toda semana"),
        ("/cambio/", "Dólar", "A cotação do dólar, a variação no dia, no ano e em 12 meses, e o que o mercado espera.", "todo dia útil"),
        ("/calculadora/", "Calculadora do IPCA", "Corrija um valor pelo IPCA, INPC, IGP-M ou IGP-DI entre dois meses quaisquer.", "todo mês"),
        ("/calculadora/reajuste-de-aluguel/", "Reajuste de aluguel", "Quanto sobe o aluguel no aniversário do contrato, pelo IGP-M, IPCA, INPC ou IGP-DI.", "todo mês"),
    ]),
    ("Na sua cidade", "Dados de cada município, com busca pelo nome", [
        ("/municipios/", "Sua cidade: PIB e contas", "População, PIB, de onde vem e para onde vai o dinheiro da prefeitura e quanto ela deve.", "todo ano"),
        ("/bolsa-familia/", "Bolsa Família por cidade", "Quantas famílias recebem e quanto foi pago em cada município e estado.", "todo mês"),
        ("/bolsa-familia/calendario/", "Calendário do Bolsa Família", "Quando cai o pagamento de cada mês pelo final do NIS, com o calendário do ano e a previsão do próximo.", "quando o governo divulga"),
        ("/fpm/", "FPM por município", "Quanto cada prefeitura recebe do Fundo de Participação dos Municípios, a cada repasse.", "a cada 10 dias"),
        ("/emprego/cidades/", "Empregos por cidade", "Quantas vagas com carteira cada município criou ou fechou em 12 meses, e em quais setores.", "todo mês"),
    ]),
    ("Trabalho e salário", "Desemprego, vagas e quanto paga cada profissão", [
        ("/emprego/", "Emprego e desemprego", "A taxa de desocupação no Brasil e em cada estado e as vagas formais criadas no mês.", "todo mês"),
        ("/salarios/", "Salário por profissão", "O salário de contratação de mais de 2 mil profissões, por estado e cidade.", "todo mês"),
    ]),
    ("Juros e mercado", "Selic, Copom, expectativas e crédito", [
        ("/juros/", "Selic e Copom", "A Selic hoje, o calendário e as atas do Copom e o que o mercado espera no Boletim Focus.", "a cada reunião e toda semana"),
        ("/juros/focus/", "Histórico do Boletim Focus", "Como as projeções para IPCA, Selic, PIB e dólar mudaram semana a semana.", "toda semana"),
        ("/credito/", "Crédito e inadimplência", "Juros médios, endividamento e inadimplência das famílias.", "todo mês"),
    ]),
    ("Ritmo da economia", "Produção, consumo e crescimento", [
        ("/atividade/", "PIB e IBC-Br", "Quanto a economia cresceu no trimestre e o termômetro mensal do Banco Central.", "todo mês e todo trimestre"),
        ("/industria-e-varejo/", "Indústria e varejo", "Produção das fábricas e vendas do comércio, mês a mês.", "todo mês"),
    ]),
    ("Governo e Brasil no mundo", "Contas do governo, contas externas e comparação com outros países", [
        ("/contas-publicas/", "Contas públicas", "Resultado das contas do governo e a dívida pública.", "todo mês"),
        ("/setor-externo/", "Setor externo", "Balança comercial, reservas internacionais e investimento estrangeiro.", "todo mês"),
        ("/paises/", "Países", "PIB, inflação, desemprego e outros indicadores de mais de 200 países, comparados com o Brasil.", "todo ano"),
    ]),
    ("Para acompanhar e baixar", "Resumos prontos, dados e método", [
        ("/resumo/", "Resumos", "O resumo da semana (Boletim Focus) e o do mês (inflação), com imagem e texto para compartilhar.", "toda semana e todo mês"),
        ("/dados/", "Dados em CSV", "Todas as tabelas e gráficos do site para baixar.", "a cada atualização"),
        ("/sobre/", "Como funciona", "De onde vem cada número e como é calculado.", ""),
    ]),
]


def pg_sumario(B: Base, existentes: set) -> str:
    hero = card('<span class="eyebrow">Sumário</span><h1>O que você encontra no Economia em Números</h1>'
                '<p class="lede">O site tem muita coisa. Aqui está cada aba, separada por assunto, com o que ela responde e de quanto em quanto tempo '
                'os números mudam. Tudo vem de fontes oficiais e se atualiza sozinho.</p>'
                '<p class="small">Atalhos: ' + " · ".join(f'<a href="#s{k}">{esc(g)}</a>' for k, (g, _, _) in enumerate(SUMARIO, 1)) + "</p>")
    grupos = []
    for k, (grupo, sub, itens) in enumerate(SUMARIO, 1):
        cartoes = [f'<li><a href="{cam}"><span class="cont-tag">{("Atualiza " + esc(quando)) if quando else "Método"}</span>'
                   f'<b>{esc(tit)}</b><span class="cont-d">{esc(desc)}</span></a></li>'
                   for cam, tit, desc, quando in itens if cam in existentes]
        if cartoes:
            grupos.append(card(f'<h2 id="s{k}">{esc(grupo)}</h2><p class="small">{esc(sub)}</p><ul class="cont-grid">{"".join(cartoes)}</ul>'))
    return pagina(B, "/sumario/", "Sumário: o que tem em cada aba do Economia em Números",
                  "Guia do site: inflação, juros dos bancos, dólar, dados da sua cidade, Bolsa Família, FPM, emprego, salários, Selic, PIB, contas públicas e mais.",
                  hero + "".join(grupos), "/sumario/", [(None, "Sumário")])


# ---------------------------------------------------------------- Temas para postar (X, Instagram, LinkedIn)
# Em cada aba, uma caixa recolhida com posts prontos, feitos a partir dos números da própria página (abertura e quadros).
# Como sai da página já gerada, muda sozinha a cada atualização de dados, junto com a imagem (post.png e post-instagram.png).
TEMAS_PAGINAS = ("/inflacao/", "/juros/", "/cambio/", "/emprego/", "/salarios/", "/credito/", "/atividade/", "/industria-e-varejo/",
                 "/setor-externo/", "/contas-publicas/", "/bolsa-familia/", "/bolsa-familia/calendario/", "/municipios/", "/fpm/", "/paises/", "/juros-dos-bancos/")
_RE_FRASE = re.compile(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ0-9])")


def _txt(h: str) -> str:
    """HTML -> texto corrido."""
    t = html.unescape(re.sub(r"<[^>]+>", "", h))
    t = re.sub(r"\s+", " ", t).strip()
    return t.replace(" %", "%")


def _tiles_da_pagina(pg: str) -> tuple[list, str | None]:
    """Quadros (rótulo, valor, observação) e o trecho HTML da faixa de quadros."""
    m = re.search(r'<div class="tiles">(?:\s*<(div|a) class="tile[^"]*"[^>]*>.*?</\1>)*\s*</div>', pg, re.S)
    if not m:
        return [], None
    itens = []
    for t in re.finditer(r'<(?:div|a) class="tile[^"]*"[^>]*><span class="lbl">(.*?)</span><span class="val">(.*?)</span>(.*?)</(?:div|a)>', m.group(0), re.S):
        rot, val, extra = _txt(t.group(1)), _txt(t.group(2)), _txt(t.group(3)).lstrip("●▲▼ ").strip()
        if rot and val and val != "–":
            itens.append((rot, val, extra))
    return itens, m.group(0)


def _x(texto: str, url: str) -> str:
    """Post do X: frase + link, dentro de 280 caracteres (link conta 23). Sem hashtags."""
    corpo = texto if len(texto) <= LIMITE_X - PESO_LINK_X - 2 else texto[:LIMITE_X - PESO_LINK_X - 3].rsplit(" ", 1)[0] + "…"
    return f"{corpo}\n\n{url}"


_RE_META = re.compile(r"página|\bVeja\b|\bBusque\b|Aqui estão|\bAqui\b", re.I)


def _lista_pt(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " e " + xs[-1]


def temas_extra(B: Base, caminho: str) -> tuple[list[str], list]:
    """Temas a mais (frases) e números para a imagem, tirados dos dados de cada aba. Falhou, fica sem: a abertura basta."""
    frases, nums = [], []
    try:
        if caminho == "/inflacao/":
            c = B.comp
            if c and c.get("subs"):
                mes = mes_nome(c["mes"]).split(" de ")[0]
                sobe = [x for x in sorted(c["subs"], key=lambda x: -(x["imp"] or 0)) if (x["imp"] or 0) > 0][:3]
                cai = [x for x in sorted(c["subs"], key=lambda x: (x["imp"] or 0)) if (x["imp"] or 0) < 0][:3]
                if sobe:
                    frases.append(f"O que mais pesou na inflação de {mes}: " + _lista_pt([f"{x['nome'].lower()} ({sinal(x['v'], 1)}%)" for x in sobe]) + ".")
                if cai:
                    frases.append(f"O que mais aliviou o bolso em {mes}: " + _lista_pt([f"{x['nome'].lower()} ({sinal(x['v'], 1)}%)" for x in cai]) + ".")
            rk = B.ranking()
            if len(rk) >= 2:
                k = B.ref_areas
                frases.append(f"Inflação em 12 meses nas 16 áreas do IBGE: a maior é a de {rk[0]['nome']} ({pct(rk[0]['acum12'][k], 2)}), "
                              f"e a menor, a de {rk[-1]['nome']} ({pct(rk[-1]['acum12'][k], 2)}).")
        elif caminho == "/juros/":
            nums.append(("Meta da Selic", f"{pct(B.selic, 2)} ao ano", f"desde {data_br(B.selic_desde)}", None))
            p = B.proxima()
            if p:
                frases.append(f"Próxima reunião do Copom: {p['ini'].day} e {p['fim'].day} de {MESES[p['fim'].month - 1]}. A Selic está em {pct(B.selic, 2)} ao ano.")
                nums.append(("Próximo Copom", f"{p['ini'].day} e {p['fim'].day}/{p['fim'].month:02d}", "", None))
            f = B.focus or {}
            sel = sorted((i for i in f.get("itens", []) if i["indicador"] == "Selic"), key=lambda i: i["ano"])[:2]
            if sel:
                frases.append("O mercado espera a Selic em " + _lista_pt([f"{pct(i['mediana'], 2)} no fim de {i['ano']}" for i in sel])
                              + " (mediana do Boletim Focus).")
                for i in sel:
                    nums.append((f"Selic no fim de {i['ano']} (Focus)", pct(i["mediana"], 2), "", None))
        elif caminho == "/emprego/":
            ufs = B.uf_lista()
            if len(ufs) >= 2:
                frases.append(f"Desemprego por estado: {ufs[0]['nome']} tem a maior taxa ({pct(ufs[0]['taxa'], 1)}), "
                              f"e {ufs[-1]['nome']}, a menor ({pct(ufs[-1]['taxa'], 1)}).")
        elif caminho == "/salarios/":
            S = B.sal
            br = S["br"]
            mais = max(br, key=lambda c: br[c][0])
            alto = max((c for c in br if br[c][0] >= 200), key=lambda c: br[c][2])
            frases.append(f"A profissão que mais contratou com carteira assinada em 12 meses foi {sal_min(sal_nome(S, mais))}: "
                          f"{nf(br[mais][0], 0)} admissões, com salário mediano de R$ {nf(br[mais][2], 0)}.")
            frases.append(f"O maior salário de contratação (entre profissões com pelo menos 200 admissões) é o de {sal_min(sal_nome(S, alto))}: "
                          f"R$ {nf(br[alto][2], 0)} de mediana.")
            nums += [("Mais contratada", sal_nome(S, mais), f"R$ {nf(br[mais][2], 0)} de mediana", None),
                     ("Maior salário (mediana)", f"R$ {nf(br[alto][2], 0)}", sal_nome(S, alto), None)]
    except Exception as e:  # um tema a menos não pode derrubar a página
        print("  aviso: temas extras de", caminho, repr(e)[:150])
    return frases, nums


def temas_postar(B: Base, saida: Path, caminho: str, pg: str) -> str:
    """Põe na página a caixa "Temas para postar" e gera as imagens. Sem número na abertura, a página fica como está."""
    h1 = re.search(r"<h1>(.*?)</h1>", pg, re.S)
    lede = re.search(r'<p class="lede">(.*?)</p>', pg, re.S)
    if not h1 or not lede:
        return pg
    titulo, abertura = _txt(h1.group(1)), _txt(lede.group(1))
    frases = [f for f in _RE_FRASE.split(abertura) if re.search(r"\d", f) and not _RE_META.search(f)]
    extra, nums_extra = temas_extra(B, caminho)
    frases += extra
    if not frases:
        return pg
    tiles, faixa = _tiles_da_pagina(pg)
    url = BASE + caminho
    fonte = next((f for pre, f in FONTE_CITAR if caminho.startswith(pre)), "dados oficiais")
    curto = titulo.split(":")[0].strip()
    linhas = [f"• {r}: {v}" + (f" ({e})" if e and len(e) < 40 else "") for r, v, e in tiles[:5]]
    abertura = " ".join([f for f in _RE_FRASE.split(abertura) if not _RE_META.search(f)] + extra)
    longo = f"{curto}\n\n{abertura}" + ("\n\n" + "\n".join(linhas) if linhas else "") + f"\n\nFonte: {fonte}.\nVeja os dados completos e o histórico: {url}"
    ig = (f"{curto}\n\n{abertura}" + ("\n\n" + "\n".join(linhas) if linhas else "")
          + f"\n\nFonte: {fonte}. Dados completos em {DOMINIO}{caminho.rstrip('/')}\n\nLink na bio.")
    # imagem: título curto, até 4 quadros e a fonte
    tem_img = False
    numeros = [(r, v, e if len(e) < 34 else "", None) for r, v, e in tiles[:4]] or nums_extra[:4]
    if numeros:
        try:
            tem_img = gera_card(saida / caminho.strip("/") / "post.png", "Economia em Números", PORTAIS["economia"][2], curto,
                                numeros, None, None,
                                f"Fonte: {fonte} · {DOMINIO}{caminho}")
        except Exception as e:  # imagem é um extra: sem ela, os textos continuam
            print("  aviso: imagem do post de", caminho, repr(e)[:120])
    estilo = "width:100%;font:inherit;font-size:.9rem;padding:10px;border-radius:8px;border:1px solid rgba(128,128,128,.4);background:transparent;color:inherit"
    nome = "economia-em-numeros-" + (caminho.strip("/").replace("/", "-") or "inicio")

    def area(i, txt, rows):
        return f'<textarea id="{i}" class="fam-post" readonly rows="{rows}" style="{estilo}">{esc(txt)}</textarea>'

    def copiar(i, rot):
        return f'<button type="button" class="fam-btn" data-copiar="{i}"><span>{rot}</span></button>'

    img = ""
    if tem_img:
        img = (f'<h3>Imagem</h3><img src="post.png" alt="{esc(curto)}: números atuais" width="1200" height="630" loading="lazy" '
               'style="display:block;width:100%;height:auto;border-radius:8px;border:1px solid rgba(128,128,128,.3)">'
               f'<div style="margin-top:8px"><a class="fam-btn" href="post.png" download="{nome}.png" style="text-decoration:none"><span>Baixar imagem (X e LinkedIn)</span></a> '
               f'<a class="fam-btn" href="post-instagram.png" download="{nome}-instagram.png" style="text-decoration:none"><span>Baixar imagem do Instagram</span></a></div>')
    temas = []
    for k, f in enumerate(frases[:6], 1):
        i = "post-x" if k == 1 else f"post-x-{k}"
        tx = _x(f, url)
        pub = "" if k == 1 else (f' <a class="fam-btn" href="https://x.com/intent/tweet?text={html.escape(urllib_quote(tx))}" target="_blank" rel="noopener" '
                                 'style="text-decoration:none"><span>Publicar no X</span></a>')
        temas.append(f'<h3>Tema {k} · X</h3>{area(i, tx, 4)}<div style="margin-top:6px">{copiar(i, "Copiar texto")}{pub} '
                     '<span class="small" data-copiar-msg aria-live="polite"></span></div>')
    caixa = card('<details class="compartilhe temas-postar"><summary><h2>Temas para postar</h2></summary>'
                 '<p class="small">Textos prontos com os números desta página, refeitos a cada atualização dos dados. '
                 'Um tema por frase para o X; o post completo serve para o LinkedIn, o Instagram, o WhatsApp e o e-mail.</p>'
                 + img + "".join(temas)
                 + f'<h3>LinkedIn (post completo)</h3>{area("post", longo, 12)}<div style="margin-top:6px">{copiar("post", "Copiar texto do LinkedIn")} '
                   '<span class="small" data-copiar-msg aria-live="polite"></span></div>'
                 + f'<h3>Instagram (legenda)</h3>{area("post-ig", ig, 10)}<div style="margin-top:6px">'
                   + (f'<button type="button" class="fam-btn" hidden data-compartilhar-ig="post-instagram.png" data-nome="{nome}-instagram.png"><span>Compartilhar no Instagram</span></button> ' if tem_img else "")
                   + copiar("post-ig", "Copiar legenda") + ' <span class="small" data-copiar-msg aria-live="polite"></span></div>'
                 + '</details>')
    if faixa:
        pg = pg.replace(faixa, faixa + caixa, 1)
    else:
        pg = pg.replace("</main>", caixa + "</main>", 1)
    if tem_img:  # a prévia do link passa a ser a imagem com os números do dia
        pg = re.sub(r'(<meta property="og:image" content=")[^"]*(")', lambda m: m.group(1) + url + "post.png" + m.group(2), pg, count=1)
    return pg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dados", default=str(RAIZ / "data" / "dados.json"))
    ap.add_argument("--saida", default=str(RAIZ / "docs"))
    ap.add_argument("--calendario", default=str(RAIZ / "data" / "copom_calendario.json"))
    ap.add_argument("--bolsa-familia", default=str(RAIZ / "data" / "bolsa_familia.json"))
    ap.add_argument("--municipios", default=str(RAIZ / "data" / "municipios.json"))
    ap.add_argument("--juros", default=str(RAIZ / "data" / "juros.json"))
    ap.add_argument("--salarios", default=str(RAIZ / "data" / "salarios.json"))
    ap.add_argument("--emprego-municipios", default=str(RAIZ / "data" / "emprego_mun.json"))
    ap.add_argument("--transferencias", default=str(RAIZ / "data" / "transferencias"))
    ap.add_argument("--dividas", default=str(RAIZ / "data" / "dividas.json"))
    ap.add_argument("--paises", default=str(RAIZ / "data" / "paises.json"))
    a = ap.parse_args()
    caminhos = gerar(Path(a.dados), Path(a.saida), Path(a.calendario), bf_path=Path(a.bolsa_familia), mun_path=Path(a.municipios), juros_path=Path(a.juros),
                     salarios_path=Path(a.salarios), emprego_path=Path(a.emprego_municipios), transf_path=Path(a.transferencias), divida_path=Path(a.dividas), paises_path=Path(a.paises))
    print(f"{len(caminhos)} páginas geradas em {a.saida}")


if __name__ == "__main__":
    main()
