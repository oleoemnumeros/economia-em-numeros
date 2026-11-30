"""Dívida das prefeituras: Relatório de Gestão Fiscal (RGF), Anexo 2 (Demonstrativo da Dívida Consolidada Líquida), da Siconfi.

Para cada município com página (lista "sel" de data/municipios.json), pega o RGF mais recente que a prefeitura entregou:
quadrimestral (Q) ou semestral (S, permitido às cidades com menos de 50 mil habitantes). Do anexo saem:
  dívida consolidada (DC), deduções (caixa), dívida consolidada líquida (DCL), receita corrente líquida ajustada (RCL),
  % da DCL sobre a RCL (o limite do Senado para municípios é 120%) e a composição da DC (empréstimos, financiamentos,
  parcelamentos, precatórios, outras), no período e no fim do ano anterior.

A API da Siconfi (apidatalake.tesouro.gov.br) responde do GitHub. Cada execução tem um orçamento de tempo e confere primeiro
as cidades conferidas há mais tempo; uma cidade só é consultada de novo depois de DIAS_REVISAO dias.

Saída: data/dividas.json  {"gerado_em", "mun": {código IBGE: {...}}, "sem": {código: data da última tentativa sem dado}}
Uso: python scripts/dividas.py
"""
from __future__ import annotations

import datetime as dt
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent.parent
ARQ = RAIZ / "data" / "dividas.json"
MUNICIPIOS = RAIZ / "data" / "municipios.json"
API = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/rgf"
ORCAMENTO_S = int(os.environ.get("ORCAMENTO_S", "2400"))
DIAS_REVISAO = 20
UA = {"User-Agent": "Mozilla/5.0 (economiaemnumeros.com.br; robô de dados públicos)"}

# Componentes da dívida consolidada, na ordem em que aparecem na página
COMPONENTES = (("RGF2Emprestimos", "Empréstimos"), ("RGF2Financiamentos", "Financiamentos"),
               ("RGF2ParcelamentoERenegociacaoDeDividas", "Parcelamentos de dívidas (INSS, FGTS, tributos...)"),
               ("PrecatoriosPosterioresA05052000VencidosENaoPagos", "Precatórios vencidos e não pagos"),
               ("OutrasDividas", "Outras dívidas"))


def log(*a):
    print(*a, flush=True)


def candidatos(hoje: dt.date) -> list:
    """Relatórios do mais recente para o mais antigo: (ano, periodicidade, período, data aproximada do fim do período)."""
    out = []
    for ano in (hoje.year, hoje.year - 1, hoje.year - 2):
        for per, n, mes in (("Q", 3, 12), ("S", 2, 12), ("Q", 2, 8), ("S", 1, 6), ("Q", 1, 4)):
            fim = dt.date(ano, mes, 28)
            # o RGF sai até 30 dias depois do fim do período
            if fim + dt.timedelta(days=35) <= hoje:
                out.append((ano, per, n, fim))
    out.sort(key=lambda x: (x[3], x[1] == "Q"), reverse=True)
    return out


def rotulo_periodo(ano: int, per: str, n: int) -> str:
    return f"{n}º {'quadrimestre' if per == 'Q' else 'semestre'} de {ano}"


def consulta(ente: str, ano: int, per: str, n: int) -> list:
    itens = []
    for tipo in ("RGF", "RGF Simplificado"):
        for tentativa in range(4):
            try:
                r = requests.get(API, params={"an_exercicio": ano, "in_periodicidade": per, "nr_periodo": n, "co_tipo_demonstrativo": tipo,
                                              "no_anexo": "RGF-Anexo 02", "co_esfera": "M", "co_poder": "E", "id_ente": ente},
                                 headers=UA, timeout=60)
                r.raise_for_status()
                itens = r.json().get("items") or []
                break
            except Exception as e:  # noqa: BLE001
                if tentativa == 3:
                    raise RuntimeError(f"{ente} {ano}{per}{n} {tipo}: {e}") from e
                # 429 (muitas consultas): a API pede calma; espera mais
                espera = 20 * (tentativa + 1) if "429" in str(e) else 3 * (tentativa + 1)
                time.sleep(espera)
        if itens:
            return itens
    return []


