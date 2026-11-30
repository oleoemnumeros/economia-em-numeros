"""Sonda temporária: formato do RGF Anexo 2 (Siconfi) e da Capag (Tesouro Transparente)."""
import json, sys, requests
sys.path.insert(0, "scripts")
from fpm import baixar
R = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/rgf"
for ente in ("2900702", "2927408", "2900108"):
    for per, n in (("Q", 3), ("S", 2)):
        for tipo in ("RGF", "RGF Simplificado"):
            try:
                r = requests.get(R, params={"an_exercicio": 2025, "in_periodicidade": per, "nr_periodo": n, "co_tipo_demonstrativo": tipo,
                                            "no_anexo": "RGF-Anexo 02", "co_esfera": "M", "co_poder": "E", "id_ente": ente}, timeout=90)
                it = r.json().get("items", [])
            except Exception as e:
                print(ente, per, tipo, "ERRO", e); continue
            print(f"== {ente} {per}{n} {tipo}: {len(it)} linhas")
            for i in it[:80]:
                print("  ", i.get("cod_conta"), "|", (i.get("conta") or "")[:80], "|", i.get("coluna"), "|", i.get("valor"))
# Capag
for q in ("capag", "capacidade de pagamento"):
    try:
        txt, via = baixar("https://www.tesourotransparente.gov.br/ckan/api/3/action/package_search?q=" + q.replace(" ", "+") + "&rows=10", 120)
        print("== CKAN", q, "via", via, txt[:200].replace("\n", " "))
        try:
            d = json.loads(txt)
            for p in d["result"]["results"]:
                print("  PKG", p["id"], p["title"])
                for res in p.get("resources", [])[:12]:
                    print("     RES", res.get("name"), res.get("format"), res.get("url"), res.get("last_modified") or res.get("created"))
        except Exception as e:
            print("  json?", e, txt[:1500])
    except Exception as e:
        print("CKAN", q, "ERRO", e)
