"""Cotações diárias da B3 (arquivo oficial COTAHIST, layout de posições fixas).

- Anos fechados: COTAHIST_A<ano>.ZIP uma vez, guardado em data/precos/<ano>.json.gz.
- Ano corrente: dias que faltam, um COTAHIST_D<ddmmaaaa>.ZIP por pregão.

Guarda só o mercado à vista (TPMERC 010) e lote padrão: ações (BDI 02), FIIs (BDI 12) e ETFs/FIAGROs (BDI 14).
Saída por ano: {"<ticker>": [[data, abertura, máxima, mínima, fechamento, volume_financeiro], ...]},
e data/precos/ativos.json: {"<ticker>": {"isin", "nome", "especie", "bdi"}}.
Uso: python scripts/precos.py [--desde 2016]
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import zipfile

from comum import DADOS, baixa, grava_json, le_json, log

URL = "https://bvmf.bmfbovespa.com.br/InstDados/SerHist/COTAHIST_{}.ZIP"
BDI_OK = {"02", "12", "14"}
PASTA = DADOS / "precos"


def le_cotahist(conteudo: bytes, ativos: dict) -> dict:
    """{ticker: {data: linha}} de um arquivo COTAHIST."""
    z = zipfile.ZipFile(io.BytesIO(conteudo))
    out = {}
    with z.open(z.namelist()[0]) as f:
        for raw in io.TextIOWrapper(f, encoding="latin-1"):
            if raw[:2] != "01" or raw[24:27] != "010" or raw[10:12] not in BDI_OK:
                continue
            tk = raw[12:24].strip()
            d = f"{raw[2:6]}-{raw[6:8]}-{raw[8:10]}"
            fat = int(raw[210:217] or 1) or 1
            p = lambda a, b: round(int(raw[a:b]) / 100 / fat, 4)
            linha = [d, p(56, 69), p(69, 82), p(82, 95), p(108, 121), round(int(raw[170:188]) / 100, 2)]
            out.setdefault(tk, {})[d] = linha
            ativos[tk] = {"isin": raw[230:242].strip(), "nome": raw[27:39].strip(), "especie": raw[39:49].strip(), "bdi": raw[10:12]}
    return out


def junta(ano_dados: dict, novo: dict):
    for tk, dias in novo.items():
        atual = {l[0]: l for l in ano_dados.get(tk, [])}
        atual.update(dias)
        ano_dados[tk] = [atual[d] for d in sorted(atual)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--desde", type=int, default=2016)
    a = ap.parse_args()
    hoje = dt.date.today()
    ativos = le_json(PASTA / "ativos.json", {})
    for ano in range(a.desde, hoje.year):
        arq = PASTA / f"{ano}.json.gz"
        if arq.exists():
            continue
        log(f"ano {ano}: baixando o arquivo anual")
        dados = {}
        junta(dados, le_cotahist(baixa(URL.format(f"A{ano}"), timeout=600), ativos))
        grava_json(arq, dados, gz=True)
        log(f"ano {ano}: {len(dados)} ativos")
    arq = PASTA / f"{hoje.year}.json.gz"
    dados = le_json(arq, None)
    if dados is None:
        log(f"ano {hoje.year}: baixando o arquivo anual (até ontem)")
        dados = {}
        try:
            junta(dados, le_cotahist(baixa(URL.format(f"A{hoje.year}"), timeout=600), ativos))
        except Exception as e:  # noqa: BLE001
            log(f"  anual {hoje.year} indisponível ({e}); seguindo só com os diários")
    ultimo = max((l[-1][0] for l in dados.values() if l), default=f"{hoje.year}-01-01")
    d = dt.date.fromisoformat(ultimo) + dt.timedelta(days=1)
    novos = 0
    while d <= hoje:
        if d.weekday() < 5:
            try:
                junta(dados, le_cotahist(baixa(URL.format(f"D{d:%d%m%Y}"), tentativas=2), ativos))
                novos += 1
                log(f"  pregão {d}: ok")
            except FileNotFoundError:
                log(f"  {d}: sem arquivo (feriado ou ainda não publicado)")
        d += dt.timedelta(days=1)
    grava_json(arq, dados, gz=True)
    grava_json(PASTA / "ativos.json", dict(sorted(ativos.items())))
    ult = max((l[-1][0] for l in dados.values() if l), default="")
    log(f"ano {hoje.year}: {len(dados)} ativos, {novos} pregões novos, último {ult}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
