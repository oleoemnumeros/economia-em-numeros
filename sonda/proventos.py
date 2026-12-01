"""Proventos (dividendos, JCP, rendimentos) e eventos de desdobramento/grupamento/bonificação, pela API pública da B3
(a mesma da página de cada empresa listada em b3.com.br).

Saída: data/proventos.json  {"<emissor>": {"dinheiro": [...], "acoes": [...], "atualizado": data}}
Uso: python scripts/proventos.py
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import time
from concurrent.futures import ThreadPoolExecutor

from comum import DADOS, baixa, grava_json, le_json, log

API = "https://sistemaswebb3-listados.b3.com.br/listedCompaniesProxy/CompanyCall/GetListedSupplementCompany/{}"


def emissor(cod: str):
    q = base64.b64encode(json.dumps({"issuingCompany": cod, "language": "pt-br"}, separators=(",", ":")).encode()).decode()
    d = json.loads(baixa(API.format(q), tentativas=3, timeout=60).decode("utf-8"))
    d = d[0] if isinstance(d, list) and d else {}
    din = [{"isin": x.get("isinCode") or x.get("assetIssued"), "tipo": (x.get("label") or "").strip(), "com": x.get("lastDatePrior"),
            "pagamento": x.get("paymentDate"), "valor": x.get("rate"), "aprovado": x.get("approvedOn"), "ref": x.get("relatedTo")}
           for x in d.get("cashDividends") or []]
    aco = [{"isin": x.get("isinCode") or x.get("assetIssued"), "tipo": (x.get("label") or "").strip(), "com": x.get("lastDatePrior"),
            "fator": x.get("factor"), "aprovado": x.get("approvedOn")} for x in d.get("stockDividends") or []]
    return {"dinheiro": din, "acoes": aco, "acoes_totais": d.get("totalNumberShares"), "atualizado": dt.date.today().isoformat()}


def main() -> int:
    emp = le_json(DADOS / "empresas.json", {})
    cods = sorted({t["ticker"][:4] for e in emp.values() for t in e["tickers"]})
    out = le_json(DADOS / "proventos.json", {})
    erros = 0

    def um(c):
        time.sleep(0.3)
        try:
            return c, emissor(c)
        except Exception as e:  # noqa: BLE001
            return c, e

    with ThreadPoolExecutor(max_workers=3) as ex:
        for c, r in ex.map(um, cods):
            if isinstance(r, Exception):
                erros += 1
                if erros <= 5:
                    log(f"  {c}: {r}")
            else:
                out[c] = r
    grava_json(DADOS / "proventos.json", dict(sorted(out.items())))
    log(f"proventos: {len(cods)} emissores, {erros} erros, {sum(len(v['dinheiro']) for v in out.values())} proventos em dinheiro")
    return 1 if erros == len(cods) else 0


if __name__ == "__main__":
    raise SystemExit(main())
