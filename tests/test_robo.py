import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import atualizar as r  # noqa: E402


class TestJanelas(unittest.TestCase):
    def test_nenhuma_janela_passa_de_10_anos(self):
        js = r.janelas(dt.date(2016, 1, 1), dt.date(2026, 11, 13))
        self.assertGreaterEqual(len(js), 2)
        self.assertEqual(js[0][0], dt.date(2016, 1, 1))
        self.assertEqual(js[-1][1], dt.date(2026, 11, 13))
        for a, b in js:
            self.assertLess((b - a).days, 3650)
        for (_, b1), (a2, _) in zip(js, js[1:]):
            self.assertEqual(a2 - b1, dt.timedelta(days=1))  # sem buracos nem sobreposição

    def test_janela_curta_e_uma_so(self):
        self.assertEqual(r.janelas(dt.date(2026, 1, 1), dt.date(2026, 11, 13)), [(dt.date(2026, 1, 1), dt.date(2026, 11, 13))])


class TestConsulta(unittest.TestCase):
    def test_espaco_vira_percent20_e_nao_mais(self):
        u = r.consulta("https://x/y", {"$filter": "Indicador eq 'Câmbio' and Data ge '2026-10-20'", "$top": "5"})
        self.assertNotIn("+", u)
        self.assertNotIn(" ", u)
        self.assertIn("$filter=Indicador%20eq%20'C%C3%A2mbio'%20and%20Data%20ge%20'2026-10-20'", u)
        self.assertTrue(u.endswith("&$top=5"))


class FakeResp:
    def __init__(self, dados):
        self._d = dados

    def json(self):
        return self._d


CAB_4099 = {"NC": "Nível Territorial (Código)", "NN": "Nível Territorial", "MC": "Unidade de Medida (Código)", "MN": "Unidade de Medida", "V": "Valor",
            "D1C": "Brasil e Unidade da Federação (Código)", "D1N": "Brasil e Unidade da Federação", "D2C": "Variável (Código)", "D2N": "Variável",
            "D3C": "Trimestre (Código)", "D3N": "Trimestre"}


def linha(cod, nome, per, v):
    return {"NC": "1", "NN": "Brasil", "MC": "2", "MN": "%", "V": v, "D1C": cod, "D1N": nome, "D2C": "4099", "D2N": "Taxa", "D3C": per, "D3N": f"{per[4:]}º trimestre {per[:4]}"}


class TestAtas(unittest.TestCase):
    def test_ata_e_a_primeira_terca_depois(self):
        self.assertEqual(r.ata_depois(dt.date(2026, 11, 4)), dt.date(2026, 11, 10))  # quarta -> terça seguinte
        self.assertEqual(r.ata_depois(dt.date(2026, 9, 16)), dt.date(2026, 9, 22))
        self.assertEqual(r.ata_depois(dt.date(2026, 1, 27)), dt.date(2026, 2, 3))    # reunião numa terça: ata na terça da semana seguinte

    def test_numero_e_endereco_do_pdf(self):
        visitados = []

        def falso(url):
            visitados.append(url)
            return url.endswith("Copom281-not20260916281.pdf")

        with mock.patch.object(r, "arquivo_pdf_existe", falso), mock.patch.object(r, "HOJE", dt.date(2026, 11, 13)), \
                mock.patch.object(r, "DADOS", Path("/nao/existe.json")), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            out = r.atas()
        self.assertEqual(out, {"281": {"pdf": "https://www.bcb.gov.br/content/copom/atascopom/Copom281-not20260916281.pdf"}})
        self.assertIn("https://www.bcb.gov.br/content/copom/atascopom/Copom282-not20261104282.pdf", visitados)  # confere o endereço da 282ª
        self.assertFalse(any("Copom283" in u for u in visitados))  # reunião de dezembro ainda não tem ata

    def test_nao_verificavel_nao_vira_link(self):
        with mock.patch.object(r, "arquivo_pdf_existe", lambda u: None), mock.patch.object(r, "HOJE", dt.date(2026, 11, 13)), \
                mock.patch.object(r, "DADOS", Path("/nao/existe.json")), mock.patch.object(r, "debug", {"avisos": [], "erros": []}) as dbg:
            self.assertEqual(r.atas(), {})
            self.assertTrue(any("não deu para verificar" in a for a in dbg["avisos"]))


class TestEmprego(unittest.TestCase):
    def test_parser_acha_colunas_de_periodo_e_territorio(self):
        resp = [CAB_4099, linha("1", "Brasil", "202602", "5.8"), linha("29", "Bahia", "202602", "8.1")]
        with mock.patch.object(r, "get", lambda *a, **k: FakeResp(resp)):
            cab, dados, k_per, k_ter, k_nome = r.sidra_linhas("x")
        self.assertEqual((k_per, k_ter, k_nome), ("D3C", "D1C", "D1N"))
        self.assertEqual(len(dados), 2)

    def test_desocupacao_monta_series(self):
        cods = ["1"] + [c for c in ("11", "12", "13", "14", "15", "16", "17", "21", "22", "23", "24", "25", "26", "27", "28", "29", "31", "32", "33", "35", "41", "42", "43", "50", "51", "52", "53")]
        uf = [CAB_4099] + [linha(c, f"T{c}", per, "6.5") for c in cods for per in ("202601", "202602")]
        movel = [{**CAB_4099, "D3C": "Trimestre Móvel (Código)"}] + [
            {**linha("1", "Brasil", f"2025{m:02d}", "6.1"), "D3C": f"2025{m:02d}"} for m in range(1, 13)] + [
            {**linha("1", "Brasil", f"2026{m:02d}", "5.9"), "D3C": f"2026{m:02d}"} for m in range(1, 7)]
        chamadas = []

        def falso(url, *a, **k):
            chamadas.append(url)
            return FakeResp(uf if "/t/4099/" in url else movel)

        with mock.patch.object(r, "get", falso), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            d = r.desocupacao()
        self.assertEqual(len(chamadas), 2)
        self.assertEqual(d["trimestral"]["29"]["serie"][-1][:1], ["202602"])
        self.assertEqual(d["trimestral"]["1"]["serie"][-1][2], 6.5)
        self.assertEqual([x[0] for x in d["movel"]][:2], ["202501", "202502"])
        self.assertEqual(d["movel"][-1][2], 5.9)

    def test_desocupacao_recusa_resposta_incompleta(self):
        pobre = [CAB_4099, linha("1", "Brasil", "202602", "5.8")]
        with mock.patch.object(r, "get", lambda *a, **k: FakeResp(pobre)), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError):
                r.desocupacao()

    def test_caged_saldo_e_a_variacao_do_estoque(self):
        estoque, v, y, m = [(dt.date(2019, 12, 1), 40_000_000.0)], 40_000_000.0, 2020, 1
        while (y, m) <= (2026, 9):
            v += 50_000 if (y, m) == (2020, 1) else 100_000
            estoque.append((dt.date(y, m, 1), v))
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        with mock.patch.object(r, "sgs", lambda *a: estoque), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            out = r.caged()["saldo"]
        self.assertEqual(out[0], ["2020-01", 50000])        # dez/2019 serve só de base
        self.assertEqual(out[-1], ["2026-09", 100000])
        self.assertEqual(len(out), 12 * 6 + 9)

    def test_caged_confere_o_valor_conhecido_de_setembro_de_2026(self):
        estoque = [(dt.date(2025, m, 1), 47_000_000.0 + 10_000 * m) for m in range(1, 13)] + [
            (dt.date(2026, 7, 1), 48_077_210.0), (dt.date(2026, 8, 1), 48_238_272.0), (dt.date(2026, 9, 1), 48_359_577.0)]
        with mock.patch.object(r, "sgs", lambda *a: sorted(estoque)), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            self.assertEqual(dict(r.caged()["saldo"])["2026-09"], 121305)

    def test_caged_recusa_serie_que_nao_e_estoque(self):
        ja_saldo = [(dt.date(2025, m, 1), 100_000.0 + m) for m in range(1, 13)] + [(dt.date(2026, m, 1), 90_000.0) for m in range(1, 5)]
        with mock.patch.object(r, "sgs", lambda *a: sorted(ja_saldo)), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError):
                r.caged()
        salto = [(dt.date(2025, m, 1), 48_000_000.0) for m in range(1, 13)] + [(dt.date(2026, 1, 1), 52_000_000.0)]
        with mock.patch.object(r, "sgs", lambda *a: sorted(salto)), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError):
                r.caged()


def dias_uteis(ini: dt.date, fim: dt.date):
    d = ini
    while d <= fim:
        if d.weekday() < 5:
            yield d
        d += dt.timedelta(days=1)