def le_anexo(itens: list, per: str, n: int) -> dict | None:
    """Valores do período (coluna 'Até o Nº Quadrimestre/Semestre') e do fim do ano anterior."""
    alvo = f"até o {n}º {'quadrimestre' if per == 'Q' else 'semestre'}"
    atual, ant = {}, {}
    for it in itens:
        col = str(it.get("coluna") or "").strip().lower()
        cod = str(it.get("cod_conta") or "")
        try:
            v = float(it.get("valor"))
        except (TypeError, ValueError):
            continue
        if col == alvo:
            atual[cod] = v
        elif col.startswith("saldo do exerc"):
            ant[cod] = v
    dc, dcl = atual.get("DividaConsolidada"), atual.get("DividaConsolidadaLiquida")
    rcl = atual.get("ReceitaCorrenteLiquidaAjustadaParaCalculoDosLimitesDeEndividamento") or atual.get("RGF2ReceitaCorrenteLiquida")
    if dc is None or dcl is None or not rcl or rcl <= 0:
        return None
    if dc < 0 or abs(dcl) > 20 * rcl or dc > 20 * rcl:
        return None
    pct = atual.get("PercentualDaDCLSobreARCL")
    if pct is None or abs(pct - dcl / rcl * 100) > 2:
        pct = dcl / rcl * 100
    comp = {nome: atual[c] for c, nome in COMPONENTES if atual.get(c, 0) > 0}
    rcl_ant = ant.get("ReceitaCorrenteLiquidaAjustadaParaCalculoDosLimitesDeEndividamento") or ant.get("RGF2ReceitaCorrenteLiquida")
    return {"dc": round(dc, 2), "dcl": round(dcl, 2), "rcl": round(rcl, 2), "pct": round(pct, 2),
            "deducoes": round(atual.get("DeducoesDaDividaConsolidada", 0.0), 2), "comp": {k: round(v, 2) for k, v in comp.items()},
            "dc_ant": round(ant["DividaConsolidada"], 2) if "DividaConsolidada" in ant else None,
            "dcl_ant": round(ant["DividaConsolidadaLiquida"], 2) if "DividaConsolidadaLiquida" in ant else None,
            "rcl_ant": round(rcl_ant, 2) if rcl_ant else None}


def divida_de(ente: str, cands: list) -> dict | None:
    for ano, per, n, _ in cands:
        itens = consulta(ente, ano, per, n)
        if not itens:
            continue
        d = le_anexo(itens, per, n)
        if d:
            d.update({"ano": ano, "per": per, "n": n, "periodo": rotulo_periodo(ano, per, n)})
            return d
    return None


def main() -> int:
    hoje = dt.date.today()
    mun = json.loads(MUNICIPIOS.read_text(encoding="utf-8"))
    sel = [c for c in mun.get("sel") or [] if c in mun.get("nomes", {})]
    antigo = json.loads(ARQ.read_text(encoding="utf-8")) if ARQ.exists() else {}
    dados, sem, conf = antigo.get("mun") or {}, antigo.get("sem") or {}, antigo.get("conferido") or {}
    cands = candidatos(hoje)
    log(f"{len(sel)} municípios; relatórios tentados: {[(a, p, n) for a, p, n, _ in cands[:6]]}")

    def vencido(c):
        d = conf.get(c)
        return not d or (hoje - dt.date.fromisoformat(d)).days >= DIAS_REVISAO

    fila = sorted((c for c in sel if vencido(c)), key=lambda c: conf.get(c, ""))
    t0, feitos, erros = time.time(), 0, 0

    def um(c):
        if time.time() - t0 > ORCAMENTO_S:
            return c, "adiado", None
        try:
            return c, "ok", divida_de(c, cands[:6])
        except Exception as e:  # noqa: BLE001
            return c, "erro", str(e)

    with ThreadPoolExecutor(max_workers=3) as ex:
        for c, st, d in ex.map(um, fila):
            if st == "adiado":
                continue
            if st == "erro":
                erros += 1
                if erros <= 10:
                    log("erro:", d)
                continue
            conf[c] = hoje.isoformat()
            feitos += 1
            if d:
                dados[c] = d
                sem.pop(c, None)
            else:
                sem[c] = hoje.isoformat()
    sel_set = set(sel)
    dados = {c: v for c, v in dados.items() if c in sel_set}
    out = {"gerado_em": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "fonte": "Tesouro Nacional, Siconfi (RGF, Anexo 2)",
           "mun": dict(sorted(dados.items())), "sem": dict(sorted(sem.items())), "conferido": dict(sorted(conf.items()))}
    ARQ.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    pend = sum(1 for c in sel if vencido(c) and conf.get(c) != hoje.isoformat())
    log(f"conferidos agora {feitos}, erros {erros}; com dívida {len(dados)}, sem RGF {len(sem)}, pendentes {pend}")
    if erros and not feitos:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
