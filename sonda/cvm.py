"""Dados abertos da CVM: cadastro, tickers, balanços (ITR/DFP), documentos (IPE) e acionistas (FRE).

Saídas em data/:
  empresas.json      {cnpj: {cd_cvm, nome, nome_social, setor, situacao, tickers: [{ticker, classe, segmento}]}}
  balancos.json.gz   {cnpj: {"fin": bool, "q": {fim_do_trimestre: {conta: valor em R$}}, "bal": {data: {...}}, "acoes": {data: {...}}}}
  documentos.json.gz {cnpj: [[data_entrega, categoria, tipo, especie, assunto, link], ...]}   (fatos relevantes, comunicados, avisos)
  acionistas.json    {cnpj: {"data", "lista": [{nome, tipo, doc, on, pn, total, controlador}]}}
Uso: python scripts/cvm.py
"""
from __future__ import annotations

import datetime as dt
import re
from collections import defaultdict

from comum import CVM, DADOS, baixa, csv_do_zip, grava_json, le_json, log, nomes_zip, num

HOJE = dt.date.today()
CATEGORIAS_DOC = {"Fato Relevante", "Comunicado ao Mercado", "Aviso aos Acionistas"}


# ---------------------------------------------------------------- cadastro e tickers
def empresas() -> dict:
    import csv
    import io
    cad = {}
    txt = baixa(f"{CVM}/CAD/DADOS/cad_cia_aberta.csv").decode("latin-1")
    for r in csv.DictReader(io.StringIO(txt), delimiter=";"):
        if r["SIT"] != "ATIVO":
            continue
        cad[r["CNPJ_CIA"]] = {"cd_cvm": r["CD_CVM"], "nome": (r["DENOM_COMERC"] or r["DENOM_SOCIAL"]).strip(),
                              "nome_social": r["DENOM_SOCIAL"].strip(), "setor": r["SETOR_ATIV"].strip(), "situacao": r["SIT_EMISSOR"].strip(),
                              "tickers": []}
    vistos = {}
    for ano in (HOJE.year, HOJE.year - 1):
        try:
            z = baixa(f"{CVM}/DOC/FCA/DADOS/fca_cia_aberta_{ano}.zip")
        except FileNotFoundError:
            continue
        melhor = {}
        for r in csv_do_zip(z, f"fca_cia_aberta_valor_mobiliario_{ano}.csv"):
            chave = (r["Data_Referencia"], int(r["Versao"] or 0))
            if chave > melhor.get(r["CNPJ_Companhia"], ("", -1)):
                melhor[r["CNPJ_Companhia"]] = chave
        for r in csv_do_zip(z, f"fca_cia_aberta_valor_mobiliario_{ano}.csv"):
            cnpj, tk = r["CNPJ_Companhia"], r["Codigo_Negociacao"].strip().upper()
            if (r["Data_Referencia"], int(r["Versao"] or 0)) != melhor[cnpj] or cnpj not in cad or not tk:
                continue
            if r["Mercado"] != "Bolsa" or r["Data_Fim_Negociacao"] or r["Valor_Mobiliario"] not in ("Ações Ordinárias", "Ações Preferenciais", "Units"):
                continue
            if tk in vistos:
                continue
            vistos[tk] = cnpj
            classe = {"Ações Ordinárias": "ON", "Ações Preferenciais": "PN", "Units": "UNIT"}[r["Valor_Mobiliario"]]
            cad[cnpj]["tickers"].append({"ticker": tk, "classe": classe, "segmento": r["Segmento"].strip()})
    out = {c: e for c, e in cad.items() if e["tickers"]}
    log(f"empresas com ações na bolsa: {len(out)} ({len(vistos)} tickers)")
    return out


# ---------------------------------------------------------------- balanços
def _conta_lucro(linhas):
    """(código do lucro do período, código do lucro atribuído à controladora) pela descrição."""
    lucro = atrib = None
    for cod, ds in linhas:
        d = ds.lower()
        if cod.count(".") == 1 and "lucro" in d and ("período" in d or "periodo" in d or "exercício" in d):
            lucro = lucro or cod
    if lucro:
        for cod, ds in linhas:
            if cod.startswith(lucro + ".") and "controladora" in ds.lower():
                atrib = atrib or cod
    return lucro, atrib