class TestAtividadeECambio(unittest.TestCase):
    def test_cambio_recorta_diario_e_calcula_mensal(self):
        serie = [(d, 5.0 + (i % 7) / 10) for i, d in enumerate(dias_uteis(dt.date(2016, 1, 4), dt.date(2026, 11, 12)))]
        with mock.patch.object(r, "sgs", lambda *a: serie), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            out = r.cambio()
        self.assertEqual(out["diario"][-1][0], "2026-11-12")
        self.assertGreaterEqual(dt.date.fromisoformat(out["diario"][0][0]), dt.date(2025, 10, 8))
        self.assertLess(len(out["diario"]), 300)
        self.assertEqual(out["mensal"][0][0], "2016-01")
        m = out["mensal"][-1]
        self.assertEqual(m[0], "2026-11")
        self.assertEqual(m[2], serie[-1][1])  # fim do mês = última cotação disponível

    def test_cambio_recusa_serie_estranha(self):
        ruim = [(d, 0.5) for d in dias_uteis(dt.date(2016, 1, 4), dt.date(2026, 11, 12))]
        with mock.patch.object(r, "sgs", lambda *a: ruim), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError):
                r.cambio()
        curta = [(d, 5.0) for d in dias_uteis(dt.date(2026, 1, 4), dt.date(2026, 11, 12))]
        with mock.patch.object(r, "sgs", lambda *a: curta), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError):
                r.cambio()

    def test_ibc_duas_series_e_trava(self):
        meses = [(dt.date(2022 + (m // 12), m % 12 + 1, 1), 140.0 + m / 10) for m in range(48)]
        with mock.patch.object(r, "sgs", lambda cod, ini: meses), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            out = r.ibcbr()
        self.assertEqual(set(out), {"sa", "nsa"})
        self.assertEqual(out["sa"][0][0], "2022-01")
        self.assertEqual(out["sa"][-1][0], "2025-12")
        variacao = [(d, 1.2) for d, _ in meses]  # variação em %, não índice
        with mock.patch.object(r, "sgs", lambda cod, ini: variacao), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError):
                r.ibcbr()

    def test_calculadora_igpm_inpc_cdi_mensal(self):
        meses = [(dt.date(2015 + (k // 12), k % 12 + 1, 1), k) for k in range(138)]
        faixa = {189: -0.2, 188: 0.3, 4391: 0.9}  # % ao mês plausível para cada série
        with mock.patch.object(r, "sgs", lambda cod, ini: [(d, faixa[cod] + k / 1000) for d, k in meses]), mock.patch.object(r, "debug", {"avisos": [], "erros": []}) as dbg:
            self.assertEqual(r.igpm()["mensal"][0][0], "2015-01")
            self.assertEqual(r.inpc()["mensal"][-1][0], "2026-06")
            self.assertEqual(r.cdi()["mensal"][-1][1], faixa[4391] + 137 / 1000)
        self.assertTrue(any(a.startswith("IGP-M") for a in dbg["avisos"]))
        self.assertTrue(any(a.startswith("INPC") for a in dbg["avisos"]))
        self.assertTrue(any(a.startswith("CDI") for a in dbg["avisos"]))

    def test_calculadora_recusa_serie_estranha_ou_curta(self):
        meses = [(dt.date(2015 + (k // 12), k % 12 + 1, 1), k) for k in range(138)]
        with mock.patch.object(r, "sgs", lambda cod, ini: [(d, 50.0) for d, _ in meses]), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError):
                r.igpm()  # 50% ao mês não é IGP-M, é a série errada (ex.: um índice, não a variação)
        with mock.patch.object(r, "sgs", lambda cod, ini: [(d, 0.5) for d, _ in meses[:10]]), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError):
                r.cdi()  # série curta demais

    def test_fiscal_quatro_series_e_trava(self):
        faixa = {13762: 78.0, 4513: 62.0, 5793: 0.6, 5727: 7.5}
        meses = [(dt.date(2015 + (k // 12), k % 12 + 1, 1), k) for k in range(138)]
        with mock.patch.object(r, "sgs", lambda cod, ini: [(d, faixa[cod] + k / 100) for d, k in meses]), mock.patch.object(r, "debug", {"avisos": [], "erros": []}) as dbg:
            out = r.fiscal()
        self.assertEqual(set(out), {"dbgg", "dlsp", "primario", "nominal"})
        self.assertEqual(out["dbgg"][0][0], "2015-01")
        self.assertEqual(len([a for a in dbg["avisos"] if a.startswith("Fiscal") and "em reais" not in a]), 4)
        # dívida em R$ bilhões (e não em % do PIB) deve ser recusada
        with mock.patch.object(r, "sgs", lambda cod, ini: [(d, 6_000_000.0 + k) for d, k in meses]), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError):
                r.fiscal()
        # série curta demais também
        with mock.patch.object(r, "sgs", lambda cod, ini: [(d, faixa[cod]) for d, _ in meses[:10]]), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError):
                r.fiscal()

    def test_fiscal_em_reais_confere_com_o_percentual(self):
        faixa = {13762: 78.0, 4513: 62.0, 5793: 0.6, 5727: 7.5}
        meses = [(dt.date(2015 + (k // 12), k % 12 + 1, 1), k) for k in range(138)]

        def sgs(cod, ini):
            if cod == 4382:
                return [(d, 13_000_000.0) for d, _ in meses]
            if cod == 13761:                     # bate com o % do PIB
                return [(d, (78.0 + k / 100) / 100 * 13_000_000.0) for d, k in meses]
            if cod == 4478:                      # unidade errada: recusada
                return [(d, 62.0 + k / 100) for d, k in meses]
            return [(d, faixa[cod] + k / 100) for d, k in meses]
        with mock.patch.object(r, "sgs", sgs), mock.patch.object(r, "debug", {"avisos": [], "erros": []}) as dbg:
            out = r.fiscal()
        self.assertEqual(set(out["reais"]), {"pib12", "dbgg"})
        self.assertTrue(any("dlsp recusada" in a for a in dbg["avisos"]))

    def _linhas_pib(self, vars_=("6561", "6563", "6564")):
        cab = {"NC": "Nível Territorial (Código)", "NN": "Nível Territorial", "MC": "Unidade de Medida (Código)", "MN": "Unidade de Medida", "V": "Valor",
               "D1C": "Brasil (Código)", "D1N": "Brasil", "D2C": "Variável (Código)", "D2N": "Variável", "D3C": "Trimestre (Código)", "D3N": "Trimestre",
               "D4C": "Setores e subsetores (Código)", "D4N": "Setores e subsetores"}
        tris = [f"{a}0{q}" for a in (2023, 2024, 2025, 2026) for q in (1, 2, 3, 4)][:16]
        return [cab] + [{"NC": "1", "V": f"{0.1 * i + 1:.1f}", "D1C": "1", "D2C": v, "D3C": t, "D4C": "90707"} for i, t in enumerate(tris) for v in vars_]

    def test_pib_monta_trimestres(self):
        with mock.patch.object(r, "get", lambda *a, **k: FakeResp(self._linhas_pib())), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            out = r.pib()["trimestral"]
        self.assertEqual(len(out), 16)
        self.assertEqual(out[0]["t"], "202301")
        self.assertEqual(out[-1]["t"], "202604")
        self.assertEqual(set(out[0]), {"t", "yoy", "a4", "qoq"})

    def test_pib_recusa_variaveis_inesperadas(self):
        with mock.patch.object(r, "get", lambda *a, **k: FakeResp(self._linhas_pib(("1", "2")))), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError):
                r.pib()


    # ---- crédito ----
    def test_credito_seis_series_e_relacoes(self):
        meses = [(dt.date(2023 + (i // 12), i % 12 + 1, 1), i) for i in range(48)]
        faixa = {21084: 5.0, 21112: 7.5, 20716: 50.0, 20740: 60.0, 29037: 48.0, 29034: 28.0}
        with mock.patch.object(r, "sgs", lambda cod, ini: [(d, faixa[cod] + k * 0.01) for d, k in meses]), mock.patch.object(r, "debug", {"avisos": [], "erros": []}) as dbg:
            out = r.credito()
        self.assertEqual(set(out), {c[0] for c in r.CREDITO})
        self.assertEqual(len([a for a in dbg["avisos"] if a.startswith("Crédito")]), 6)
        # códigos trocados (livre abaixo do total) devem ser recusados
        troca = {**faixa, 21112: 4.0}
        with mock.patch.object(r, "sgs", lambda cod, ini: [(d, troca[cod]) for d, _ in meses]), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError):
                r.credito()
        # valor fora da faixa (ex.: saldo em R$ milhões no lugar de %)
        with mock.patch.object(r, "sgs", lambda cod, ini: [(d, 900_000.0) for d, _ in meses]), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError):
                r.credito()

    # ---- IBGE mensal (PIM-PF e PMC) ----
    @staticmethod
    def _cab(classe):
        return {"NC": "Nível Territorial (Código)", "NN": "Nível Territorial", "MC": "Unidade de Medida (Código)", "MN": "Unidade de Medida", "V": "Valor",
                "D1C": "Brasil (Código)", "D1N": "Brasil", "D2C": "Variável (Código)", "D2N": "Variável", "D3C": "Mês (Código)", "D3N": "Mês",
                "D4C": f"{classe} (Código)", "D4N": classe}

    def _sidra(self, prefixo, classe, categorias, com_variacoes=True, n=62, valor=lambda cod, i: None):
        """Resposta no formato real do SIDRA: variáveis 'PIMPF - ...'/'PMC - ...', uma coluna de classificação e '..' onde não há dado.
        As variações oficiais são coerentes com os índices (como no IBGE); a 'acumulada no ano' vale 9,9 de propósito."""
        pers = [f"{2021 + (i + 7) // 12}{(i + 7) % 12 + 1:02d}" for i in range(n)]
        idx = lambda i: 100 + 0.1 * i + ((i % 12) - 6) * 0.3
        sa = lambda i: 101 + 0.1 * i + (i % 3) * 0.2
        mm = lambda i: round((sa(i) / sa(i - 1) - 1) * 100, 5) if i >= 1 else None
        yoy = lambda i: round((idx(i) / idx(i - 12) - 1) * 100, 5) if i >= 12 else None
        a12 = lambda i: round((sum(idx(i - k) for k in range(12)) / sum(idx(i - k) for k in range(12, 24)) - 1) * 100, 5) if i >= 23 else None
        vars_ = [("12606", "Número-índice (2022=100)", "Número-índice", idx),
                 ("12607", "Número-índice com ajuste sazonal (2022=100)", "Número-índice", sa)]
        if com_variacoes:
            vars_ += [("11601", "Variação mês/mês imediatamente anterior, com ajuste sazonal", "%", mm),
                      ("11602", "Variação mês/mesmo mês do ano anterior", "%", yoy),
                      ("11603", "Variação acumulada no ano (em relação ao mesmo período do ano anterior)", "%", lambda i: 9.9),
                      ("11604", "Variação acumulada em 12 meses", "%", a12)]
        linhas = [self._cab(classe)]
        for cat in categorias:
            for i, per in enumerate(pers):
                for cod, nome, un, f in vars_:
                    v = valor(cod, i)
                    if v is None:
                        x = f(i)
                        v = ".." if x is None else f"{x:.5f}"
                    linhas.append({"NC": "1", "MN": un, "V": v, "D1C": "1", "D1N": "Brasil", "D2C": cod, "D2N": f"{prefixo} - {nome}",
                                   "D3C": per, "D3N": per, "D4C": "9", "D4N": cat})
        return linhas

    def _pim(self, **kw):
        return self._sidra("PIMPF", "Seções e atividades industriais (CNAE 2.0)", ("1 Indústria geral", "2 Indústrias extrativas"), **kw)

    def _pmc(self, **kw):
        return self._sidra("PMC", "Tipos de índice", ("Índice de receita nominal de vendas no comércio varejista", "Índice de volume de vendas no comércio varejista"), **kw)

    def _get_ibge(self, **tabelas):
        """tabelas: {'8888': linhas, ...}; tabela sem resposta falha como o IBGE fora do ar."""
        urls = []

        def get(url, *a, **k):
            urls.append(url)
            for t, linhas in tabelas.items():
                if f"/t/{t}/" in url:
                    return FakeResp(linhas)
            raise RuntimeError(f"{url} falhou")
        get.urls = urls
        return get

    def test_industria_le_variacoes_do_ibge_so_da_industria_geral(self):
        g = self._get_ibge(**{"8888": self._pim()})
        with mock.patch.object(r, "get", g), mock.patch.object(r, "debug", {"avisos": [], "erros": []}) as dbg:
            out = r.producao_industrial()
        self.assertEqual(set(out), {"sa", "idx", "mm", "yoy", "a12"})
        self.assertEqual(len(out["sa"]), 62)
        self.assertEqual(out["sa"][0][0], "2021-08")
        idx = lambda i: 100 + 0.1 * i + ((i % 12) - 6) * 0.3
        self.assertAlmostEqual(out["yoy"][-1][1], (idx(61) / idx(49) - 1) * 100, places=3)   # mês/mesmo mês, não o acumulado no ano (9,9)
        self.assertNotEqual(out["yoy"][-1][1], 9.9)
        self.assertLess(abs(out["a12"][-1][1]), 5)
        self.assertEqual(len(out["yoy"]), 50)
        self.assertRegex(out["sa"][-1][0], r"^\d{4}-\d{2}$")
        self.assertEqual(len(g.urls), 1)
        self.assertIn("/t/8888/n1/all/v/all/p/last%2062/c544/all", g.urls[0])   # sem classificação o SIDRA devolve só '..'
        self.assertTrue(any("calculadas aqui: nenhuma" in a for a in dbg["avisos"]))
        ignoradas = " ".join(a for a in dbg["avisos"] if a.startswith("Indústria: linhas ignoradas"))
        self.assertIn("acumulada no ano", ignoradas)       # acumulado no ano fica de fora

    def test_calcula_variacoes_quando_o_ibge_nao_devolve(self):
        with mock.patch.object(r, "get", self._get_ibge(**{"8888": self._pim(com_variacoes=False)})), mock.patch.object(r, "debug", {"avisos": [], "erros": []}) as dbg:
            out = r.producao_industrial()
        sa = lambda i: 101 + 0.1 * i + (i % 3) * 0.2
        idx = lambda i: 100 + 0.1 * i + ((i % 12) - 6) * 0.3
        self.assertAlmostEqual(out["mm"][-1][1], (sa(61) / sa(60) - 1) * 100, places=1)
        self.assertAlmostEqual(out["yoy"][-1][1], (idx(61) / idx(49) - 1) * 100, places=1)
        self.assertGreater(len(out["a12"]), 30)
        self.assertTrue(any("calculadas aqui: ['mm', 'yoy', 'a12']" in a for a in dbg["avisos"]))

    def test_varejo_usa_so_volume_e_busca_o_ampliado_na_8881(self):
        g = self._get_ibge(**{"8880": self._pmc(), "8881": self._pmc()})
        with mock.patch.object(r, "get", g), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            out = r.varejo()
        self.assertEqual(set(out), {"restrito", "ampliado"})
        self.assertEqual(len(out["restrito"]["sa"]), 62)
        self.assertEqual(len(out["ampliado"]["sa"]), 62)
        self.assertTrue(all("/c11046/all" in u for u in g.urls))
        self.assertEqual(len(g.urls), 2)

    def test_varejo_ignora_receita_nominal(self):
        linhas = self._pmc(valor=lambda cod, i: None)
        for x in linhas[1:]:
            if "receita" in x["D4N"]:
                x["V"] = "9999.0"             # se a receita entrasse, o índice sairia fora da faixa e o robô recusaria
        with mock.patch.object(r, "get", self._get_ibge(**{"8880": linhas})), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            out = r.varejo()
        self.assertEqual(set(out), {"restrito"})
        self.assertLess(max(v for _, v in out["restrito"]["sa"]), 120)

    def test_varejo_sem_ampliado_segue_so_com_restrito(self):
        with mock.patch.object(r, "get", self._get_ibge(**{"8880": self._pmc()})), mock.patch.object(r, "debug", {"avisos": [], "erros": []}) as dbg:
            out = r.varejo()
        self.assertEqual(set(out), {"restrito"})
        self.assertTrue(any("Varejo ampliado indisponível" in a for a in dbg["avisos"]))

    def test_ibge_recusa_atividade_ausente_celulas_vazias_e_indice_absurdo(self):
        linhas = self._sidra("PIMPF", "Seções e atividades industriais (CNAE 2.0)", ("2 Indústrias extrativas",))
        with mock.patch.object(r, "get", self._get_ibge(**{"8888": linhas})), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError):
                r.producao_industrial()
        vazio = self._pim(valor=lambda cod, i: "..")      # o que o SIDRA devolveu no primeiro teste real
        with mock.patch.object(r, "get", self._get_ibge(**{"8888": vazio})), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaisesRegex(RuntimeError, "nenhuma linha numérica"):
                r.producao_industrial()
        absurdo = self._pim(valor=lambda cod, i: "9000.00" if cod in ("12606", "12607") else None)
        with mock.patch.object(r, "get", self._get_ibge(**{"8888": absurdo})), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError):
                r.producao_industrial()

    def test_recusa_variacao_oficial_que_nao_confere_com_o_indice(self):
        """Foi o erro do primeiro dia: 'acumulada no ano' lida como 'mês/mesmo mês' (0,4 em vez de -2,5)."""
        linhas = self._pim()
        for x in linhas[1:]:
            if x["D2C"] == "11602":
                x["V"] = "9.90000"            # se o IBGE mudar o nome e a coluna errada entrar, o conferidor barra
        with mock.patch.object(r, "get", self._get_ibge(**{"8888": linhas})), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaisesRegex(RuntimeError, "não confere"):
                r.producao_industrial()

    def test_desloca_periodo_e_tipo_de_medida(self):
        self.assertEqual(r._desloca("202601", -1), "202512")
        self.assertEqual(r._desloca("202612", 1), "202701")
        self.assertEqual(r._desloca("202603", -12), "202503")
        self.assertEqual(r.medida_ibge("PIMPF - Número-índice com ajuste sazonal (2022=100) | 1 Indústria geral", "Número-índice"), "sa")
        self.assertEqual(r.medida_ibge("PIMPF - Número-índice (2022=100)", "Número-índice"), "idx")
        self.assertEqual(r.medida_ibge("PIMPF - Variação acumulada no ano", "%"), None)
        self.assertEqual(r.medida_ibge("PIMPF - Variação acumulada no ano (em relação ao mesmo período do ano anterior)", "%"), None)
        self.assertEqual(r.medida_ibge("PMC - Variação da média móvel trimestral, com ajuste sazonal", "%"), None)
        self.assertEqual(r.medida_ibge("PIMPF - Variação mês/mesmo mês do ano anterior", "%"), "yoy")
        self.assertEqual(r.medida_ibge("PMC - Variação mês/mês imediatamente anterior, com ajuste sazonal", "%"), "mm")
        self.assertEqual(r.medida_ibge("PMC - Variação acumulada em 12 meses", "%"), "a12")


class TestSetorExterno(unittest.TestCase):
    def _sgs(self, ca_mensal=lambda k: -3000.0 - k, ca_pib=lambda k: -2.5, idp=lambda k: 5000.0 + k, reservas=lambda k: 350000.0 + k, acoes=lambda k: ((k * 7) % 11 - 5) * 600.0):
        """Séries sintéticas: 120 meses mensais (2016-2025 e 2026 até outubro) e 4.000 dias úteis de reservas até hoje."""
        meses = [(dt.date(2016 + k // 12, k % 12 + 1, 1), k) for k in range(130)]
        hoje = r.HOJE
        dias = [(hoje - dt.timedelta(days=4000 - j), j) for j in range(4001)]

        def sgs(cod, ini):
            if cod == 22701:
                return [(d, ca_mensal(k)) for d, k in meses]
            if cod == 24419:  # soma móvel de 12 meses da série mensal
                return [(d, sum(ca_mensal(j) for j in range(k - 11, k + 1))) for d, k in meses if k >= 11]
            if cod == 23079:
                return [(d, ca_pib(k)) for d, k in meses if k >= 11]
            if cod == 22885:
                return [(d, idp(k)) for d, k in meses]
            if cod == 13621:
                return [(d, reservas(j)) for d, j in dias]
            if cod == 22927:
                return [(d, acoes(k)) for d, k in meses]
            raise AssertionError(cod)
        return sgs

    def test_externo_monta_series_e_confere_soma_de_12_meses(self):
        with mock.patch.object(r, "sgs", self._sgs()), mock.patch.object(r, "debug", {"avisos": [], "erros": []}) as dbg:
            out = r.setor_externo()
        self.assertEqual(set(out), {"ca_mensal", "ca_12m", "ca_pib", "idp_mensal", "acoes_mensal", "reservas", "reservas_ultima"})
        self.assertEqual(out["acoes_mensal"][-1][0], out["idp_mensal"][-1][0])
        self.assertEqual(out["ca_12m"][-1][0], out["ca_mensal"][-1][0])
        self.assertEqual(out["reservas"][-1][0], r.HOJE.strftime("%Y-%m"))  # último mês = último dia disponível
        self.assertEqual(out["reservas_ultima"][0], r.HOJE.isoformat())
        self.assertTrue(any(a.startswith("Reservas") for a in dbg["avisos"]))

    def test_acoes_de_estrangeiros_e_opcional_e_mantem_a_ultima_leitura(self):
        def sem_acoes(cod, ini):
            if cod == 22927:
                raise RuntimeError("SGS fora do ar")
            return self._sgs()(cod, ini)
        with mock.patch.object(r, "sgs", sem_acoes), mock.patch.object(r, "debug", {"avisos": [], "erros": []}) as dbg, mock.patch.object(r, "DADOS", Path("/nao/existe.json")):
            out = r.setor_externo()
        self.assertNotIn("acoes_mensal", out)                                 # o resto do setor externo segue
        self.assertIn("ca_mensal", out)
        self.assertTrue(any("o bloco fica de fora" in a for a in dbg["avisos"]))
        with tempfile.TemporaryDirectory() as tmp:
            arq = Path(tmp) / "dados.json"
            arq.write_text(json.dumps({"externo": {"acoes_mensal": [["2026-08", -1234.0]]}}), encoding="utf-8")
            with mock.patch.object(r, "sgs", sem_acoes), mock.patch.object(r, "debug", {"avisos": [], "erros": []}), mock.patch.object(r, "DADOS", arq):
                out = r.setor_externo()
        self.assertEqual(out["acoes_mensal"], [["2026-08", -1234.0]])         # mantém a anterior em vez de sumir da página

    def test_acoes_de_estrangeiros_recusa_unidade_errada(self):
        with mock.patch.object(r, "sgs", self._sgs(acoes=lambda k: 3.0 + (k % 5))), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            self.assertIn("acoes_mensal", r.setor_externo())                  # valores pequenos mas plausíveis (US$ milhões)
        with mock.patch.object(r, "sgs", self._sgs(acoes=lambda k: 3_000_000.0)), mock.patch.object(r, "debug", {"avisos": [], "erros": []}) as dbg, mock.patch.object(r, "DADOS", Path("/nao/existe.json")):
            out = r.setor_externo()                                           # em dólares, não em milhões: fora da faixa
        self.assertNotIn("acoes_mensal", out)
        self.assertTrue(any("fora do esperado" in a for a in dbg["avisos"]))

    def test_externo_recusa_serie_acumulada_que_nao_bate_com_a_mensal(self):
        sgs = self._sgs()

        def torta(cod, ini):
            return [(d, v * 3) for d, v in sgs(cod, ini)] if cod == 24419 else sgs(cod, ini)
        with mock.patch.object(r, "sgs", torta), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError) as e:
                r.setor_externo()
        self.assertIn("não bate", str(e.exception))

    def test_externo_recusa_sinal_trocado_unidade_errada_e_reservas_velhas(self):
        with mock.patch.object(r, "sgs", self._sgs(ca_pib=lambda k: 2.5)), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError):
                r.setor_externo()
        with mock.patch.object(r, "sgs", self._sgs(idp=lambda k: 5.0)), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError):  # IDP em US$ bilhões no lugar de milhões
                r.setor_externo()
        with mock.patch.object(r, "sgs", self._sgs(reservas=lambda k: 355.0)), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError):  # reservas em US$ bilhões
                r.setor_externo()
        velhas = self._sgs()
        with mock.patch.object(r, "sgs", lambda cod, ini: velhas(cod, ini)[:-60] if cod == 13621 else velhas(cod, ini)), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError):
                r.setor_externo()

    def _comex(self, n=142, exp=lambda k: 3.0e10 + k * 1e8, imp=lambda k: 2.4e10 + k * 5e7):
        meses = [f"{2015 + k // 12}-{k % 12 + 1:02d}" for k in range(n)]
        return {"mes": meses[-1], "mensal": {"export": [{"mes": m, "fob": exp(k), "kg": 1} for k, m in enumerate(meses)],
                                              "import": [{"mes": m, "fob": imp(k), "kg": 1} for k, m in enumerate(meses)]}}

    def test_balanca_le_comex_em_us_milhoes(self):
        comex = self._comex()
        hoje = dt.date(2026, 11, 13)
        with mock.patch.object(r, "get", lambda *a, **k: FakeResp(comex)), mock.patch.object(r, "sgs", lambda cod, ini: [(dt.date(2026, 9, 1), 7000.0)]), \
                mock.patch.object(r, "HOJE", hoje), mock.patch.object(r, "debug", {"avisos": [], "erros": []}) as dbg:
            out = r.balanca()
        self.assertEqual(out["mes"], "2026-10")
        self.assertEqual(len(out["export"]), 142)
        self.assertAlmostEqual(out["export"][-1][1], (3.0e10 + 141e8) / 1e6, places=1)  # US$ milhões
        self.assertTrue(any("22707" in a for a in dbg["avisos"]))

    def test_balanca_recusa_dado_curto_em_dolar_inteiro_ou_velho(self):
        hoje = dt.date(2026, 11, 13)
        for comex in (self._comex(n=30), self._comex(exp=lambda k: 3.0e4, imp=lambda k: 2.4e4), self._comex(n=100)):
            with mock.patch.object(r, "get", lambda *a, **k: FakeResp(comex)), mock.patch.object(r, "sgs", lambda *a: []), \
                    mock.patch.object(r, "HOJE", hoje), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
                with self.assertRaises(RuntimeError):
                    r.balanca()

    def test_balanca_segue_sem_a_conferencia_do_bcb(self):
        def quebra(*a):
            raise RuntimeError("fora do ar")
        with mock.patch.object(r, "get", lambda *a, **k: FakeResp(self._comex())), mock.patch.object(r, "sgs", quebra), \
                mock.patch.object(r, "HOJE", dt.date(2026, 11, 13)), mock.patch.object(r, "debug", {"avisos": [], "erros": []}) as dbg:
            out = r.balanca()
        self.assertEqual(out["mes"], "2026-10")
        self.assertTrue(any("não feita" in a for a in dbg["avisos"]))


class TestBolsaFamilia(unittest.TestCase):
    UFS = ["11", "12", "13", "14", "15", "16", "17", "21", "22", "23", "24", "25", "26", "27", "28", "29", "31", "32", "33", "35", "41", "42", "43", "50", "51", "52", "53"]

    def setUp(self):
        self.codigos = [f"{uf}{i:04d}" for uf in self.UFS for i in range(210)]  # 5.670 municípios de mentira
        self.tmp = tempfile.TemporaryDirectory()
        self.arq = Path(self.tmp.name) / "bf.json"
        self.addCleanup(self.tmp.cleanup)

    def _sidra_pop(self):
        cab = {"NC": "Nível Territorial (Código)", "V": "Valor", "D1C": "Município (Código)", "D1N": "Município", "D3C": "Ano (Código)"}
        return [cab] + [{"NC": "6", "V": "37500", "D1C": c + "0", "D1N": f"Cidade {c} - {r_uf(c)}", "D3C": "2026"} for c in self.codigos]

    def _doc(self, c, k, escala=1.0):
        f = int((3000 + int(c[2:]) % 800) * escala) + k  # ~19 milhões de famílias no total, como o programa de verdade
        return {"ibge": c, "anomes": "x", "f": f, "p": f * 2.5, "v": f * 680.0}

    def _get(self, meses_publicados, escala=lambda ym: 1.0, falha_em=(), linhas_por_pagina=None):
        """API fake: meses não publicados voltam sem documentos; `linhas_por_pagina` limita o `rows` para testar a paginação."""
        chamadas = []

        def get(url, params=None, **kw):
            if "/t/6579/" in url:
                return FakeResp(self._sidra_pop())
            chamadas.append(params)
            fq = params["fq"]
            ym = next(x.split(":")[1] for x in fq if x.startswith("anomes_s:"))
            ym = f"{ym[:4]}-{ym[4:]}"
            if ym in falha_em:
                raise RuntimeError("servidor fora do ar")
            if ym not in meses_publicados:
                return FakeResp({"response": {"numFound": 0, "start": 0, "docs": []}})
            k = meses_publicados.index(ym)
            todas = [self._doc(c, k, escala(ym)) for c in self.codigos]
            ini, n = int(params["start"]), min(int(params["rows"]), linhas_por_pagina or 10**9)
            return FakeResp({"response": {"numFound": len(todas), "start": ini, "docs": todas[ini:ini + n]}})
        get.chamadas = chamadas
        return get

    def _roda(self, get, hoje=dt.date(2026, 11, 13), inicio="2023-03"):
        with mock.patch.object(r, "get", get), mock.patch.object(r, "BF_ARQ", self.arq), mock.patch.object(r, "HOJE", hoje), \
                mock.patch.object(r, "BF_INICIO", inicio), mock.patch.object(r, "debug", {"avisos": [], "erros": []}) as dbg:
            out = r.bolsa_familia()
        return out, dbg

    def test_baixa_os_meses_publicados_e_ignora_o_corrente_sem_dados(self):
        pub = [f"{2023 + (2 + k) // 12}-{(2 + k) % 12 + 1:02d}" for k in range(44)]  # 2023-03 .. 2026-10
        self.assertEqual(pub[-1], "2026-10")
        out, dbg = self._roda(self._get(pub))
        d = json.loads(self.arq.read_text(encoding="utf-8"))
        self.assertEqual(sorted(d["meses"])[0], "2023-03")
        self.assertEqual(sorted(d["meses"])[-1], "2026-10")  # 2026-11 ainda não saiu
        self.assertEqual(len(d["meses"]), 44)
        self.assertEqual(len(d["nomes"]), 5670)
        self.assertEqual(d["nomes"][self.codigos[0]][1], r_uf(self.codigos[0]))
        c = self.codigos[7]
        self.assertEqual(d["meses"]["2026-10"][c][:2], [self._doc(c, 43)["f"], int(round(self._doc(c, 43)["p"]))])
        self.assertEqual(out["ultimo"], "2026-10")
        self.assertTrue(any("sem dados" in a and "2026-11" in a for a in dbg["avisos"]))

    def test_gov_br_bloqueado_usa_o_caminho_alternativo(self):
        """21/11/2026: o MDS passou a recusar a conexão do GitHub. A consulta vai pelo leitor, que devolve o JSON como texto."""
        pub = ["2026-09", "2026-10"]
        direto = self._get(pub)
        urls = []

        def bloqueado(url, params=None, **kw):
            if "/t/6579/" in url:
                return direto(url, params, **kw)
            raise RuntimeError(f"{url} falhou: ConnectionError(ProtocolError('Connection aborted.', ConnectionResetError(104)))")

        def leitor(url):
            from urllib.parse import parse_qs, urlparse
            urls.append(url)
            q = parse_qs(urlparse(url).query)
            corpo = direto(r.BF_URL, {"fq": q["fq"], "start": q["start"][0], "rows": q["rows"][0]}).json()
            return r._RespostaLeitor("Title: \n\nURL Source: " + url + "\n\n" + json.dumps(corpo), url)

        with mock.patch.object(r, "bf_alternativo", leitor), mock.patch.object(r, "_bf_via_leitor", False), \
                mock.patch.object(r, "bf_confere_aviso", lambda p: None):
            out, dbg = self._roda(bloqueado, hoje=dt.date(2026, 10, 20), inicio="2026-09")
        d = json.loads(self.arq.read_text(encoding="utf-8"))
        self.assertEqual(len(d["meses"]["2026-10"]), 5670)
        self.assertEqual(out["ultimo"], "2026-10")
        self.assertTrue(urls and all("rows=2000" in u and "fq=anomes_s%3A" in u and "fq=tipo_s%3Ames_mu" in u for u in urls))
        self.assertTrue(any("caminho alternativo" in a for a in dbg["avisos"]))

    def test_aviso_do_mds_atras_do_bloqueio_vira_manutencao(self):
        """22/11/2026: o MI Social redireciona para gov.br/mds/pt-br/avisos, e o www.gov.br recusa o GitHub. Sem seguir o
        redirecionamento, o robô vê o aviso e trata como manutenção (vai para o Portal), em vez de cair em "duas falhas seguidas"."""
        class Redireciona:
            status_code, headers = 302, {"location": "https://www.gov.br/mds/pt-br/avisos"}

        def bloqueado(url, params=None, **kw):
            raise RuntimeError("x falhou: ConnectionError(ProtocolError('Connection aborted.'))")
        import requests
        with mock.patch.object(r, "get", bloqueado), mock.patch.object(r, "_bf_via_leitor", False), \
                mock.patch.object(requests, "get", lambda *a, **k: Redireciona()), \
                mock.patch.object(r, "bf_alternativo", lambda u: self.fail("não devia usar o leitor")):
            with self.assertRaises(r.RespostaNaoJson) as ctx:
                r.bf_baixa_mes("2026-10")
        self.assertTrue(ctx.exception.manutencao)

    def test_pagina_de_aviso_pelo_leitor_tambem_e_manutencao(self):
        aviso = r._RespostaLeitor("Página Inicial\n Avisos\n\nCOMUNICADO DE SERVIÇO\n\nServiço indisponível", r.BF_URL)
        with mock.patch.object(r, "bf_get", lambda p: aviso):
            with self.assertRaises(r.RespostaNaoJson) as ctx:
                r.bf_baixa_mes("2026-10")
        self.assertTrue(ctx.exception.manutencao)

    def test_erro_que_nao_e_bloqueio_nao_usa_o_caminho_alternativo(self):
        def falha(url, params=None, **kw):
            raise RuntimeError("HTTP 500: erro interno")
        with mock.patch.object(r, "get", falha), mock.patch.object(r, "_bf_via_leitor", False), \
                mock.patch.object(r, "bf_alternativo", lambda u: self.fail("não devia usar o leitor")):
            with self.assertRaises(RuntimeError):
                r.bf_get({"rows": "10"})

    def test_pagina_quando_a_api_devolve_menos_que_o_total(self):
        pub = ["2026-09", "2026-10"]
        self._roda(self._get(pub, linhas_por_pagina=1000), hoje=dt.date(2026, 10, 20), inicio="2026-09")
        d = json.loads(self.arq.read_text(encoding="utf-8"))
        self.assertEqual(len(d["meses"]["2026-10"]), 5670)  # todas as páginas foram lidas

    def test_segunda_execucao_so_refaz_o_ultimo_mes_guardado(self):
        pub = ["2026-08", "2026-09"]
        get = self._get(pub)
        self._roda(get, hoje=dt.date(2026, 9, 20), inicio="2026-08")
        n1 = len(get.chamadas)
        self._roda(get, hoje=dt.date(2026, 9, 21), inicio="2026-08")
        self.assertEqual(len(get.chamadas) - n1, 1)  # só 2026-09 de novo (e a população já estava guardada)
        antes = self.arq.read_text(encoding="utf-8")
        self._roda(get, hoje=dt.date(2026, 9, 22), inicio="2026-08")
        self.assertEqual(self.arq.read_text(encoding="utf-8"), antes)  # arquivo idêntico: nenhum commit à toa

    def test_recusa_mes_incompleto_e_nao_guarda(self):
        pub = ["2026-08", "2026-09"]
        get = self._get(pub, escala=lambda ym: 0.3 if ym == "2026-09" else 1.0)  # setembro com 30% das famílias
        out, dbg = self._roda(get, hoje=dt.date(2026, 9, 20), inicio="2026-08")
        d = json.loads(self.arq.read_text(encoding="utf-8"))
        self.assertEqual(list(d["meses"]), ["2026-08"])
        self.assertTrue(any("recusado" in x and "2026-09" in x for x in dbg["erros"] + dbg["avisos"]))

    def test_mes_recusado_depois_de_historico_e_so_aviso_mas_no_primeiro_download_e_erro(self):
        pub = ["2026-08", "2026-09"]
        ruim = self._get(pub, escala=lambda ym: 0.3 if ym == "2026-09" else 1.0)
        self._roda(self._get(["2026-08"]), hoje=dt.date(2026, 8, 20), inicio="2026-08")  # histórico guardado
        _, dbg = self._roda(ruim, hoje=dt.date(2026, 9, 20), inicio="2026-08")
        self.assertEqual(dbg["erros"], [])
        self.assertTrue(any("recusado" in a for a in dbg["avisos"]))

    def test_duas_falhas_seguidas_abortam(self):
        pub = ["2026-08", "2026-09", "2026-10"]
        with self.assertRaises(RuntimeError):
            self._roda(self._get(pub, falha_em=("2026-10", "2026-09")), hoje=dt.date(2026, 10, 20), inicio="2026-08")

    def _html(self, url):
        class Html:
            status_code, headers, text, content = 200, {"content-type": "text/html"}, "<html>aviso</html>", b"<html>aviso</html>"

            def json(self):
                raise ValueError("Expecting value")
        Html.url = url
        return lambda u, params=None, **kw: FakeResp(self._sidra_pop()) if "/t/6579/" in u else Html()

    def test_pagina_html_no_lugar_do_json_dispara_a_sonda_uma_vez(self):
        with mock.patch.object(r, "bf_sonda") as sonda:
            with self.assertRaises(RuntimeError) as cm:
                self._roda(self._html("https://www.gov.br/captcha"), hoje=dt.date(2026, 10, 20), inicio="2026-08")
        self.assertEqual(sonda.call_count, 1)
        self.assertIn("captcha", str(cm.exception.__cause__))
        self.assertFalse(self.arq.exists())

    def test_mds_em_manutencao_nao_derruba_o_robo_nem_apaga_o_que_ja_existe(self):
        pub = ["2026-08", "2026-09", "2026-10"]
        self._roda(self._get(pub), hoje=dt.date(2026, 10, 20), inicio="2026-08")
        antes = self.arq.read_text(encoding="utf-8")
        with mock.patch.object(r, "bf_sonda") as sonda, mock.patch.object(r, "bf_baixa_mes_portal", side_effect=r.PortalIndisponivel("sem arquivo")):
            out, dbg = self._roda(self._html("https://www.gov.br/mds/pt-br/avisos"), hoje=dt.date(2026, 11, 13), inicio="2026-08")
        self.assertIsNone(out)
        self.assertEqual(sonda.call_count, 0)
        self.assertEqual(dbg["erros"], [])
        self.assertTrue(any("fora do ar" in a for a in dbg["avisos"]))
        self.assertEqual(self.arq.read_text(encoding="utf-8"), antes)

    def test_confere_mes_pega_unidade_e_total_absurdos(self):
        bom = {c: [3400, 8500, 2.3e6] for c in self.codigos}
        self.assertIsNone(r.bf_confere_mes("2026-10", bom, None))
        self.assertIn("municípios", r.bf_confere_mes("2026-10", dict(list(bom.items())[:100]), None))
        self.assertIn("milhões", r.bf_confere_mes("2026-10", {c: [1, 2, 680.0] for c in self.codigos}, None))
        self.assertIn("benefício médio", r.bf_confere_mes("2026-10", {c: [3400, 8500, 2.3e5] for c in self.codigos}, None))
        self.assertIn("pessoas", r.bf_confere_mes("2026-10", {c: [3400, 1700, 2.3e6] for c in self.codigos}, None))

    def test_populacao_recusa_resposta_incompleta(self):
        cab = {"V": "Valor", "D1C": "Município (Código)", "D1N": "Município", "D3C": "Ano (Código)"}
        curta = [cab] + [{"V": "1000", "D1C": "2927408", "D1N": "Salvador - BA", "D3C": "2026"}]
        with mock.patch.object(r, "get", lambda *a, **k: FakeResp(curta)), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError):
                r.bf_populacao()

    def test_meses_candidatos_vao_de_2023_03_ate_o_mes_atual(self):
        with mock.patch.object(r, "BF_INICIO", "2023-03"):
            m = r.bf_meses_candidatos(dt.date(2026, 11, 13))
        self.assertEqual(m[0], "2023-03")
        self.assertEqual(m[-1], "2026-11")
        self.assertEqual(len(m), 45)


def r_uf(codigo6):
    return {"11": "RO", "12": "AC", "13": "AM", "14": "RR", "15": "PA", "16": "AP", "17": "TO", "21": "MA", "22": "PI", "23": "CE", "24": "RN", "25": "PB", "26": "PE",
            "27": "AL", "28": "SE", "29": "BA", "31": "MG", "32": "ES", "33": "RJ", "35": "SP", "41": "PR", "42": "SC", "43": "RS", "50": "MS", "51": "MT", "52": "GO", "53": "DF"}[codigo6[:2]]


CAB_7060 = {"NC": "Nível Territorial (Código)", "NN": "Nível Territorial", "MC": "Unidade de Medida (Código)", "MN": "Unidade de Medida", "V": "Valor",
            "D1C": "Brasil (Código)", "D1N": "Brasil", "D2C": "Variável (Código)", "D2N": "Variável", "D3C": "Mês (Código)", "D3N": "Mês",
            "D4C": "Geral, grupo, subgrupo, item e subitem (Código)", "D4N": "Geral, grupo, subgrupo, item e subitem"}


def resposta_7060(cats, meses, variaveis, rotulo=lambda c, v: v["nome"] if v["nivel"] == "geral" else f"{c}.{v['nome']}"):
    """Rótulos como o IBGE escreve: 'Índice geral', '1.Alimentação e bebidas', '1101001.Carnes'."""
    linhas = [CAB_7060]
    for cod, v in cats.items():
        for var in variaveis:
            for m in meses:
                if m in v.get(var, {}):
                    linhas.append({"NC": "1", "NN": "Brasil", "MC": "2", "MN": "%", "V": str(v[var][m]), "D1C": "1", "D1N": "Brasil", "D2C": var, "D2N": "IPCA",
                                   "D3C": m.replace("-", ""), "D3N": m, "D4C": cod, "D4N": rotulo(cod, v)})
    return linhas


class TestComposicaoIPCA(unittest.TestCase):
    def roda(self, cats, ms, acum=True):
        def falso(url, *a, **k):
            if "/v/63,66/" in url:
                return FakeResp(resposta_7060(cats, ms, ["63", "66"]))
            if not acum:
                raise RuntimeError("fora do ar")
            a12 = {c: {"nivel": v["nivel"], "nome": v["nome"], "2265": {ms[-1]: 4.1}} for c, v in cats.items()}
            return FakeResp(resposta_7060(a12, ms, ["2265"]))
        with mock.patch.object(r, "get", falso), mock.patch.object(r, "debug", {"avisos": [], "erros": []}) as dbg:
            return r.ipca_composicao(), dbg

    def test_categoria_reconhece_o_nivel_pelo_codigo(self):
        self.assertEqual(r._ipca_categoria("Índice geral"), ("geral", "0", "Índice geral"))
        self.assertEqual(r._ipca_categoria("1.Alimentação e bebidas"), ("grupo", "1", "Alimentação e bebidas"))
        self.assertEqual(r._ipca_categoria("11.Alimentação no domicílio")[0], "subgrupo")
        self.assertEqual(r._ipca_categoria("1101.Tubérculos, raízes e legumes")[0], "item")
        self.assertEqual(r._ipca_categoria("1101002.Batata-inglesa"), ("subitem", "1101002", "Batata-inglesa"))
        self.assertIsNone(r._ipca_categoria("Rótulo estranho"))

    def test_monta_grupos_subitens_e_acumulado(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from exemplo import tabela_7060
        ms, cats = tabela_7060("2026-10", 13)
        out, dbg = self.roda(cats, ms)
        self.assertEqual(out["mes"], "2026-10")
        self.assertEqual(out["meses"], ms[1:])                      # 13 meses baixados, os 12 últimos ficam
        self.assertEqual(len(out["grupos"]), 9)
        self.assertEqual(out["grupos"][0]["nome"], "Alimentação e bebidas")
        self.assertEqual(len(out["grupos"][0]["v"]), 12)
        self.assertGreaterEqual(len(out["subitens"]), 60)
        self.assertEqual(out["grupos"][0]["acum12"], 4.1)
        self.assertEqual(out["geral"]["acum12"], 4.1)
        self.assertTrue(all(s["w"] > 0 for s in out["subitens"]))
        self.assertTrue(all(len(s["cod"]) == 7 and s["cod"][0] == s["grupo"] for s in out["subitens"]))
        soma = sum(g["w"][-1] * g["v"][-1] / 100 for g in out["grupos"])
        self.assertAlmostEqual(soma, out["geral"]["v"][-1], delta=0.02)

    def test_sem_o_acumulado_em_12_meses_o_resto_segue(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from exemplo import tabela_7060
        ms, cats = tabela_7060("2026-10", 13)
        out, dbg = self.roda(cats, ms, acum=False)
        self.assertIsNone(out["grupos"][0]["acum12"])
        self.assertTrue(any("sem o acumulado em 12 meses" in a for a in dbg["avisos"]))

    def test_soma_que_nao_bate_com_o_indice_geral_e_recusada(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from exemplo import tabela_7060
        ms, cats = tabela_7060("2026-10", 13)
        cats["0"]["63"][ms[-1]] += 0.4                              # índice geral não bate com os grupos
        with self.assertRaises(RuntimeError) as e:
            self.roda(cats, ms)
        self.assertIn("difere do índice geral", str(e.exception))

    def test_numero_de_grupos_errado_e_recusado(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from exemplo import tabela_7060
        ms, cats = tabela_7060("2026-10", 13)
        del cats["9"]
        with self.assertRaises(RuntimeError) as e:
            self.roda(cats, ms)
        self.assertIn("9 grupos", str(e.exception))

    def test_mes_faltando_no_meio_e_recusado(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from exemplo import tabela_7060
        ms, cats = tabela_7060("2026-10", 13)
        del cats["0"]["63"][ms[6]]
        with self.assertRaises(RuntimeError):
            self.roda(cats, ms)

    def test_mes_seguinte(self):
        self.assertEqual(r._mes_seguinte("2026-12"), "2027-01")
        self.assertEqual(r._mes_seguinte("2026-10"), "2026-11")


# ---------------------------------------------------------------- municípios
def _brasil_sintetico():
    """5.562 municípios sintéticos (código de 7 dígitos, estado, população)."""
    out = []
    for u2 in r.UF_SLUG:
        for k in range(1, 207):
            out.append((f"{u2}{k:05d}", f"Cidade {u2}-{k}", u2, 33_000 + k * 100))
    return out


def _n(nome):
    return r._norm_nome(nome)


class TestBolsaFamiliaPortal(unittest.TestCase):
    """Fonte alternativa: lista de pagamentos do Portal da Transparência (famílias e valor por município, sem pessoas)."""

    def _zip(self, linhas, nome="202609_NovoBolsaFamilia.csv", codif="latin-1", cab=None):
        import io
        import zipfile
        cab = cab or "MÊS COMPETÊNCIA;MÊS REFERÊNCIA;UF;CÓDIGO MUNICÍPIO SIAFI;NOME MUNICÍPIO;CPF FAVORECIDO;NIS FAVORECIDO;NOME FAVORECIDO;VALOR PARCELA"
        corpo = "\r\n".join([cab] + [";".join(l) for l in linhas]) + "\r\n"
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(nome, corpo.encode(codif))
        return buf.getvalue()

    def _linha(self, uf, mun, nis, valor, comp="202609", ref="202609"):
        return [comp, ref, uf, "1234", mun, "***.123.456-**", nis, "FAMILIA TESTE", valor]

    def _agrega(self, linhas, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            arq = Path(tmp) / "x.zip"
            arq.write_bytes(self._zip(linhas, **kw))
            return r.bf_portal_agrega(arq, "2026-09")

    def test_soma_por_municipio_e_ignora_parcelas_retroativas(self):
        agg, st = self._agrega([self._linha("BA", "SALVADOR", "1", "600,00"), self._linha("BA", "SALVADOR", "2", "1.150,50"),
                                self._linha("BA", "SALVADOR", "3", "150,00", ref="202608"),            # retroativa: não conta
                                self._linha("SP", "SÃO PAULO", "4", "650,00"), self._linha("SP", "SÃO PAULO", "4", "50,00", comp="202610")])
        self.assertEqual(agg[("BA", "SALVADOR")][:2], [2, 1750.5])
        self.assertEqual(agg[("SP", "SAOPAULO")][:2], [1, 650.0])
        self.assertEqual(st["retroativas"], 2)
        self.assertEqual(st["linhas"], 5)
        self.assertEqual(st["nis_distintos_salvador"], 2)

    def test_aceita_utf8_com_bom_e_datas_em_outros_formatos(self):
        agg, _ = self._agrega([self._linha("BA", "Santo Antônio de Jesus", "1", "600.00", comp="09/2026", ref="2026-09")], codif="utf-8-sig")
        self.assertEqual(list(agg.values())[0][:2], [1, 600.0])
        self.assertEqual(list(agg.values())[0][2], "Santo Antônio de Jesus")

    def test_cabecalho_inesperado_erra_mostrando_as_colunas(self):
        with self.assertRaises(RuntimeError) as cm:
            self._agrega([["a", "b"]], cab="A;B")
        self.assertIn("colunas inesperadas", str(cm.exception))

    def test_mapeia_pelo_nome_dentro_da_uf_e_aproxima_grafias_diferentes(self):
        nomes = {"292740": ["Salvador", "BA"], "351000": ["Salvador", "SP"], "120040": ["Florínia", "SP"], "330455": ["Rio de Janeiro", "RJ"]}
        agg = {("BA", "SALVADOR"): [10, 6000.0, "SALVADOR"], ("SP", "SALVADOR"): [3, 1800.0, "SALVADOR"],
               ("SP", "FLORINEA"): [4, 2400.0, "FLORINEA"], ("RJ", "RIODEJANEIRO"): [7, 4200.0, "RIO DE JANEIRO"], ("MG", "NAOEXISTE"): [1, 600.0, "NÃO EXISTE"]}
        mes, restam, aprox = r.bf_portal_mapeia(agg, nomes)
        self.assertEqual(mes["292740"], [10, None, 6000.0])
        self.assertEqual(mes["351000"], [3, None, 1800.0])
        self.assertEqual(mes["120040"], [4, None, 2400.0])          # Florinea -> Florínia
        self.assertEqual(mes["330455"], [7, None, 4200.0])
        self.assertEqual(restam, [("MG", "NÃO EXISTE", 1)])
        self.assertIn(("FLORINEA", "Florínia", "SP"), aprox)

    def test_mapeia_nomes_antigos_abreviados_e_com_parenteses(self):
        nomes = {"240020": ["Assú", "RN"], "240120": ["Arez", "RN"], "240130": ["Campo Grande", "RN"], "241030": ["Serra Caiada", "RN"], "251540": ["São Vicente do Seridó", "PB"],
                 "251396": ["São Domingos", "PB"], "330380": ["Paraty", "RJ"], "330455": ["Rio de Janeiro", "RJ"], "292740": ["Salvador", "BA"]}
        agg = {("RN", "ACU"): [9, 5400.0, "ACU"], ("RN", "ARES"): [8, 4800.0, "ARES"], ("RN", _n("CAMPO GRANDE (EX-AUGUSTO SEVERO)")): [7, 4200.0, "CAMPO GRANDE (EX-AUGUSTO SEVERO)"],
               ("RN", _n("SERRA CAIADA (EX-PRESIDENTE JUSCELINO)")): [6, 3600.0, "SERRA CAIADA (EX-PRESIDENTE JUSCELINO)"], ("PB", "SERIDO"): [5, 3000.0, "SERIDO"],
               ("PB", _n("SAO DOMINGOS DE POMBAL")): [4, 2400.0, "SÃO DOMINGOS DE POMBAL"], ("RJ", "PARATI"): [3, 1800.0, "PARATI"], ("RJ", _n("RIO DE JANEIRO")): [2, 1200.0, "RIO DE JANEIRO"],
               ("BA", "SALVADOR"): [10, 6000.0, "SALVADOR"]}
        mes, restam, aprox = r.bf_portal_mapeia(agg, nomes)
        self.assertEqual(restam, [])
        self.assertEqual({c: v[0] for c, v in mes.items()}, {"240020": 9, "240120": 8, "240130": 7, "241030": 6, "251540": 5, "251396": 4, "330380": 3, "330455": 2, "292740": 10})
        self.assertEqual(len(aprox), 5)                                    # Acu, Ares, Seridó, São Domingos de Pombal e Parati; os demais casam por igualdade
        self.assertEqual(sorted(a[1] for a in aprox), ["Arez", "Assú", "Paraty", "São Domingos", "São Vicente do Seridó"])

    def test_baixa_mes_recusa_quando_muitas_familias_ficam_sem_municipio(self):
        nomes = {"292740": ["Salvador", "BA"]}
        agg = {("BA", "SALVADOR"): [90, 54000.0, "SALVADOR"], ("BA", "OUTRO"): [10, 6000.0, "OUTRO"]}
        with mock.patch.object(r, "bf_portal_baixa", return_value=1_000_000), mock.patch.object(r, "bf_portal_agrega", return_value=(agg, {
                "cabecalho": [], "codificacao": "x", "linhas": 100, "retroativas": 0, "sem_data": 0, "municipios": 2, "linhas_salvador": 0, "nis_distintos_salvador": 0})), \
                mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            with self.assertRaises(RuntimeError) as cm:
                r.bf_baixa_mes_portal("2026-09", nomes)
        self.assertIn("sem município", str(cm.exception))

    def test_download_que_devolve_html_vira_portal_indisponivel(self):
        class Resp:
            status_code, headers, url, text = 200, {"content-type": "text/html"}, "https://portaldatransparencia.gov.br/erro", "<html>"

            def iter_content(self, n):
                yield b"<html>nao e zip</html>"
        with tempfile.TemporaryDirectory() as tmp, mock.patch("requests.get", lambda *a, **k: Resp()):
            with self.assertRaises(r.PortalIndisponivel):
                r.bf_portal_baixa("2026-09", Path(tmp) / "x.zip")

    def test_404_vira_portal_indisponivel(self):
        class Resp:
            status_code, headers, url, text = 404, {}, "u", "nada"
        with tempfile.TemporaryDirectory() as tmp, mock.patch("requests.get", lambda *a, **k: Resp()):
            with self.assertRaises(r.PortalIndisponivel):
                r.bf_portal_baixa("2026-11", Path(tmp) / "x.zip")

    def test_403_nos_dois_agentes_vira_portal_indisponivel_sem_esperar_a_toa(self):
        chamadas = []

        class Resp:
            status_code, headers, url, text = 403, {}, "u", '<?xml version="1.0"?><Error><Code>AccessDenied</Code></Error>'

        def get(*a, **k):
            chamadas.append(k["headers"]["User-Agent"])
            return Resp()
        with tempfile.TemporaryDirectory() as tmp, mock.patch("requests.get", get), mock.patch.object(r.time, "sleep") as dorme:
            with self.assertRaises(r.PortalIndisponivel) as cm:
                r.bf_portal_baixa("2026-11", Path(tmp) / "x.zip")
        self.assertEqual(len(chamadas), 2)                                  # robô e navegador
        self.assertIn("AccessDenied", str(cm.exception))
        self.assertLessEqual(sum(c.args[0] for c in dorme.call_args_list), 5)

    def test_meses_mais_novos_sem_arquivo_nao_impedem_os_anteriores(self):
        out, dbg, chamadas = self._roda(portal=["2026-08", "2026-09"])
        d = json.loads(self.arq.read_text(encoding="utf-8"))
        self.assertEqual(sorted(d["meses"]), ["2026-08", "2026-09"])        # 2026-11 e 2026-10 sem arquivo, 09 e 08 baixados
        self.assertEqual(dbg["erros"], [])
        self.assertEqual(chamadas[:4], ["2026-11", "2026-10", "2026-09", "2026-08"])

    # ---- orquestração: MDS fora do ar -> Portal
    def setUp(self):
        self.codigos = [f"{uf}{i:04d}" for uf in TestBolsaFamilia.UFS for i in range(210)]
        self.tmp = tempfile.TemporaryDirectory()
        self.arq = Path(self.tmp.name) / "bf.json"
        self.addCleanup(self.tmp.cleanup)

    def _sidra_pop(self):
        cab = {"NC": "Nível Territorial (Código)", "V": "Valor", "D1C": "Município (Código)", "D1N": "Município", "D3C": "Ano (Código)"}
        return [cab] + [{"NC": "6", "V": "37500", "D1C": c + "0", "D1N": f"Cidade {c} - {r_uf(c)}", "D3C": "2026"} for c in self.codigos]

    def _mes_portal(self, ym, escala=1.0):
        out = {}
        for c in self.codigos:
            f = int((3000 + int(c[2:]) % 800) * escala)
            out[c] = [f, None, f * 680.0]
        return out

    def _roda(self, mds_ok=False, portal=None, hoje=dt.date(2026, 11, 13), inicio="2026-08", mds_meses=()):
        html = TestBolsaFamilia._html(self, "https://www.gov.br/mds/pt-br/avisos")

        def get(url, params=None, **kw):
            if "/t/6579/" in url:
                return FakeResp(self._sidra_pop())
            if mds_ok:
                ym = next(x.split(":")[1] for x in params["fq"] if x.startswith("anomes_s:"))
                ym = f"{ym[:4]}-{ym[4:]}"
                if ym in mds_meses:
                    docs = [{"ibge": c, "anomes": "x", "f": 3000 + int(c[2:]) % 800, "p": (3000 + int(c[2:]) % 800) * 2.5, "v": (3000 + int(c[2:]) % 800) * 680.0} for c in self.codigos]
                    return FakeResp({"response": {"numFound": len(docs), "start": 0, "docs": docs if int(params["start"]) == 0 else []}})
                return FakeResp({"response": {"numFound": 0, "start": 0, "docs": []}})
            return html(url, params, **kw)
        chamadas = []

        def baixa(ym, nomes):
            chamadas.append(ym)
            if portal is not None and ym in portal:
                return self._mes_portal(ym)
            raise r.PortalIndisponivel("sem arquivo")
        with mock.patch.object(r, "get", get), mock.patch.object(r, "BF_ARQ", self.arq), mock.patch.object(r, "HOJE", hoje), mock.patch.object(r, "BF_INICIO", inicio), \
                mock.patch.object(r, "bf_baixa_mes_portal", baixa), mock.patch.object(r, "bf_sonda"), \
                mock.patch.object(r, "debug", {"avisos": [], "erros": []}) as dbg:
            out = r.bolsa_familia()
        return out, dbg, chamadas

    def test_com_o_mds_fora_do_ar_os_meses_vem_do_portal_sem_pessoas(self):
        out, dbg, chamadas = self._roda(portal=["2026-08", "2026-09", "2026-10"])
        d = json.loads(self.arq.read_text(encoding="utf-8"))
        self.assertEqual(sorted(d["meses"]), ["2026-08", "2026-09", "2026-10"])          # 2026-11 ainda sem arquivo
        self.assertEqual(d["origem"], {"2026-08": "portal", "2026-09": "portal", "2026-10": "portal"})
        c = self.codigos[5]
        self.assertIsNone(d["meses"]["2026-10"][c][1])
        self.assertIn("Portal da Transparência", d["fonte"])
        self.assertNotIn("MI Social", d["fonte"])
        self.assertEqual(dbg["erros"], [])
        self.assertTrue(any("usa o Portal da Transparência" in a for a in dbg["avisos"]))
        self.assertTrue(any("Portal da Transparência 2026-11" not in a and "sem arquivo" in a and "2026-11" in a for a in dbg["avisos"]))

    def test_segunda_rodada_so_refaz_o_ultimo_mes_do_portal(self):
        self._roda(portal=["2026-08", "2026-09", "2026-10"])
        antes = self.arq.read_text(encoding="utf-8")
        _, dbg, chamadas = self._roda(portal=["2026-08", "2026-09", "2026-10"])
        self.assertEqual([c for c in chamadas if c != "2026-11"], ["2026-10"])
        self.assertEqual(self.arq.read_text(encoding="utf-8"), antes)                   # nenhum commit à toa

    def test_mapeamento_antigo_refaz_todos_os_meses_do_portal(self):
        self._roda(portal=["2026-08", "2026-09", "2026-10"])
        d = json.loads(self.arq.read_text(encoding="utf-8"))
        self.assertEqual(d["mapa"], r.BF_PORTAL_MAPA)
        del d["mapa"]                                                        # arquivo gravado por uma versão anterior do mapeamento
        self.arq.write_text(json.dumps(d), encoding="utf-8")
        _, _, chamadas = self._roda(portal=["2026-08", "2026-09", "2026-10"])
        self.assertEqual(sorted(c for c in chamadas if c != "2026-11"), ["2026-08", "2026-09", "2026-10"])
        self.assertEqual(json.loads(self.arq.read_text(encoding="utf-8"))["mapa"], r.BF_PORTAL_MAPA)

    def test_novo_mes_do_portal_e_acrescentado_sem_mexer_nos_outros(self):
        self._roda(portal=["2026-08", "2026-09"], hoje=dt.date(2026, 10, 20))
        _, dbg, chamadas = self._roda(portal=["2026-08", "2026-09", "2026-10"], hoje=dt.date(2026, 11, 13))
        d = json.loads(self.arq.read_text(encoding="utf-8"))
        self.assertEqual(sorted(d["meses"]), ["2026-08", "2026-09", "2026-10"])
        self.assertNotIn("2026-08", chamadas)

    def test_mds_de_volta_troca_os_meses_do_portal_e_traz_as_pessoas_de_volta(self):
        self._roda(portal=["2026-08", "2026-09", "2026-10"])
        out, dbg, chamadas = self._roda(mds_ok=True, mds_meses=("2026-08", "2026-09", "2026-10"))
        d = json.loads(self.arq.read_text(encoding="utf-8"))
        c = self.codigos[5]
        self.assertTrue(all(d["meses"][m][c][1] for m in d["meses"]))
        self.assertNotIn("origem", d)
        self.assertIn("MDS/SAGI", d["fonte"])
        self.assertEqual(chamadas, [])

    def test_mds_e_portal_fora_do_ar_na_primeira_vez_nao_derruba_o_robo(self):
        out, dbg, _ = self._roda(portal=[])
        self.assertIsNone(out)
        self.assertEqual(dbg["erros"], [])
        self.assertFalse(self.arq.exists())
        self.assertTrue(any("nenhum mês disponível" in a for a in dbg["avisos"]))

    def test_duas_falhas_do_portal_param_a_coleta_sem_apagar_nada(self):
        self._roda(portal=["2026-08", "2026-09"], hoje=dt.date(2026, 10, 20))
        antes = self.arq.read_text(encoding="utf-8")
        html = TestBolsaFamilia._html(self, "https://www.gov.br/mds/pt-br/avisos")
        with mock.patch.object(r, "get", lambda u, p=None, **k: FakeResp(self._sidra_pop()) if "/t/6579/" in u else html(u, p, **k)), mock.patch.object(r, "BF_ARQ", self.arq), \
                mock.patch.object(r, "HOJE", dt.date(2026, 11, 13)), mock.patch.object(r, "BF_INICIO", "2026-08"), mock.patch.object(r, "bf_sonda"), \
                mock.patch.object(r, "bf_baixa_mes_portal", side_effect=RuntimeError("timeout")) as baixa, mock.patch.object(r, "debug", {"avisos": [], "erros": []}) as dbg:
            out = r.bolsa_familia()
        self.assertIsNone(out)
        self.assertEqual(baixa.call_count, 2)
        self.assertEqual(self.arq.read_text(encoding="utf-8"), antes)
        self.assertEqual(dbg["erros"], [])


class TestMunicipiosRobo(unittest.TestCase):
    def test_campos_do_pib_pelo_nome_da_variavel(self):
        c = r._pib_campo
        self.assertEqual(c("Produto Interno Bruto a preços correntes"), "pib")
        self.assertIsNone(c("Produto Interno Bruto per capita"))
        self.assertIsNone(c("Participação do valor adicionado bruto da indústria no total"))
        self.assertEqual(c("Valor adicionado bruto a preços correntes da agropecuária"), "agro")
        self.assertEqual(c("Valor adicionado bruto a preços correntes da indústria"), "ind")
        self.assertEqual(c("Valor adicionado bruto a preços correntes dos serviços, exclusive administração, defesa, educação e saúde públicas e seguridade social"), "serv")
        self.assertEqual(c("Valor adicionado bruto a preços correntes da administração, defesa, educação e saúde públicas e seguridade social"), "adm")
        self.assertEqual(c("Valor adicionado bruto a preços correntes total"), "va")
        self.assertEqual(c("Impostos, líquidos de subsídios, sobre produtos a preços correntes"), "imp")

    def test_slug_igual_ao_do_comex_e_do_oleo(self):
        self.assertEqual(r._slug("Luís Eduardo Magalhães - BA"), "luis-eduardo-magalhaes-ba")
        self.assertEqual(r._slug("Santa Bárbara d'Oeste - SP"), "santa-barbara-d-oeste-sp")
        self.assertEqual(r._slug("São Francisco do Conde"), "sao-francisco-do-conde")

    def test_receitas_do_anexo_i_c(self):
        itens = []
        for cod, conta, v in (("1.0.0.0.00.0.0", "Receitas Correntes", 900.0), ("1.1.0.0.00.0.0", "Impostos, Taxas e Contribuições de Melhoria", 200.0),
                              ("1.7.0.0.00.0.0", "Transferências Correntes", 600.0), ("1.1.1.2.02.0.0", "Imposto sobre a Propriedade Predial e Territorial Urbana", 80.0),
                              ("1.1.1.2.02.1.0", "IPTU - Principal", 70.0), ("2.4.0.0.00.0.0", "Transferências de Capital", 100.0),
                              ("7.1.0.0.00.0.0", "Receitas Intra-Orçamentárias", 50.0)):
            itens.append({"cod_conta": "RO" + cod, "conta": f"{cod} - {conta}", "coluna": "Receitas Brutas Realizadas", "valor": v})
            itens.append({"cod_conta": "RO" + cod, "conta": f"{cod} - {conta}", "coluna": "Previsão Inicial", "valor": v * 5})
        out = r.parse_receitas(itens)
        self.assertEqual(out["grupos"], {"1.1": 200.0, "1.7": 600.0, "2.4": 100.0})        # sem receita intra-orçamentária nem totais
        self.assertEqual(out["total"], 900.0)
        self.assertEqual(out["destaques"], {"iptu": 80.0})                                   # a linha-mãe, não o "IPTU - Principal"
        self.assertIsNone(r.parse_receitas([]))

    def test_despesas_do_anexo_i_e(self):
        itens = []
        for conta, emp, liq in (("10 - Saúde", 500.0, 450.0), ("12 - Educação", 400.0, 380.0), ("10.301 - Atenção Básica", 300.0, 250.0), ("Total das Despesas", 900.0, 830.0)):
            itens.append({"cod_conta": "FU" + conta[:2], "conta": conta, "coluna": "Despesas Empenhadas", "valor": emp})
            itens.append({"cod_conta": "FU" + conta[:2], "conta": conta, "coluna": "Despesas Liquidadas", "valor": liq})
        out = r.parse_despesas(itens)
        self.assertEqual(out["funcoes"], {"Saúde": 450.0, "Educação": 380.0})                # liquidadas, só funções (não subfunções nem total)
        self.assertEqual(out["total"], 830.0)

    def test_contas_que_nao_fecham_sao_recusadas(self):
        rec = [{"cod_conta": "RO1.7.0.0.00.0.0", "conta": "1.7.0.0.00.0.0 - Transferências Correntes", "coluna": "Receitas Brutas Realizadas", "valor": 1000.0}]
        des = [{"cod_conta": "FU10", "conta": "10 - Saúde", "coluna": "Despesas Liquidadas", "valor": 9000.0}]

        def falso(url, *a, **k):
            return FakeResp({"items": rec if "I-C" in url.replace("%20", " ") else des, "hasMore": False})
        with mock.patch.object(r, "get", falso), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            self.assertIsNone(r.mun_contas_de("2927408", 2025))

    def roda_tudo(self, siconfi_vazio=False, irmaos_falham=False, pib_quebrado=False, setores_so_no_ano_anterior=False):
        cidades = _brasil_sintetico()
        nomes_var = [("Produto Interno Bruto a preços correntes", "pib"), ("Produto Interno Bruto per capita", None),
                     ("Impostos, líquidos de subsídios, sobre produtos a preços correntes", "imp"), ("Valor adicionado bruto a preços correntes total", "va"),
                     ("Valor adicionado bruto a preços correntes da agropecuária", "agro"), ("Valor adicionado bruto a preços correntes da indústria", "ind"),
                     ("Valor adicionado bruto a preços correntes dos serviços, exclusive administração, defesa, educação e saúde públicas e seguridade social", "serv"),
                     ("Valor adicionado bruto a preços correntes da administração, defesa, educação e saúde públicas e seguridade social", "adm")]

        def falso(url, *a, **k):
            u = url.replace("%20", " ")
            if "/t/6579/" in u:
                ano = "2022" if "/p/2023" in u else "2025"
                return FakeResp([{"V": "Valor"}] + [{"D1C": c, "D1N": f"{n} - BA", "D3C": ano, "V": str(p)} for c, n, u2, p in cidades])
            if "/t/5938/" in u:
                u2 = u.split("n3 ")[1].split("/")[0]
                linhas = [{"V": "Valor"}]
                for c, n, u_, p in cidades:
                    if u_ != u2:
                        continue
                    pib = p * 40.0
                    comp = {"pib": pib, "imp": pib * 0.1, "va": pib * 0.9, "agro": pib * 0.09, "ind": pib * 0.2, "serv": pib * 0.4, "adm": pib * 0.21}
                    if pib_quebrado:
                        comp["serv"] = 0.0
                    ano = "2022" if "/p/2022" in u else "2023"
                    for nome, campo in nomes_var:
                        if setores_so_no_ano_anterior and ano == "2023" and campo not in (None, "pib"):
                            linhas.append({"D1C": c, "D1N": n, "D2N": nome, "D3C": ano, "V": "..."})        # o IBGE ainda não abriu o PIB mais novo por setor
                        else:
                            linhas.append({"D1C": c, "D1N": n, "D2N": nome, "D3C": ano, "V": str(comp[campo] if campo else 1.0)})
                return FakeResp(linhas)
            if "sitemap" in u:
                if irmaos_falham:
                    raise RuntimeError("sem rede")
                if "comexemnumeros" in u:
                    return mock.Mock(text="<urlset><url><loc>https://comexemnumeros.com.br/municipio/cidade-29-1-ba/</loc></url></urlset>")
                return mock.Mock(text="<urlset><url><loc>https://oleoemnumeros.com.br/royalties/bahia/cidade-29-2/</loc></url></urlset>")
            if "apidatalake" in u:
                if siconfi_vazio:
                    return FakeResp({"items": [], "hasMore": False})
                if "I-C" in u:
                    its = [{"cod_conta": f"RO{c}", "conta": f"{c} - X", "coluna": "Receitas Brutas Realizadas", "valor": v}
                           for c, v in (("1.1.0.0.00.0.0", 300.0), ("1.7.0.0.00.0.0", 700.0))]
                else:
                    its = [{"cod_conta": f"FU{c}", "conta": f"{c} - {n}", "coluna": "Despesas Liquidadas", "valor": v} for c, n, v in (("10", "Saúde", 400.0), ("12", "Educação", 500.0))]
                return FakeResp({"items": its, "hasMore": False})
            raise AssertionError(url)
        return falso

    def executa(self, envolve=None, **kw):
        falso = self.roda_tudo(**kw)
        if envolve:
            falso = envolve(falso)
        with tempfile.TemporaryDirectory() as tmp:
            arq = Path(tmp) / "municipios.json"
            with mock.patch.object(r, "get", falso), mock.patch.object(r, "MUN_ARQ", arq), mock.patch.object(r, "HOJE", dt.date(2026, 11, 14)), \
                    mock.patch.object(r, "MUN_ORCAMENTO_S", 60), mock.patch.object(r, "debug", {"avisos": [], "erros": []}) as dbg:
                out = r.municipios()
                return out, json.loads(arq.read_text(encoding="utf-8")), dbg

    def test_monta_o_arquivo_de_municipios(self):
        out, d, dbg = self.executa()
        self.assertEqual(len(d["nomes"]), 5562)
        self.assertEqual(d["pib_ano"], "2023")
        self.assertEqual(d["contas_ano"], 2025)
        self.assertGreater(len(d["sel"]), 100)
        self.assertEqual(d["sel"], sorted(d["sel"], key=lambda c: -d["pop"][c]))                 # as maiores primeiro
        self.assertTrue(all(d["pop"][c] >= r.MUN_POP_MIN or c in r.CAPITAIS or c in d["links"] for c in d["sel"]))
        c0 = d["sel"][0]
        self.assertEqual(d["contas"][c0]["ano"], 2025)
        self.assertEqual(d["contas"][c0]["rec"]["total"], 1000.0)
        self.assertEqual(list(d["contas"][c0]["des"]["funcoes"]), ["Educação", "Saúde"])
        self.assertEqual(out["com_contas"], len(d["sel"]))
        self.assertEqual(dbg["erros"], [])

    def test_sem_dado_na_siconfi_a_ficha_nao_quebra_e_nao_marca_erro(self):
        out, d, dbg = self.executa(siconfi_vazio=True)
        self.assertEqual(out["com_contas"], 0)
        self.assertEqual(dbg["erros"], [])
        self.assertTrue(d["pib"])

    def test_sitemaps_fora_do_ar_mantem_o_resto(self):
        out, d, dbg = self.executa(irmaos_falham=True)
        self.assertEqual(d["links"], {})
        self.assertTrue(any("Sites irmãos" in a for a in dbg["avisos"]))

    def test_pib_com_setores_que_nao_somam_publica_so_o_total(self):
        out, d, dbg = self.executa(pib_quebrado=True)
        c = next(iter(d["pib"]))
        self.assertEqual(list(d["pib"][c]), ["pib"])
        self.assertEqual(d["setores"], {})
        self.assertEqual(d["setores_ano"], "")
        self.assertTrue(any("só o PIB" in a for a in dbg["avisos"]))

    def test_setores_normais_ficam_em_campo_proprio_com_o_ano_do_pib(self):
        out, d, dbg = self.executa()
        c = d["sel"][0]
        self.assertEqual(list(d["pib"][c]), ["pib"])
        self.assertEqual(sorted(d["setores"][c]), ["adm", "agro", "imp", "ind", "serv"])
        self.assertEqual(d["setores_ano"], "2023")

    def test_pib_novo_sem_setores_usa_os_setores_do_ano_anterior(self):
        out, d, dbg = self.executa(setores_so_no_ano_anterior=True)
        c = d["sel"][0]
        self.assertEqual(d["pib_ano"], "2023")
        self.assertEqual(d["setores_ano"], "2022")
        self.assertEqual(sorted(d["setores"][c]), ["adm", "agro", "imp", "ind", "serv"])
        self.assertTrue(any("setores de 2022 para" in a for a in dbg["avisos"]))
        self.assertEqual(dbg["erros"], [])

    def test_setores_ja_guardados_sao_reaproveitados_sem_refazer_a_busca_pesada(self):
        _, d1, _ = self.executa(setores_so_no_ano_anterior=True)               # primeira rodada: acha os setores de 2022
        consultas = []
        base = self.roda_tudo(setores_so_no_ano_anterior=True)

        def contando(url, *a, **k):
            if "/t/5938/" in url:
                consultas.append(url.replace("%20", " "))
            return base(url, *a, **k)
        with tempfile.TemporaryDirectory() as tmp:
            arq = Path(tmp) / "municipios.json"
            arq.write_text(json.dumps(d1), encoding="utf-8")
            for hoje, esperado in ((dt.date(2026, 11, 14), 0), (dt.date(2026, 11, 15), 1)):       # sábado reaproveita; domingo tenta de novo
                consultas.clear()
                with mock.patch.object(r, "get", contando), mock.patch.object(r, "MUN_ARQ", arq), mock.patch.object(r, "HOJE", hoje), \
                        mock.patch.object(r, "MUN_ORCAMENTO_S", 60), mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
                    r.municipios()
                extras = [c for c in consultas if "/p/last 1" not in c]
                self.assertEqual(bool(extras), bool(esperado), hoje)
                self.assertEqual(json.loads(arq.read_text(encoding="utf-8"))["setores_ano"], "2022")

    def test_http_429_espera_mais_antes_de_tentar_de_novo(self):
        class Resp:
            def __init__(self, status, headers=None):
                self.status_code, self.text, self.headers = status, "limite", headers or {}
        respostas = iter([Resp(429), Resp(429, {"Retry-After": "40"}), Resp(200)])
        esperas = []
        with mock.patch("requests.get", lambda *a, **k: next(respostas)), mock.patch.object(r.time, "sleep", esperas.append):
            self.assertEqual(r.get("https://exemplo.test/x").status_code, 200)
        self.assertEqual(len(esperas), 2)
        self.assertGreaterEqual(esperas[0], 15)
        self.assertEqual(esperas[1], 40)

    def test_populacao_do_pib_vem_da_estimativa_do_mesmo_ano_quando_existe(self):
        out, d, dbg = self.executa()
        self.assertEqual(d["pop_pib_ano"], "2022")                 # o fixture devolve "2022" para o período pedido
        self.assertTrue(any("PIB per capita: PIB de 2023 dividido pela população de 2022" in a for a in dbg["avisos"]))

    def test_sem_estimativa_do_ano_do_pib_usa_o_censo_2022(self):
        def envolve(base):
            def f(url, *a, **k):
                u = url.replace("%20", " ")
                if "/t/6579/" in u and "/p/2023" in u:
                    return FakeResp([{"V": "Valor"}])                              # o SIDRA não tem estimativa para 2023
                if "/t/4714/" in u:
                    return FakeResp([{"V": "Valor"}] + [{"D1C": c, "D1N": f"{n} - {u2}", "D3C": "2022", "V": str(p - 1000)} for c, n, u2, p in _brasil_sintetico()])
                return base(url, *a, **k)
            return f
        out, d, dbg = self.executa(envolve=envolve)
        self.assertEqual(d["pop_pib_ano"], "2022")
        c = d["sel"][0]
        self.assertEqual(d["pop_pib"][c], d["pop"][c] - 1000)                      # veio do Censo, não da estimativa mais recente
        self.assertEqual(dbg["erros"], [])

    def test_sem_nenhuma_populacao_do_ano_cai_na_mais_recente_e_avisa(self):
        def envolve(base):
            def f(url, *a, **k):
                u = url.replace("%20", " ")
                if ("/t/6579/" in u and "/p/2023" in u) or "/t/4714/" in u:
                    return FakeResp([{"V": "Valor"}])
                return base(url, *a, **k)
            return f
        out, d, dbg = self.executa(envolve=envolve)
        self.assertEqual(d["pop_pib_ano"], d["pop_ano"])
        self.assertEqual(d["pop_pib"], d["pop"])
        self.assertTrue(any("sem população de 2023 nem Censo 2022" in a for a in dbg["avisos"]))
        self.assertEqual(dbg["erros"], [])

    def test_diagnostico_do_pib_mostra_quantos_valores_vieram_por_campo(self):
        out, d, dbg = self.executa()
        self.assertTrue(any("campos com valor numérico" in a and "'agro'" in a for a in dbg["avisos"]))


class TestGetTentaDeNovo(unittest.TestCase):
    """O SGS às vezes responde 200 com corpo vazio, ou 304: o robô tem que tentar de novo em vez de falhar."""

    def _resp(self, status, texto):
        class R:
            status_code = status
            text = texto
            headers = {}

            def json(self):
                return json.loads(texto)
        return R()

    def test_corpo_vazio_e_304_sao_tentados_de_novo(self):
        respostas = iter([self._resp(200, ""), self._resp(304, ""), self._resp(200, '[{"data":"01/01/2026","valor":"1"}]')])
        with mock.patch("requests.get", lambda *a, **k: next(respostas)), mock.patch.object(r.time, "sleep", lambda s: None):
            self.assertEqual(r.get("http://x", json=True).json()[0]["valor"], "1")

    def test_desiste_depois_das_tentativas(self):
        with mock.patch("requests.get", lambda *a, **k: self._resp(200, "")), mock.patch.object(r.time, "sleep", lambda s: None):
            with self.assertRaises(RuntimeError):
                r.get("http://x", tentativas=3, json=True)


if __name__ == "__main__":
    unittest.main()


class TestJuros(unittest.TestCase):
    """Juros por banco (Banco Central, API taxaJuros v2): última publicação, a de 4 semanas antes e a série mensal."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.arq = Path(self.tmp.name) / "juros.json"

    def tearDown(self):
        self.tmp.cleanup()

    def _get(self):
        def linha(ini, mod, pos, banco, am, seg="PESSOA FÍSICA"):
            return {"InicioPeriodo": ini, "FimPeriodo": "2026-11-20", "Segmento": seg, "Modalidade": mod, "Posicao": pos,
                    "InstituicaoFinanceira": banco, "cnpj8": "00000000", "TaxaJurosAoMes": am, "TaxaJurosAoAno": round(((1 + am / 100) ** 12 - 1) * 100, 2)}
        base = [linha("2026-11-14", "Crédito pessoal não consignado - Prefixado", i + 1, f"BANCO {i}", 2 + i / 10) for i in range(40)]
        base += [linha("2026-11-14", "Cheque especial - Prefixado", i + 1, f"BANCO {i}", 7 + i / 10) for i in range(20)]
        antes = [dict(x, InicioPeriodo="2026-10-16", TaxaJurosAoMes=x["TaxaJurosAoMes"] + 0.1) for x in base]

        def fake(url, params=None, **kw):
            q = url
            if "TaxasJurosMensalPorMes" in q:
                if "%24select=anoMes" in q or "$select=anoMes" in q:
                    return FakeResp({"value": [{"anoMes": "2026-10"}]})
                return FakeResp({"value": [{"Mes": "Out-2026", "anoMes": "2026-10", "Modalidade": "Cartão de crédito - rotativo total - Prefixado",
                                            "Posicao": 1, "InstituicaoFinanceira": "BANCO 1", "cnpj8": "1", "TaxaJurosAoMes": 14.5, "TaxaJurosAoAno": 409.0},
                                           {"Mes": "Out-2026", "anoMes": "2026-10", "Modalidade": "Cheque especial - Prefixado",
                                            "Posicao": 1, "InstituicaoFinanceira": "BANCO 1", "cnpj8": "1", "TaxaJurosAoMes": 7.0, "TaxaJurosAoAno": 125.0}]})
            if "select=FimPeriodo" in q:
                return FakeResp({"value": [{"FimPeriodo": "2026-11-20"}]})
            if "select=InicioPeriodo" in q:
                ate = "le%20'2026-10" in q
                return FakeResp({"value": [{"InicioPeriodo": "2026-10-16" if ate else "2026-11-14"}]})
            if "2026-10-16" in q:
                return FakeResp({"value": antes})
            return FakeResp({"value": base})
        return fake

    def test_baixa_atual_anterior_e_mensal_sem_repetir_modalidade(self):
        dbg = {"avisos": [], "erros": []}
        with mock.patch.object(r, "get", self._get()), mock.patch.object(r, "JUROS_ARQ", self.arq), mock.patch.object(r, "debug", dbg):
            out = r.juros()
        d = json.loads(self.arq.read_text(encoding="utf-8"))
        self.assertEqual(out["inicio"], "2026-11-14")
        self.assertEqual((d["fim"], d["inicio_anterior"], d["mes"]), ("2026-11-20", "2026-10-16", "2026-10"))
        self.assertEqual(len(d["atual"]), 60)
        self.assertEqual(len(d["anterior"]), 60)
        self.assertEqual(d["atual"][0][:4], ["PESSOA FÍSICA", "Crédito pessoal não consignado - Prefixado", 1, "BANCO 0"])
        # cheque especial já está na série diária: da mensal só entra o rotativo do cartão
        self.assertEqual([x[1] for x in d["mensal"]], ["Cartão de crédito - rotativo total - Prefixado"])
        self.assertEqual(dbg["juros"]["linhas"], 60)


class TestFocusHistorico(unittest.TestCase):
    def _get(self, url, *a, **k):
        # dois dias na mesma semana (fica o último), base 0 e base 1 (fica a 0), anos fora da janela ignorados
        linhas = [
            {"Data": "2026-11-16", "DataReferencia": "2026", "Mediana": 5.0, "baseCalculo": 0},
            {"Data": "2026-11-20", "DataReferencia": "2026", "Mediana": 5.2, "baseCalculo": 0},
            {"Data": "2026-11-20", "DataReferencia": "2026", "Mediana": 9.9, "baseCalculo": 1},
            {"Data": "2026-11-20", "DataReferencia": "2027", "Mediana": 4.5, "baseCalculo": 0},
            {"Data": "2026-11-13", "DataReferencia": "2026", "Mediana": 4.9, "baseCalculo": 0},
            {"Data": "2026-11-20", "DataReferencia": "2030", "Mediana": 3.0, "baseCalculo": 0},
        ]
        return FakeResp({"value": linhas})

    def test_uma_mediana_por_semana(self):
        with mock.patch.object(r, "HOJE", dt.date(2026, 11, 26)), mock.patch.object(r, "get", self._get), \
                mock.patch.object(r, "debug", {"avisos": [], "erros": []}):
            out = r.focus_historico()
        self.assertEqual(out["semanas"], ["2026-11-13", "2026-11-20"])
        self.assertEqual(out["anos"], [2025, 2026, 2027])
        self.assertEqual(out["ind"]["IPCA"]["2026"], [4.9, 5.2])
        self.assertEqual(out["ind"]["IPCA"]["2027"], [None, 4.5])
        self.assertEqual(out["ind"]["IPCA"]["2025"], [None, None])
