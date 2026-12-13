import json, re, sys
sys.path.insert(0, "scripts")
import fpm
texto, cam = fpm.baixar(fpm.CKAN, 120)
pac = json.loads(texto[texto.find("{"):texto.rfind("}") + 1])
mapa = fpm.mapa_municipios()
from collections import Counter
for r in pac["result"]["resources"]:
    url = r.get("url") or ""
    m = re.search(r"(20\d\d)(\d\d)\.csv", url.lower())
    if not m or not ("2024" <= m.group(1) <= "2025"):
        continue
    print("REC", m.group(1) + m.group(2), r.get("id"), r.get("last_modified"), r.get("created"), url[-70:])
    if m.group(1) == "2024" or (m.group(1) == "2025" and m.group(2) in ("01", "02", "03")):
        try:
            txt, c = fpm.baixar(url)
            ob = fpm.ler_mes(txt, mapa, Counter())
            tot = [0, 0, 0]
            for v in ob["mun"].values():
                x = v.get("FPM/FPM")
                if x:
                    for i in range(3): tot[i] += x[i] or 0
            print("   SOMA", ob["mes"], [round(t / 1e9, 2) for t in tot], "ufs", len(ob["ufs"]), c)
        except Exception as e:
            print("   ERRO", e)