def balancos(emp: dict) -> dict:
    """Valores trimestrais (DRE e D&A, por diferença do acumulado no ano) e saldos de balanço, de ITR e DFP."""
    alvo = set(emp)
    # acumulado: (cnpj, dt_ini, dt_fim) -> {conta: valor}; balanço: (cnpj, dt_refer) -> {...}
    acum = defaultdict(dict)
    saldos = defaultdict(dict)
    acoes = {}
    fin = {}
    versao = {}

    def pega(z, nome, tipo, anual):
        cons = {}
        if nome not in nomes_zip(z):
            return cons
        for r in csv_do_zip(z, nome):
            if r["CNPJ_CIA"] not in alvo or r["ORDEM_EXERC"] != "ÚLTIMO":
                continue
            k = (r["CNPJ_CIA"], r["DT_REFER"])
            v = int(r["VERSAO"] or 0)
            if v < versao.get((tipo, anual) + k, -1):
                continue
            if v > versao.get((tipo, anual) + k, -1):
                versao[(tipo, anual) + k] = v
                cons.pop(k, None)
            cons.setdefault(k, []).append(r)
        return cons

    for ano in range(HOJE.year - 3, HOJE.year + 1):
        for doc, anual in (("DFP", True), ("ITR", False)):
            if anual and ano == HOJE.year:
                continue
            try:
                z = baixa(f"{CVM}/DOC/{doc}/DADOS/{doc.lower()}_cia_aberta_{ano}.zip", timeout=600)
            except FileNotFoundError:
                log(f"  {doc} {ano}: não publicado")
                continue
            pre = f"{doc.lower()}_cia_aberta_"
            for dem in ("DRE", "BPA", "BPP", "DFC_MI"):
                por = {}
                for esc in ("con", "ind"):
                    for k, rows in pega(z, f"{pre}{dem}_{esc}_{ano}.csv", f"{dem}_{esc}", anual).items():
                        por.setdefault(k, rows)   # consolidado primeiro; individual só se não houver consolidado
                for (cnpj, dref), rows in por.items():
                    mult = 1000.0 if rows[0]["ESCALA_MOEDA"].upper() == "MIL" else 1.0
                    if dem == "DRE":
                        d301 = next((r["DS_CONTA"] for r in rows if r["CD_CONTA"] == "3.01"), "")
                        fin[cnpj] = not d301.lower().startswith("receita de venda")
                        grupos = defaultdict(list)
                        for r in rows:
                            grupos[(r["DT_INI_EXERC"], r["DT_FIM_EXERC"])].append(r)
                        for (ini, fim), rr in grupos.items():
                            linhas = [(r["CD_CONTA"], r["DS_CONTA"]) for r in rr]
                            lucro, atrib = _conta_lucro(linhas)
                            val = {r["CD_CONTA"]: num(r["VL_CONTA"]) for r in rr}
                            reg = acum[(cnpj, ini, fim)]
                            reg["receita"] = (val.get("3.01") or 0) * mult
                            if not fin[cnpj]:
                                reg["ebit"] = (val.get("3.05") or 0) * mult
                            if lucro:
                                reg["lucro"] = (val.get(lucro) or 0) * mult
                                reg["lucro_ctrl"] = (val.get(atrib) if atrib else val.get(lucro) or 0) * mult
                    elif dem == "DFC_MI":
                        grupos = defaultdict(list)
                        for r in rows:
                            grupos[(r["DT_INI_EXERC"], r["DT_FIM_EXERC"])].append(r)
                        for (ini, fim), rr in grupos.items():
                            da = sum(abs(num(r["VL_CONTA"]) or 0) for r in rr if r["CD_CONTA"].startswith("6.01.01.")
                                     and re.search(r"deprecia|amortiza|exaust", r["DS_CONTA"], re.I)
                                     and not re.search(r"custo.{0,20}(capta|transa)|ágio|agio|juros|arrendamento financeiro", r["DS_CONTA"], re.I))
                            acum[(cnpj, ini, fim)]["da"] = da * mult
                    else:
                        reg = saldos[(cnpj, dref)]
                        val = {r["CD_CONTA"]: (num(r["VL_CONTA"]) or 0) * mult for r in rows}
                        ds = {r["CD_CONTA"]: r["DS_CONTA"].lower() for r in rows}
                        if dem == "BPA":
                            reg["ativo"] = val.get("1", 0)
                            reg["caixa"] = val.get("1.01.01", 0) + val.get("1.01.02", 0)
                        else:
                            pl = next((c for c in val if c.count(".") == 1 and ds[c].startswith("patrimônio líquido")), None)
                            if pl:
                                reg["pl"] = val[pl]
                                nc = next((c for c in val if c.startswith(pl + ".") and "não controladores" in ds[c]), None)
                                reg["pl_ctrl"] = val[pl] - (val.get(nc, 0) if nc else 0)
                            reg["divida"] = val.get("2.01.04", 0) + val.get("2.02.01", 0)
            if "composicao_capital" in " ".join(nomes_zip(z)):
                for r in csv_do_zip(z, f"{pre}composicao_capital_{ano}.csv"):
                    if r["CNPJ_CIA"] in alvo:
                        acoes[(r["CNPJ_CIA"], r["DT_REFER"])] = {
                            "on": num(r["QT_ACAO_ORDIN_CAP_INTEGR"]) or 0, "pn": num(r["QT_ACAO_PREF_CAP_INTEGR"]) or 0,
                            "on_tes": num(r["QT_ACAO_ORDIN_TESOURO"]) or 0, "pn_tes": num(r["QT_ACAO_PREF_TESOURO"]) or 0}
            log(f"  {doc} {ano}: ok")

    # trimestres: valor do trimestre = acumulado até o fim menos acumulado até o fim anterior (mesmo início de exercício)
    out = {c: {"fin": fin.get(c, False), "q": {}, "bal": {}, "acoes": {}} for c in alvo}
    por_ini = defaultdict(list)
    for (cnpj, ini, fim), reg in acum.items():
        por_ini[(cnpj, ini)].append((fim, reg))
    for (cnpj, ini), lst in por_ini.items():
        lst.sort()
        ant = None
        for fim, reg in lst:
            meses = (dt.date.fromisoformat(fim).year - dt.date.fromisoformat(ini).year) * 12 + dt.date.fromisoformat(fim).month - dt.date.fromisoformat(ini).month + 1
            if meses % 3 or meses > 12:
                continue
            if meses > 3:
                # precisa do acumulado até exatamente 3 meses antes, no mesmo exercício
                if ant is None or ant[2] != meses - 3:
                    ant = (fim, reg, meses)
                    continue
                q = {k: v - ant[1].get(k, 0) for k, v in reg.items() if k in ant[1]}
            else:
                q = dict(reg)
            out[cnpj]["q"].setdefault(fim, {}).update({k: round(v) for k, v in q.items()})
            ant = (fim, reg, meses)
    for (cnpj, d), reg in saldos.items():
        out[cnpj]["bal"][d] = {k: round(v) for k, v in reg.items()}
    for (cnpj, d), reg in acoes.items():
        out[cnpj]["acoes"][d] = reg
    for c in out:
        for k in ("q", "bal", "acoes"):
            out[c][k] = dict(sorted(out[c][k].items()))
    log(f"balanços: {sum(1 for c in out.values() if c['q'])} empresas com trimestres")
    return out


