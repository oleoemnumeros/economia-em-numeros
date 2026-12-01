"""Indicadores dos países: API do Banco Mundial (World Development Indicators, licença CC BY 4.0).

Uma consulta por indicador traz todos os países de 2000 em diante. Também baixa a lista de economias (região e faixa de renda)
para separar países de agregados (\"Mundo\", \"América Latina\"...).

Saída: data/paises.json  {"gerado_em", "fonte", "indicadores": {código: {"anos": {ISO3: {ano: valor}}, "atualizado"}}, "meta": {ISO3: {...}}}
Uso: python scripts/paises.py
"""
from __future__ import annotations

import datetime as dt
import json
import time
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent.parent
ARQ = RAIZ / "data" / "paises.json"
API = "https://api.worldbank.org/v2"
ANO_INI = 2000
UA = {"User-Agent": "EconomiaEmNumeros/1.0 (+https://economiaemnumeros.com.br/sobre/)", "Accept": "application/json"}

INDICADORES = (
    "SP.POP.TOTL",          # população
    "NY.GDP.MKTP.CD",       # PIB, US$ correntes
    "NY.GDP.PCAP.CD",       # PIB per capita, US$ correntes
    "NY.GDP.PCAP.PP.CD",    # PIB per capita, PPC (US$ internacionais)
    "NY.GDP.MKTP.KD.ZG",    # crescimento real do PIB, %
    "FP.CPI.TOTL.ZG",       # inflação ao consumidor, %
    "SL.UEM.TOTL.ZS",       # desemprego, % da força de trabalho (estimativa OIT)
    "NE.EXP.GNFS.CD",       # exportações de bens e serviços, US$
    "NE.IMP.GNFS.CD",       # importações de bens e serviços, US$
    "BX.KLT.DINV.CD.WD",    # investimento estrangeiro direto, entrada líquida, US$
    "GC.TAX.TOTL.GD.ZS",    # receita tributária, % do PIB
    "SP.DYN.LE00.IN",       # expectativa de vida ao nascer
    "SI.POV.GINI",          # índice de Gini
)


def log(*a):
    print(*a, flush=True)


def baixa(caminho: str, params: dict) -> list:
    """Todas as páginas de uma consulta à API."""
    itens, pg = [], 1
    while True:
        for tentativa in range(4):
            try:
                r = requests.get(f"{API}/{caminho}", params={**params, "format": "json", "per_page": 20000, "page": pg}, headers=UA, timeout=120)
                r.raise_for_status()
                d = r.json()
                if not isinstance(d, list) or len(d) < 2:
                    raise ValueError(f"resposta inesperada: {str(d)[:200]}")
                break
            except Exception as e:  # noqa: BLE001
                if tentativa == 3:
                    raise
                log(f"  {caminho}: {e}; tentando de novo")
                time.sleep(10 * (tentativa + 1))
        itens += d[1] or []
        if pg >= int(d[0].get("pages") or 1):
            return itens
        pg += 1


def main() -> int:
    hoje = dt.date.today()
    antigo = json.loads(ARQ.read_text(encoding="utf-8")) if ARQ.exists() else {}
    meta = dict(antigo.get("meta") or {})
    try:
        lista = baixa("country", {})
    except Exception as e:  # noqa: BLE001
        log(f"lista de economias falhou ({e}); mantém a anterior")
        lista = []
    for c in lista:
        reg = (c.get("region") or {}).get("value", "")
        meta[c["id"]] = {"iso2": c.get("iso2Code", ""), "nome_en": c.get("name", ""), "regiao": (c.get("region") or {}).get("id", ""),
                         "renda": (c.get("incomeLevel") or {}).get("id", ""), "agregado": reg == "Aggregates"}
    log(f"{len(meta)} economias ({sum(1 for m in meta.values() if not m['agregado'])} países)")
    ind = dict(antigo.get("indicadores") or {})
    falhas = 0
    for cod in INDICADORES:
        try:
            itens = baixa(f"country/all/indicator/{cod}", {"date": f"{ANO_INI}:{hoje.year}"})
        except Exception as e:  # noqa: BLE001
            falhas += 1
            log(f"{cod}: falhou ({e}); mantém o que já havia")
            continue
        anos = {}
        for it in itens:
            iso, v = it.get("countryiso3code"), it.get("value")
            if not iso or v is None:
                continue
            anos.setdefault(iso, {})[str(it["date"])] = v
        if len(anos) < 100:
            falhas += 1
            log(f"{cod}: só {len(anos)} economias; mantém o que já havia")
            continue
        ind[cod] = {"anos": anos}
        ult = max((max(a) for a in anos.values()), default="")
        log(f"{cod}: {len(anos)} economias, último ano {ult}")
    out = {"gerado_em": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "fonte": "Banco Mundial, World Development Indicators (CC BY 4.0)", "indicadores": ind, "meta": meta}
    ARQ.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return 1 if falhas == len(INDICADORES) else 0


if __name__ == "__main__":
    raise SystemExit(main())
