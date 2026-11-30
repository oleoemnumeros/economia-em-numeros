"""Sonda temporária: o Banco Mundial e o FMI respondem ao GitHub?"""
import requests
UA = {"User-Agent": "EconomiaEmNumeros/1.0 (+https://economiaemnumeros.com.br/sobre/)"}
for url in ("https://api.worldbank.org/v2/country/BRA/indicator/SP.POP.TOTL?format=json&date=2023:2025",
            "https://www.imf.org/external/datamapper/api/v1/NGDP_RPCH/BRA/CHL",
            "https://www.imf.org/external/datamapper/api/v1/indicators",
            "https://www.imf.org/external/datamapper/api/v1/countries"):
    for h in (UA, {}):
        try:
            r = requests.get(url, headers=h, timeout=60)
            print(r.status_code, "UA" if h else "padrão", url, r.text[:300].replace("\n", " "))
        except Exception as e:
            print("ERRO", url, e)