# ---------------------------------------------------------------- documentos
def documentos(emp: dict) -> dict:
    alvo = set(emp)
    out = defaultdict(list)
    for ano in range(HOJE.year - 2, HOJE.year + 1):
        try:
            z = baixa(f"{CVM}/DOC/IPE/DADOS/ipe_cia_aberta_{ano}.zip")
        except FileNotFoundError:
            continue
        for r in csv_do_zip(z, f"ipe_cia_aberta_{ano}.csv"):
            if r["CNPJ_Companhia"] in alvo and r["Categoria"] in CATEGORIAS_DOC:
                out[r["CNPJ_Companhia"]].append([r["Data_Entrega"], r["Categoria"], r["Tipo"], r["Especie"], r["Assunto"].strip(), r["Link_Download"]])
    for c in out:
        vistos, lst = set(), []
        for x in sorted(out[c], key=lambda x: x[0], reverse=True):
            if x[5] not in vistos:
                vistos.add(x[5])
                lst.append(x)
        out[c] = lst
    log(f"documentos: {sum(len(v) for v in out.values())} de {len(out)} empresas")
    return dict(out)


# ---------------------------------------------------------------- acionistas
def acionistas(emp: dict) -> dict:
    alvo = set(emp)
    melhor, linhas = {}, defaultdict(list)
    for ano in (HOJE.year, HOJE.year - 1):
        try:
            z = baixa(f"{CVM}/DOC/FRE/DADOS/fre_cia_aberta_{ano}.zip", timeout=600)
        except FileNotFoundError:
            continue
        for r in csv_do_zip(z, f"fre_cia_aberta_posicao_acionaria_{ano}.csv"):
            c = r["CNPJ_Companhia"]
            if c not in alvo:
                continue
            k = (r["Data_Referencia"], int(r["Versao"] or 0), ano)
            if k > melhor.get(c, ("", -1, 0)):
                melhor[c] = k
                linhas[c] = []
            if k == melhor[c]:
                linhas[c].append(r)
    out = {}
    for c, rows in linhas.items():
        lst = []
        for r in rows:
            if (r["ID_Acionista_Relacionado"] or "").strip():
                continue
            tot = num(r["Percentual_Total_Acoes_Circulacao"])
            if tot is None:
                continue
            lst.append({"nome": r["Acionista"].strip(), "tipo": r["Tipo_Pessoa_Acionista"].strip(), "doc": r["CPF_CNPJ_Acionista"].strip(),
                        "on": num(r["Percentual_Acao_Ordinaria_Circulacao"]), "pn": num(r["Percentual_Acao_Preferencial_Circulacao"]),
                        "total": tot, "controlador": r["Acionista_Controlador"].strip().upper().startswith("S"),
                        "alterado": r["Data_Ultima_Alteracao"]})
        lst.sort(key=lambda x: -x["total"])
        out[c] = {"data": melhor[c][0], "lista": lst}
    log(f"acionistas: {len(out)} empresas")
    return out


def main() -> int:
    emp = empresas()
    grava_json(DADOS / "empresas.json", emp)
    for nome, fn, gz in (("balancos.json.gz", balancos, True), ("documentos.json.gz", documentos, True), ("acionistas.json", acionistas, False)):
        try:
            grava_json(DADOS / nome, fn(emp), gz=gz)
        except Exception as e:  # noqa: BLE001
            log(f"{nome}: falhou ({e}); mantém o anterior")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
