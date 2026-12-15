"""Relatório do município: robô (partes que não dependem da internet) e páginas do site."""
import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import relatorio_dados as rd  # noqa: E402
import relatorio_site as rs  # noqa: E402


def _gz(p: Path, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(p, "wt", encoding="utf-8") as f:
        json.dump(obj, f)


class TestRobo(unittest.TestCase):
    def test_receitas_e_pessoal(self):
        itens = [{"coluna": "Receitas Brutas Realizadas", "conta": "1.0.0.0.00.0.0 - Receitas Correntes", "valor": 1000.0},
                 {"coluna": "Receitas Brutas Realizadas", "conta": "1.1.0.0.00.0.0 - Impostos, Taxas e Contribuições de Melhoria", "valor": 400.0},
                 {"coluna": "Receitas Brutas Realizadas", "conta": "1.7.0.0.00.0.0 - Transferências Correntes", "valor": 550.0},
                 {"coluna": "Receitas Brutas Realizadas", "conta": "1.1.1.2.50.0.0 - Imposto sobre a Propriedade Predial e Territorial Urbana", "valor": 120.0},
                 {"coluna": "Deduções - FUNDEB", "conta": "1.0.0.0.00.0.0 - Receitas Correntes", "valor": -50.0}]
        r = rd.receitas_dca(itens)
        self.assertEqual((r["co"], r["tr"], r["tf"], r["iptu"]), (1000.0, 400.0, 550.0, 120.0))
        p, lim = rd.pessoal_rgf([{"cod_conta": "DespesaComPessoalTotal", "coluna": "% sobre a RCL Ajustada", "valor": 41.2},
                                 {"cod_conta": "LimiteMaximoDespesaComPessoalTotal", "coluna": "% sobre a RCL Ajustada", "valor": 54}])
        self.assertEqual(p, 41.2)
        self.assertEqual(lim["LimiteMaximoDespesaComPessoalTotal"], 54)

    def test_simplificacao_de_anel_fechado(self):
        anel = [[0, 0], [1, 0.001], [2, 0], [2, 1], [1, 1.001], [0, 1], [0, 0]]
        s = rd._dp(anel, 0.01)
        self.assertGreaterEqual(len(s), 4)          # não vira um ponto só
        d = rd._delta(s, 1000)
        self.assertEqual(d[:2], [0, 0])

    def test_coordenadas_das_estacoes(self):
        linhas = [("Nº", "Código", "Nome da Estação", "UF", "Latitude", "Longitude"),
                  (47, 83229, "SALVADOR (ONDINA)", "BA", -13.00583333, -38.50583333)]
        self.assertEqual(rd.coordenadas_estacoes(linhas), {"83229": (-38.50583333, -13.00583333)})

    def test_chuva_por_mes_e_poligono(self):
        dias = [{"year": 1991 + i // 365, "month": (i % 365) // 31 % 12 + 1, "value": {"avg": 1.0}} for i in range(365 * 30)]
        p = rd.chuva_por_mes(dias)
        self.assertEqual(len(p), 13)
        self.assertAlmostEqual(p[12], 365.0, delta=1)
        self.assertIsNone(rd.chuva_por_mes(dias[:1000]))          # dado de menos: não estima
        anel = [[-38.5 + 0.001 * i, -13.0 + (0.002 * i if i < 100 else 0.002 * (200 - i))] for i in range(201)]
        ct = {"g": [rd._delta(anel + [anel[0]], 10000)], "c": [-38.4, -12.9]}
        pol = rd.poligono_municipio(ct)
        self.assertLessEqual(len(pol), 41)
        self.assertEqual(pol[0], pol[-1])

    def test_nomes(self):
        self.assertEqual(rd.norm("Santa Bárbara d'Oeste"), "santabarbaradoeste")
        self.assertEqual(rd.nome_proprio("MARIA DA SILVA E SOUZA"), "Maria da Silva e Souza")


class TestSite(unittest.TestCase):
    def test_pagina_da_cidade(self):
        with tempfile.TemporaryDirectory() as t:
            dados = Path(t) / "data"
            rel = dados / "relatorio"
            rel.mkdir(parents=True)
            (rel / "base.json").write_text(json.dumps({"mun": {"2927408": ["Salvador", "BA", "Bahia", "Nordeste", "Salvador", "Salvador"]}}))
            _gz(rel / "ibge.json.gz", {"mun": {"2927408": {"pc": 2417678, "a": 693.4, "pe": [[2025, 2568928], [2026, 2559945]], "pib": [[2023, 76.7e9]]}}})
            (rel / "malhas").mkdir()
            (rel / "malhas" / "BA.json").write_text('{"uf":"BA","esc":1000,"m":[]}')
            (rel / "siconfi").mkdir()
            (rel / "siconfi" / "2927408.json").write_text(json.dumps({"atualizado": "2026-12-14", "rec": {"2025": {"co": 12.6e9}}, "pes": []}))
            saida = Path(t) / "docs"
            m = {"2927408": {"cod": "2927408", "nome": "Salvador", "slug": "salvador", "uf_slug": "bahia"}}
            urls, pdfs = rs.gerar(saida, m, lambda x: f"/municipios/{x['uf_slug']}/{x['slug']}/", "2026-12-14", "", "", "https://x", dados=dados)
            self.assertEqual(urls, ["/municipios/bahia/salvador/relatorio/"])
            self.assertEqual(pdfs[0][1], "relatorio-salvador-ba.pdf")      # capital: PDF pronto
            pg = (saida / "municipios/bahia/salvador/relatorio/index.html").read_text()
            js = pg.split('id="rel-dados">', 1)[1].split("</script>", 1)[0]
            R = json.loads(js)
            self.assertEqual(R["sic"]["rec"]["2025"]["co"], 12.6e9)
            self.assertEqual(R["ger"], "14 de dezembro de 2026")
            self.assertIn("relatorio-salvador-ba.pdf", pg)
            self.assertTrue((saida / "assets/malhas/BA.json").exists())

    def test_sem_dados_nao_gera(self):
        with tempfile.TemporaryDirectory() as t:
            urls, pdfs = rs.gerar(Path(t) / "docs", {}, lambda m: "/", "2026-12-14", "", "", "https://x", dados=Path(t))
            self.assertEqual((urls, pdfs), ([], []))


if __name__ == "__main__":
    unittest.main()
