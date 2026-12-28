import datetime as dt
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
sys.path.insert(0, str(RAIZ / "tests"))

import gerar_site as g  # noqa: E402
from exemplo import AREAS, balanca_exemplo, bf_exemplo, dados_exemplo, externo_exemplo, gravar, gravar_bf, gravar_mun, municipios_exemplo  # noqa: E402


def sem_dados(t: str) -> str:
    """Remove as tabelas recolhidas 'Ver os dados do gráfico' para contar só as tabelas da página."""
    return re.sub(r'<details class="dados".*?</details>', "", t, flags=re.S)


class TestSite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls.tmp.name)
        cls.dados = gravar(tmp / "dados.json")
        cls.saida = tmp / "docs"
        cls.caminhos = g.gerar(cls.dados, cls.saida)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ler(self, rel):
        return (self.saida / rel).read_text(encoding="utf-8")

    def test_radar_do_municipio(self):
        """Radar: bloco de lista de espera na ficha e no FPM, com consentimento, eventos por cidade e aviso na privacidade."""
        m = {"nome": "Sant'Ana <do> Sul", "sigla": "BA", "cod": "2900000", "links": {}}
        h = g.radar_card(m, "fpm")
        for trecho in ('data-goatcounter-click="radar/clique/fpm/2900000"', 'data-evento="radar/cadastro/fpm/2900000"', 'type="checkbox" name="consentimento"',
                       'href="/privacidade/#radar"', "R$ 29,90 por mês", "O Radar ainda não existe", "não gera cobrança"):
            self.assertIn(trecho, h)
        self.assertEqual(h.count(" required"), 2)                 # e-mail e consentimento
        self.assertNotIn("<do>", h)
        self.assertNotIn("royalties", h)                         # só cita o que a cidade tem
        todos = g.radar_card({**m, "links": {"oleo": "/x/", "comex": "/y/"}}, "ficha")
        self.assertIn("FPM, royalties e exportações", todos)
        self.assertIn('id="radar"', self.ler("privacidade/index.html"))
        self.assertTrue((self.saida / "assets" / "radar.js").exists())

    def test_links_da_bio_do_instagram(self):
        """/links/: um botão por portal da família e o apoio (7), fora do Google; o rodapé mostra o @ do Instagram."""
        t = self.ler("links/index.html")
        miolo = t.split('<ul class="links-bio">')[1].split("</ul>")[0]
        self.assertEqual(miolo.count("<li>"), 7)
        for dom in ("oleoemnumeros", "comexemnumeros", "vooemnumeros", "economiaemnumeros", "imoveisemnumeros", "investimentoemnumeros"):
            self.assertIn(f'href="https://{dom}.com.br/"', miolo)
        self.assertIn('href="https://apoia.se/familiaemnumeros"', miolo)
        self.assertEqual(miolo.count("data-goatcounter-click"), 7)
        self.assertIn('content="noindex"', t)
        self.assertNotIn("/links/", self.ler("sitemap.xml"))
        self.assertIn('<a href="https://www.instagram.com/familiaemnumeros/" rel="noopener" target="_blank"><b>@familiaemnumeros</b></a>', t)

    def test_imagem_do_resumo(self):
        """Padrão da família: cada resumo com card.png (1200x630), prévia do link e botão "Baixar imagem"; sem imagem, sem o bloco."""
        paginas = sorted((self.saida / "resumo").glob("*/*/index.html"))
        self.assertTrue(paginas)
        com = 0
        for pg in paginas:
            h = pg.read_text(encoding="utf-8")
            png = pg.parent / "card.png"
            if png.exists():
                com += 1
                cam = "/" + str(pg.parent.relative_to(self.saida)).replace("\\", "/") + "/"
                self.assertIn(f'<meta property="og:image" content="https://economiaemnumeros.com.br{cam}card.png">', h)
                self.assertIn("Baixar imagem", h)
                try:
                    from PIL import Image
                    self.assertEqual(Image.open(png).size, (1200, 630))
                    self.assertEqual(Image.open(pg.parent / "card-instagram.png").size, (1080, 1080))   # Instagram
                except ImportError:
                    pass
                self.assertIn('id="post-ig"', h)
                self.assertIn('data-compartilhar-ig="card-instagram.png"', h)
                x = re.search(r'<textarea id="post-x"[^>]*>(.*?)</textarea>', h, re.S)
                if x:
                    self.assertNotIn("#", x.group(1))   # posts do X sem hashtags
            else:
                self.assertNotIn("fam-img", h)
        self.assertGreater(com, 0)

    def test_paginas_e_arquivos(self):
        for rel in ["index.html", "juros/index.html", "inflacao/index.html", "calculadora/index.html", "sobre/index.html",
                    "404.html", "sitemap.xml", "robots.txt", "CNAME", "favicon.svg", "assets/estilo.css", "assets/calc.js"]:
            self.assertTrue((self.saida / rel).exists(), rel)
        for slug in AREAS:
            self.assertTrue((self.saida / "inflacao" / slug / "index.html").exists(), slug)
        self.assertTrue((self.saida / "emprego" / "index.html").exists())
        self.assertTrue((self.saida / "atividade" / "index.html").exists())
        self.assertTrue((self.saida / "cambio" / "index.html").exists())
        for slug, _, _ in g.UFS.values():
            self.assertTrue((self.saida / "emprego" / slug / "index.html").exists(), slug)
        self.assertEqual(self.ler("CNAME").strip(), "economiaemnumeros.com.br")
        llms = self.ler("llms.txt")
        self.assertTrue(llms.startswith("# Economia em Números"))
        self.assertIn("https://economiaemnumeros.com.br/inflacao/", llms)
        self.assertIn("https://x.com/familianumeros", self.ler("index.html"))
        self.assertIn("https://www.instagram.com/familiaemnumeros/", self.ler("index.html"))
        js = self.ler("assets/familia.js")
        self.assertIn("https://x.com/intent/tweet?text=", js)       # botão "Publicar no X" ao lado do texto pronto
        self.assertIn('"#D9A514"', self.ler("assets/familia-compartilhar.js"))
        self.assertNotIn("__BASE__", llms)

    def test_sem_lixo_no_html(self):
        for p in self.saida.rglob("*.html"):
            t = p.read_text(encoding="utf-8")
            for ruim in ["{{", "}}", "Traceback", "inf%"]:
                self.assertNotIn(ruim, t, f"{ruim!r} em {p.name}")
            for ruim in [r"\bNone\b", r"\bnan\b", r"\bundefined\b"]:
                self.assertIsNone(re.search(ruim, t), f"{ruim} em {p.name}")
            self.assertEqual(t.count("<h1"), 1, p)

    def test_canonical_e_sitemap(self):
        s = self.ler("sitemap.xml")
        self.assertEqual(s.count("<url>"), 8 + 16 + 1 + 27 + 2 + 1 + 1 + 2 + 1 + 3 + 1 + 1)  # + sumário; + reajuste de aluguel; + resumos: lista, semana e mês
        self.assertNotIn("404", s)
        self.assertIn('<link rel="canonical" href="https://economiaemnumeros.com.br/inflacao/salvador/">', self.ler("inflacao/salvador/index.html"))
        self.assertIn('content="noindex"', self.ler("404.html"))
        self.assertNotIn("noindex", self.ler("index.html"))

    def test_ata_e_terca_e_decisoes(self):
        B = g.Base(json.loads(self.dados.read_text(encoding="utf-8")), json.loads((RAIZ / "data" / "copom_calendario.json").read_text(encoding="utf-8")), dt.date(2026, 11, 13))
        for r in B.reunioes:
            self.assertEqual(r["ata"].weekday(), 1)
            self.assertGreater(r["ata"], r["fim"])
        dec = B.decisoes()
        self.assertEqual(dec[0]["fim"], dt.date(2026, 11, 4))
        self.assertEqual(dec[0]["delta"], -1.0)  # 14,75 -> 13,75 no exemplo
        self.assertEqual(B.proxima()["fim"], dt.date(2026, 12, 9))
        self.assertEqual(g.periodo_reuniao(dt.date(2026, 12, 8), dt.date(2026, 12, 9)), "8 e 9 de dezembro")

    def test_calendario_consistente(self):
        cal = json.loads((RAIZ / "data" / "copom_calendario.json").read_text(encoding="utf-8"))["reunioes"]
        ant = None
        for ini, fim in cal:
            i, f = dt.date.fromisoformat(ini), dt.date.fromisoformat(fim)
            self.assertEqual((f - i).days, 1, ini)
            self.assertEqual(i.weekday(), 1, ini)  # terça
            if ant:
                self.assertGreater(i, ant)
            ant = f
        self.assertEqual(len(cal), 32)

    def test_formatacao(self):
        self.assertEqual(g.nf(1234.567, 2), "1.234,57")
        self.assertEqual(g.pct(4.376, 2), "4,38%")
        self.assertEqual(g.pct(-0.594, 2), "−0,59%")
        self.assertEqual(g.mes_nome("2026-09"), "setembro de 2026")
        self.assertEqual(g.sinal(-0.25), "−0,25")

    def test_calculadora_embute_indices(self):
        t = self.ler("calculadora/index.html")
        m = re.search(r'<script type="application/json" id="dados-calc">(.*?)</script>', t, re.S)
        dados = json.loads(m.group(1))
        self.assertEqual(set(dados), {"ipca", "igpm", "inpc", "igpdi", "cdi"})
        for chave in ("ipca", "igpm", "inpc", "cdi"):
            self.assertEqual(dados[chave][0][0], "2000-01", chave)
            self.assertEqual(dados[chave][-1][0], "2026-09", chave)
        # seletor de índice (correção) e aviso de imposto bem visível na ferramenta de rendimento
        self.assertIn('<select id="indice">', t)
        for rotulo in ("IPCA (IBGE)", "IGP-M (FGV)", "INPC (IBGE)"):
            self.assertIn(rotulo, t)
        self.assertIn('id="pct"', t)  # % do CDI
        self.assertIn("resultado é bruto, sem desconto de Imposto de Renda", t)
        self.assertIn("aviso destaque", t)
        self.assertIn("assets/calc.js", t)

    def test_emprego_por_cidade(self):
        E = {"meses": ["202601", "202602"], "secoes": {"G": "Comércio", "F": "Construção"},
             "mun": {"292740": {"m": [[30, 10], [5, 20]], "s": {"G": [30, 10], "F": [5, 20]}}}}
        self.assertEqual(g.emp_tot(E["mun"]["292740"]), (35, 30, 5))
        self.assertEqual(g.emp_periodo(E), "janeiro de 2026 a fevereiro de 2026")
        t = g.emp_setores(E, E["mun"]["292740"])
        self.assertLess(t.index("Comércio"), t.index("Construção"))  # maior saldo primeiro
        self.assertIn("+20", t)
        self.assertIn("−15", t)

    def test_reajuste_de_aluguel(self):
        self.assertAlmostEqual(g.acum12({f"2025-{m:02d}": 1.0 for m in range(1, 13)}, "2025-12"), (1.01 ** 12 - 1) * 100)
        self.assertIsNone(g.acum12({"2025-12": 1.0}, "2025-12"))
        self.assertEqual(g.mes_mais("2026-12", 1), "2027-01")
        self.assertEqual(g.mes_mais("2026-01", -1), "2025-12")
        t = self.ler("calculadora/reajuste-de-aluguel/index.html")
        dados = json.loads(re.search(r'<script type="application/json" id="dados-aluguel">(.*?)</script>', t, re.S).group(1))
        self.assertEqual(dados["aniv"], "2026-10")  # último IGP-M do exemplo: set/2026
        self.assertIn("igpm", dados["series"])
        self.assertIn("Índice de reajuste por mês de aniversário", t)
        self.assertIn("assets/aluguel.js", t)
        self.assertIn("imoveisemnumeros.com.br/financiamento/", t)
        self.assertIn("/calculadora/reajuste-de-aluguel/", self.ler("calculadora/index.html"))

    def test_calculadora_some_indices_sem_dado(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            dados = dados_exemplo()
            del dados["igpm"], dados["cdi"]
            dados_path = tmp / "dados.json"
            dados_path.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
            saida = tmp / "docs"
            g.gerar(dados_path, saida)
            html = (saida / "calculadora" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("IGP-M", html)
        self.assertIn("INPC (IBGE)", html)  # inpc continua disponível
        self.assertNotIn('id="pct"', html)  # sem CDI, a ferramenta de rendimento não aparece
        self.assertIn("IPCA (IBGE)", html)

    def test_privacidade_e_contato(self):
        priv = self.ler("privacidade/index.html")
        for trecho in ("Política de privacidade", "GoatCounter", "Google AdSense", "adssettings.google.com", "Lei nº 13.709/2018",
                       'mailto:oleoemnumeros@gmail.com', "Última atualização"):
            self.assertIn(trecho, priv)
        self.assertEqual(priv.count("<h1"), 1)
        self.assertNotIn("__", priv.split("</main>")[0])                              # nenhum marcador sem trocar
        cont = self.ler("contato/index.html")
        self.assertIn('mailto:oleoemnumeros@gmail.com', cont)
        self.assertIn('href="/sugestoes/"', cont)
        self.assertEqual(cont.count("<h1"), 1)
        self.assertNotIn("__", cont.split("</main>")[0])
        for rel in ("index.html", "sobre/index.html"):                                 # links no rodapé de todas as páginas
            t = self.ler(rel)
            self.assertIn('href="/privacidade/"', t)
            self.assertIn('href="/contato/"', t)
        s = self.ler("sitemap.xml")
        self.assertIn("/privacidade/", s)
        self.assertIn("/contato/", s)

    def test_familia_no_rodape(self):
        t = self.ler("index.html")
        for nome in ["Óleo em Números", "Comex em Números", "Voo em Números", "Economia em Números", "você está aqui"]:
            self.assertIn(nome, t)

    def test_formulario_de_sugestoes(self):
        t = self.ler("sugestoes/index.html")
        self.assertIn('action="https://formsubmit.co/oleoemnumeros@gmail.com"', t)
        self.assertIn('https://formsubmit.co/ajax/oleoemnumeros@gmail.com', t)
        for campo in ('name="mensagem"', 'name="_honey"', 'name="_subject" value="[Economia em Números] Sugestão ou crítica"',
                      'name="_next" value="https://economiaemnumeros.com.br/sugestoes/#enviado"', 'id="enviado"', 'name="pagina"'):
            self.assertIn(campo, t)
        self.assertIn("required", t)
        self.assertEqual(t.count("<h1"), 1)
        self.assertIn('href="/sugestoes/"', self.ler("index.html"))                 # link no rodapé de todas as páginas
        self.assertIn('href="/sugestoes/"', self.ler("sobre/index.html"))
        self.assertIn("/sugestoes/", self.ler("sitemap.xml"))

    def test_numeracao_das_reunioes_e_ata_281(self):
        B = g.Base(json.loads(self.dados.read_text(encoding="utf-8")), json.loads((RAIZ / "data" / "copom_calendario.json").read_text(encoding="utf-8")), dt.date(2026, 11, 13))
        por_fim = {r["fim"]: r["num"] for r in B.reunioes}
        self.assertEqual(por_fim[dt.date(2024, 1, 31)], 260)
        self.assertEqual(por_fim[dt.date(2026, 9, 16)], 281)
        self.assertEqual(por_fim[dt.date(2026, 11, 4)], 282)
        self.assertEqual([r["num"] for r in B.reunioes], list(range(260, 260 + len(B.reunioes))))

    def test_juros_mostra_atas_e_links(self):
        t = self.ler("juros/index.html")
        self.assertIn("Atas do Copom, resumidas", t)
        self.assertIn('id="ata-281"', t)
        self.assertIn("Copom282-not20261104282.pdf", t)   # ata ainda sem resumo: só o link
        self.assertIn("ainda está em preparação", t)
        self.assertIn("Copom281-not20260916281.pdf", t)  # PDF oficial que vem do arquivo de resumos
        self.assertIn("não a substitui", t)
        self.assertIn("282ª", t)

    def test_emprego_pagina_brasil_e_uf(self):
        t = self.ler("emprego/index.html")
        self.assertGreaterEqual(t.count("<svg"), 3)  # logo + gráfico da taxa + gráfico de vagas
        self.assertIn("Desemprego e vagas formais no Brasil", t)
        self.assertIn("abr-mai-jun de 2026", t)
        self.assertIn("Novo Caged", t)
        for slug, _, _ in g.UFS.values():
            self.assertIn(f'href="/emprego/{slug}/"', t)
        u = self.ler("emprego/bahia/index.html")
        self.assertIn("Desemprego na Bahia", u)
        self.assertIn("Desemprego no Rio de Janeiro", self.ler("emprego/rio-de-janeiro/index.html"))
        self.assertEqual(set(g.EM), {sigla for _, _, sigla in g.UFS.values()})
        for _, nome, sigla in g.UFS.values():
            self.assertTrue(g.EM[sigla].endswith(nome), sigla)
        self.assertIn("2º trimestre de 2026", u)
        self.assertIn('href="/emprego/"', u)

    def test_nav_inclui_emprego(self):
        self.assertIn('<a href="/emprego/">Emprego</a>', self.ler("index.html"))
        self.assertIn("Desemprego e vagas formais", self.ler("index.html"))

    def test_cambio_pagina(self):
        t = self.ler("cambio/index.html")
        self.assertIn("Dólar hoje e histórico", t)
        self.assertIn("12/11/2026", t)
        self.assertIn("R$ 5,60", t)                            # projeção do Focus para 2026
        self.assertIn("Vs. atual", t)
        self.assertIn("Sistema PTAX", t)
        self.assertGreaterEqual(t.count("<svg"), 3)           # logo + 2 gráficos
        self.assertEqual(sem_dados(t).count("<tr><td"), 10 + 2)   # 10 últimas cotações + 2 projeções (fora das tabelas "ver os dados")

    def test_cambio_variacoes(self):
        B = g.Base(json.loads(self.dados.read_text(encoding="utf-8")), json.loads((RAIZ / "data" / "copom_calendario.json").read_text(encoding="utf-8")), dt.date(2026, 11, 13))
        c = B.cambio_stats()
        self.assertEqual(c["data"], dt.date(2026, 11, 12))
        self.assertAlmostEqual(c["dia"], (c["ult"] / c["linhas"][1][1] - 1) * 100, places=9)
        self.assertAlmostEqual(c["ano"], (c["ult"] / 5.31 - 1) * 100, places=9)   # fim de dez/2025 no exemplo
        self.assertLessEqual(c["min12"], c["ult"])
        self.assertGreaterEqual(c["max12"], c["ult"])
        self.assertEqual(len(c["linhas"]), 10)

    def test_atividade_pagina(self):
        t = self.ler("atividade/index.html")
        self.assertIn("PIB e IBC-Br", t)
        self.assertIn("2º trimestre de 2026", t)
        self.assertIn("agosto de 2026", t)
        self.assertIn("Boletim Focus", t)
        self.assertGreaterEqual(t.count("<svg"), 3)

    def test_ibc_contas(self):
        B = g.Base(json.loads(self.dados.read_text(encoding="utf-8")), json.loads((RAIZ / "data" / "copom_calendario.json").read_text(encoding="utf-8")), dt.date(2026, 11, 13))
        i = B.ibc_stats()
        sa, nsa = dict(B.ibc["sa"]), dict(B.ibc["nsa"])
        self.assertEqual(i["mes"], "2026-08")
        self.assertAlmostEqual(i["mm"], (sa["2026-08"] / sa["2026-07"] - 1) * 100, places=9)
        self.assertAlmostEqual(i["yoy"], (nsa["2026-08"] / nsa["2025-08"] - 1) * 100, places=9)
        meses = sorted(nsa)
        self.assertAlmostEqual(i["a12"], (sum(nsa[m] for m in meses[-12:]) / sum(nsa[m] for m in meses[-24:-12]) - 1) * 100, places=9)
        self.assertEqual(len(i["linhas"]), 12)

    def test_nav_e_home_com_cartoes(self):
        h = self.ler("index.html")
        for rotulo in ("PIB", "Dólar", "Sumário"):
            self.assertIn(f'">{rotulo}</a>', h)
        self.assertIn('href="/cambio/"', h)
        self.assertIn('href="/atividade/"', h)

    def test_textos_de_variacao(self):
        self.assertEqual(g.verbo_var(0.44, 1), "cresceu 0,4%")
        self.assertEqual(g.verbo_var(-0.3, 1), "recuou 0,3%")
        self.assertEqual(g.verbo_var(0.02, 1), "ficou estável")
        self.assertEqual(g.verbo_var(1.234, 2, "subiu", "caiu"), "subiu 1,23%")
        self.assertEqual(g.pct_sinal(None), "–")
        self.assertEqual(g.pct_sinal(-0.25, 2), "−0,25%")

    def test_rotulos(self):
        self.assertEqual(g.rot_tri("202602"), "2º tri/26")
        self.assertEqual(g.rot_tri("202602", True), "2º trimestre de 2026")
        self.assertEqual(g.rot_movel("202606"), "abr-mai-jun de 2026")
        self.assertEqual(g.rot_movel("202602"), "dez-jan-fev de 2026")
        self.assertEqual(g.saldo_txt(121305), "+121.305")
        self.assertEqual(g.saldo_txt(-4200), "−4.200")


class TestSemDadosNovos(unittest.TestCase):
    """O site continua válido se o robô ainda não trouxe emprego/atas (ou se falhou)."""

    def test_sem_emprego_nem_atas(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            dados = json.loads(gravar(d / "x.json").read_text(encoding="utf-8"))
            for k in ("desocupacao", "caged", "atas", "cambio", "ibc", "pib", "fiscal", "credito", "industria", "varejo", "externo", "balanca"):
                dados.pop(k)
            (d / "dados.json").write_text(json.dumps(dados), encoding="utf-8")
            cam = g.gerar(d / "dados.json", d / "docs", resumos_path=d / "nao_existe.json")
            self.assertEqual(len(cam), 30)  # + sumário; + reajuste de aluguel; sem Emprego/Atividade/Indústria/Crédito/Câmbio/Contas públicas: 8 básicas (com /sugestoes/, /contato/ e /privacidade/) + 16 áreas + /dados/ + 3 de resumos (lista, semana, mês)
            self.assertFalse((d / "docs" / "emprego").exists())
            for rel in ("index.html", "juros/index.html"):
                t = (d / "docs" / rel).read_text(encoding="utf-8")
                for rota in ("/emprego/", "/cambio/", "/atividade/"):
                    self.assertNotIn(rota, t)
            j = (d / "docs" / "juros" / "index.html").read_text(encoding="utf-8")
            self.assertIn("ainda está em preparação", j)          # a ata mais recente aparece mesmo sem PDF conhecido
            self.assertIn("bcb.gov.br/publicacoes/atascopom", j)   # e aponta para a lista oficial

    def test_emprego_sem_caged(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            dados = json.loads(gravar(d / "x.json").read_text(encoding="utf-8"))
            dados.pop("caged")
            (d / "dados.json").write_text(json.dumps(dados), encoding="utf-8")
            g.gerar(d / "dados.json", d / "docs")
            t = (d / "docs" / "emprego" / "index.html").read_text(encoding="utf-8")
            self.assertNotIn("Novo Caged registrou", t)
            self.assertIn("Menor taxa", t)


class TestSoUmaFonteNova(unittest.TestCase):
    def gerar_sem(self, *chaves):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        d = Path(d.name)
        dados = json.loads(gravar(d / "x.json").read_text(encoding="utf-8"))
        for k in chaves:
            dados.pop(k, None)
        (d / "dados.json").write_text(json.dumps(dados), encoding="utf-8")
        g.gerar(d / "dados.json", d / "docs")
        return d / "docs"

    def test_atividade_so_com_ibc(self):
        docs = self.gerar_sem("pib")
        t = (docs / "atividade" / "index.html").read_text(encoding="utf-8")
        self.assertIn("IBC-Br", t)
        self.assertNotIn("PIB por trimestre", t)
        self.assertGreater((docs / "cambio" / "index.html").stat().st_size, 1000)

    def test_atividade_so_com_pib(self):
        docs = self.gerar_sem("ibc")
        t = (docs / "atividade" / "index.html").read_text(encoding="utf-8")
        self.assertIn("PIB por trimestre", t)
        self.assertNotIn("IBC-Br mês a mês", t)

    def test_sem_pib_nem_ibc_nao_ha_pagina(self):
        docs = self.gerar_sem("pib", "ibc")
        self.assertFalse((docs / "atividade").exists())
        self.assertNotIn("/atividade/", (docs / "index.html").read_text(encoding="utf-8"))

    def test_sem_cambio_nao_ha_pagina(self):
        docs = self.gerar_sem("cambio")
        self.assertFalse((docs / "cambio").exists())
        self.assertNotIn("/cambio/", (docs / "index.html").read_text(encoding="utf-8"))


class TestCreditoEIndustriaVarejo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls.tmp.name)
        cls.saida = tmp / "docs"
        cls.caminhos = g.gerar(gravar(tmp / "dados.json"), cls.saida)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ler(self, rel):
        return (self.saida / rel).read_text(encoding="utf-8")

    def csv(self, slug):
        return (self.saida / "dados" / f"{slug}.csv").read_bytes().decode("utf-8-sig")

    def test_paginas_menu_e_sitemap(self):
        self.assertIn("/credito/", self.caminhos)
        self.assertIn("/industria-e-varejo/", self.caminhos)
        for rel in ("index.html", "credito/index.html", "juros/index.html"):
            t = self.ler(rel)
            self.assertIn('<a href="/credito/"', t, rel)
            self.assertIn('<a href="/industria-e-varejo/"', t, rel)
        s = self.ler("sitemap.xml")
        self.assertIn("https://economiaemnumeros.com.br/credito/", s)
        self.assertIn("https://economiaemnumeros.com.br/industria-e-varejo/", s)
        self.assertIn('<link rel="canonical" href="https://economiaemnumeros.com.br/credito/">', self.ler("credito/index.html"))

    def test_credito_numeros_na_pagina(self):
        t = sem_dados(self.ler("credito/index.html"))
        self.assertEqual(t.count("<h1"), 1)
        self.assertIn("<strong>62,4% ao ano</strong> em setembro de 2026", t)      # juros do crédito livre PF
        self.assertIn("<strong>6,0%</strong>", t)                                   # inadimplência PF
        self.assertIn("<strong>50,1% da renda de 12 meses</strong>", t)              # endividamento (agosto)
        self.assertIn("(dados de agosto de 2026)", t)                                # defasagem avisada
        self.assertIn("▲ 7,4 p.p. em 12 meses", t)
        self.assertIn("+7,4 p.p.", t)                                                # tabela de últimas leituras
        for rot in ("Crédito livre (PF)", "Meta da Selic", "% da carteira", "% da renda mensal"):
            self.assertIn(rot, t)
        self.assertIn("Boletim Focus", t)                                            # expectativas de Selic e IPCA

    def test_credito_csv(self):
        c = self.csv("juros-credito-familias").split("\r\n")
        self.assertEqual(c[0], "Mês;Juros do crédito livre às pessoas físicas (% ao ano);Juros do crédito às pessoas físicas, total (% ao ano);Meta da Selic no fim do mês (% ao ano)")
        self.assertEqual(c[1].split(";")[0], "2016-01")                              # histórico inteiro, não só os 60 meses do gráfico
        self.assertEqual(c[1].split(";")[3], "14,25")                                # Selic de jan/2016 (meta 14,25)
        self.assertTrue(c[-2].startswith("2026-09;62,4;48;"), c[-2])
        e = self.csv("endividamento-familias").split("\r\n")
        self.assertTrue(e[-2].startswith("2026-08;50,1"), e[-2])                      # sem set/2026: sai com mais defasagem

    def test_industria_varejo_numeros_na_pagina(self):
        t = sem_dados(self.ler("industria-e-varejo/index.html"))
        self.assertEqual(t.count("<h1"), 1)
        self.assertIn("A produção industrial <strong>recuou 0,8%</strong> em setembro de 2026", t)
        self.assertIn("ficou 1,2% abaixo do nível de setembro de 2025", t)
        self.assertIn("O volume de vendas do varejo <strong>cresceu 0,4%</strong> em agosto de 2026", t)  # varejo sai um mês depois
        self.assertIn("ficou 1,9% acima do nível de agosto de 2025", t)
        self.assertIn("<title>Produção industrial −0,8% em setembro e vendas no varejo +0,4% em agosto</title>", t)
        self.assertIn("−0,8%", t)
        self.assertIn("+1,9%", t)
        self.assertIn("Varejo ampliado", t)
        self.assertEqual(t.count("<tr><td"), 3)                                      # tabela de últimas leituras: indústria, varejo e ampliado
        self.assertIn("Último dado: indústria −1,2% (set/2026); varejo 1,9% (ago/2026)", t)

    def test_industria_varejo_csv_e_fontes(self):
        c = self.csv("industria-varejo-indice").split("\r\n")
        self.assertEqual(c[0].split(";")[0], "Mês")
        self.assertEqual(len(c[0].split(";")), 4)
        self.assertEqual(c[1].split(";")[0], "2021-08")                              # 62 meses
        self.assertEqual(len(c) - 2, 62)
        ultimo = c[-2].split(";")
        self.assertEqual(ultimo[0], "2026-09")
        self.assertEqual(ultimo[2], "")                                              # varejo ainda não saiu em set/2026: célula vazia, não zero
        self.assertIn("tabela 8888", self.ler("industria-e-varejo/index.html"))
        self.assertIn("tabela 8880", self.ler("industria-e-varejo/index.html"))

    def test_dados_lista_novos_grupos_em_ordem(self):
        t = self.ler("dados/index.html")
        for slug in ("juros-credito-familias", "inadimplencia-familias", "endividamento-familias", "comprometimento-renda",
                     "industria-varejo-indice", "industria-varejo-12m", "industria-varejo-acumulado", "producao-industrial-mensal", "varejo-mensal"):
            self.assertIn(f'/dados/{slug}.csv', t)
        self.assertLess(t.index("<h2>Atividade</h2>"), t.index("<h2>Indústria e varejo</h2>"))
        self.assertLess(t.index("<h2>Indústria e varejo</h2>"), t.index("<h2>Crédito</h2>"))
        self.assertLess(t.index("<h2>Crédito</h2>"), t.index("<h2>Câmbio</h2>"))

    def test_menu_e_dados_seguem_a_ordem_de_leitura_do_analista(self):
        # menu pela procura do público (no celular só os primeiros itens aparecem); temas de analista no fim
        ordem = ["/sumario/", "/inflacao/", "/juros/", "/cambio/", "/emprego/", "/calculadora/", "/atividade/", "/industria-e-varejo/", "/credito/",
                 "/setor-externo/", "/contas-publicas/", "/sobre/"]
        topo = self.ler("index.html")
        topo = topo[topo.index("<nav"):topo.index("</nav>")]
        hrefs = re.findall(r'<a href="([^"]+)"', topo)
        self.assertEqual([h for h in ordem if h in hrefs], [h for h in hrefs if h in ordem])
        self.assertEqual(hrefs[-1], "/sobre/")
        self.assertEqual(hrefs[:2], ["/", "/resumo/"])                 # padrão da família: Início e Resumos primeiro
        self.assertIn(">Como funciona</a></nav>", topo + "</nav>")
        d = self.ler("dados/index.html")
        titulos = [t for t in ("Atividade", "Indústria e varejo", "Emprego", "Inflação", "Juros e Copom", "Crédito", "Câmbio", "Setor externo", "Contas públicas")
                   if f"<h2>{t}</h2>" in d]
        pos = [d.index(f"<h2>{t}</h2>") for t in titulos]
        self.assertEqual(pos, sorted(pos))
        s = self.ler("sobre/index.html")
        self.assertLess(s.index("<strong>PIB:"), s.index("<strong>Taxa de desocupação:"))
        self.assertLess(s.index("<strong>Taxa de desocupação:"), s.index("<strong>IPCA do Brasil:"))
        self.assertLess(s.index("<strong>IPCA do Brasil:"), s.index("<strong>Meta da Selic"))
        self.assertLess(s.index("<strong>Meta da Selic"), s.index("<strong>Contas públicas:"))

    def test_home_e_atividade_levam_as_novas_paginas(self):
        h = self.ler("index.html")
        self.assertIn("Os dados mensais que saem antes do PIB", h)
        self.assertIn("Juros e inadimplência das famílias", h)
        self.assertIn('href="/industria-e-varejo/"', self.ler("atividade/index.html"))
        s = self.ler("sobre/index.html")
        self.assertIn("tabela 8888", s)
        self.assertIn("29034", s)


class TestSoUmaFonteIbgeCredito(unittest.TestCase):
    def gerar_com(self, mexe):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        d = Path(d.name)
        dados = json.loads(gravar(d / "x.json").read_text(encoding="utf-8"))
        mexe(dados)
        (d / "dados.json").write_text(json.dumps(dados), encoding="utf-8")
        g.gerar(d / "dados.json", d / "docs")
        return d / "docs"

    def test_so_industria(self):
        docs = self.gerar_com(lambda d: d.pop("varejo"))
        t = (docs / "industria-e-varejo" / "index.html").read_text(encoding="utf-8")
        self.assertIn("A produção industrial", t)
        self.assertNotIn("O volume de vendas do varejo", t)       # a frase de abertura só fala da indústria
        self.assertIn("<h1>Produção industrial do Brasil", t)
        self.assertNotIn("Varejo ampliado", t)
        self.assertIn("<title>Produção industrial −0,8% em setembro</title>", t)
        self.assertFalse((docs / "dados" / "varejo-mensal.csv").exists())
        self.assertTrue((docs / "dados" / "industria-varejo-indice.csv").exists())

    def test_so_varejo_sem_ampliado(self):
        def mexe(d):
            d.pop("industria")
            d["varejo"].pop("ampliado")
        docs = self.gerar_com(mexe)
        t = (docs / "industria-e-varejo" / "index.html").read_text(encoding="utf-8")
        self.assertIn("O volume de vendas do varejo", t)
        self.assertNotIn("A produção industrial <strong>", t)
        self.assertIn("<h1>Vendas no varejo do Brasil", t)
        self.assertNotIn("Varejo ampliado", t)
        self.assertFalse((docs / "dados" / "producao-industrial-mensal.csv").exists())

    def test_sem_a12_nao_quebra(self):
        def mexe(d):
            d["industria"].pop("a12")
            for v in d["varejo"].values():
                v.pop("a12")
        docs = self.gerar_com(mexe)
        t = (docs / "industria-e-varejo" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("Acumulado em 12 meses</h2>", t)
        self.assertIn("–", t)  # a célula de 12 meses da tabela fica com traço

    def test_sem_ibge_ou_sem_credito_nao_ha_pagina(self):
        docs = self.gerar_com(lambda d: (d.pop("industria"), d.pop("varejo")))
        self.assertFalse((docs / "industria-e-varejo").exists())
        for rel in ("index.html", "atividade/index.html", "credito/index.html"):
            self.assertNotIn("/industria-e-varejo/", (docs / rel).read_text(encoding="utf-8"), rel)
        docs = self.gerar_com(lambda d: d.pop("credito"))
        self.assertFalse((docs / "credito").exists())
        self.assertNotIn("/credito/", (docs / "index.html").read_text(encoding="utf-8"))
        self.assertTrue((docs / "industria-e-varejo" / "index.html").exists())

    def test_credito_incompleto_nao_gera_pagina(self):
        docs = self.gerar_com(lambda d: d["credito"].pop("endividamento"))
        self.assertFalse((docs / "credito").exists())


if __name__ == "__main__":
    unittest.main()


class TestGraficosECsv(unittest.TestCase):
    """Cada gráfico mostra fonte e data, abre a tabela com os números ao clicar e tem um CSV para baixar."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls.tmp.name)
        cls.dados = gravar(tmp / "dados.json")
        cls.saida = tmp / "docs"
        cls.caminhos = g.gerar(cls.dados, cls.saida)
        cls.htmls = {c: (cls.saida / c.lstrip("/") / "index.html").read_text(encoding="utf-8") for c in cls.caminhos}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def csv(self, slug):
        return (self.saida / "dados" / f"{slug}.csv").read_bytes()

    def test_todo_grafico_tem_fonte_dados_e_csv(self):
        total = 0
        for caminho, t in self.htmls.items():
            for m in re.finditer(r'<details class="dados" id="(d-[^"]+)"', t):
                total += 1
                ident = m.group(1)
                self.assertIn(f'<details class="dados" id="{ident}">', t, (caminho, ident))
                slug = ident[2:]
                self.assertIn(f'href="/dados/{slug}.csv" download', t, (caminho, slug))
                self.assertTrue((self.saida / "dados" / f"{slug}.csv").exists(), slug)
            n_graf = t.count('class="chart"')
            self.assertEqual(n_graf, t.count("data-abre=") + t.count("data-fam-gr="), caminho)        # nenhum gráfico sem interação
            self.assertEqual(t.count('class="gfoot"'), n_graf, caminho)       # nem sem rodapé com fonte e data
            self.assertEqual(t.count("Baixar CSV"), n_graf, caminho)
        self.assertEqual(total, 1 + 1 + 2 + 27 + 2 + 2 + 4 + 16 + 2 + 5 + 4 + 8)   # início, juros, emprego, 27 UFs, câmbio, atividade, inflação, 16 áreas, contas públicas, indústria e varejo, crédito, setor externo

    def test_rodape_com_fonte_e_data(self):
        t = self.htmls["/juros/"]
        self.assertIn("Fonte: Banco Central do Brasil (SGS 432).", t)
        self.assertIn("Último dado:", t)
        self.assertRegex(t, r"Atualizado em \d{2}/\d{2}/\d{4}\.")
        self.assertIn("Ver os dados do gráfico", t)
        self.assertIn('data-fam-gr="', t)          # gráfico interativo (linha ao tocar e filtro de período)

    def test_grafico_interativo_leva_os_dados(self):
        import html as _h
        import json as _j
        # Selic em degraus: períodos em data, fim do degrau e a série dentro do JSON
        m = re.search(r'data-fam-gr="([^"]+)"', self.htmls["/juros/"])
        cfg = _j.loads(_h.unescape(m.group(1)))
        self.assertEqual(cfg["t"], "d")
        self.assertEqual(len(cfg["p"]), len(cfg["s"][0]["v"]))
        self.assertRegex(cfg["ate"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertTrue(all(re.match(r"^\d{4}-\d{2}-\d{2}$", x) for x in cfg["p"]))
        # toda página com gráfico carrega o desenhista e o SVG de reserva continua dentro da div
        self.assertIn("/assets/familia-graficos.js", self.htmls["/juros/"])
        self.assertRegex(self.htmls["/juros/"], r'data-fam-gr="[^"]+"><div class="chart"><svg')

    def test_csv_formato_excel_ptbr(self):
        b = self.csv("selic-meta")
        self.assertTrue(b.startswith(b"\xef\xbb\xbf"), "BOM UTF-8 para o Excel reconhecer os acentos")
        txt = b.decode("utf-8-sig")
        self.assertIn("\r\n", txt)
        linhas = txt.strip().split("\r\n")
        self.assertEqual(linhas[0], "Em vigor desde;Meta da Selic (% ao ano)")
        for l in linhas[1:]:
            data, v = l.split(";")
            self.assertRegex(data, r"^\d{4}-\d{2}-\d{2}$")
            self.assertRegex(v, r"^\d+(,\d+)?$")                           # vírgula decimal, sem ponto
        self.assertIn("Selic", self.htmls["/"])

    def test_csv_historico_completo_e_nao_so_o_recorte(self):
        # a página mostra 36 meses; o arquivo traz a série inteira
        t = self.htmls["/emprego/"]
        linhas = self.csv("desocupacao-brasil").decode("utf-8-sig").strip().split("\r\n")
        self.assertEqual(linhas[0], "Mês final do trimestre (AAAA-MM);Trimestre móvel;Taxa de desocupação (%)")
        tabela_pagina = re.search(r'id="d-desocupacao-brasil">.*?</details>', t, flags=re.S).group(0)
        self.assertLessEqual(tabela_pagina.count("<tr><td"), 36)
        self.assertGreaterEqual(len(linhas) - 1, tabela_pagina.count("<tr><td"))

    def test_csv_numero_negativo_com_hifen_e_sem_none(self):
        txt = self.csv("caged-saldo").decode("utf-8-sig")
        self.assertRegex(txt, r"\d{4}-\d{2};-?\d+\r\n")
        for slug in [p.stem for p in (self.saida / "dados").glob("*.csv")]:
            t = self.csv(slug).decode("utf-8-sig")
            self.assertNotIn("None", t, slug)
            self.assertNotIn("nan", t.lower().replace("financ", ""), slug)
            self.assertNotIn("−", t, slug)                                    # minus tipográfico só na tela
            cab = t.split("\r\n")[0].split(";")
            for l in t.strip().split("\r\n")[1:]:
                self.assertEqual(len(l.split(";")), len(cab), (slug, l))

    def test_pib_csv_tem_as_tres_variacoes(self):
        linhas = self.csv("pib-trimestral").decode("utf-8-sig").strip().split("\r\n")
        self.assertEqual(len(linhas[0].split(";")), 4)
        self.assertRegex(linhas[1], r"^\d{4}-T[1-4];")

    def test_pagina_de_dados_lista_todos_os_csv(self):
        t = self.htmls["/dados/"]
        arquivos = {p.name for p in (self.saida / "dados").glob("*.csv")}
        for nome in arquivos:
            self.assertIn(f'href="/dados/{nome}"', t, nome)
        self.assertIn("Como citar", t)
        self.assertIn("Emprego por estado", t)
        self.assertIn("/dados/", self.htmls["/"])                              # link no rodapé de todas as páginas

    def test_sem_none_nem_nan_nas_paginas(self):
        for caminho, t in self.htmls.items():
            corpo = re.sub(r"<script.*?</script>", "", t, flags=re.S)
            self.assertNotRegex(corpo, r">\s*None\s*<", caminho)
            self.assertNotIn("nan%", corpo, caminho)

    def test_script_incluido(self):
        self.assertIn("/assets/graficos.js", self.htmls["/"])
        self.assertTrue((self.saida / "assets" / "graficos.js").exists())


class TestContasPublicas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls.tmp.name)
        cls.dados = gravar(tmp / "dados.json")
        cls.saida = tmp / "docs"
        cls.caminhos = g.gerar(cls.dados, cls.saida)
        cls.t = (cls.saida / "contas-publicas" / "index.html").read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_pagina_existe_e_esta_no_menu_e_na_home(self):
        self.assertIn("/contas-publicas/", self.caminhos)
        home = (self.saida / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="/contas-publicas/"', home)
        self.assertIn("Dívida e resultado fiscal", home)
        self.assertIn("<loc>https://economiaemnumeros.com.br/contas-publicas/</loc>", (self.saida / "sitemap.xml").read_text(encoding="utf-8"))

    def test_divida_bruta_e_cada_serie_no_seu_ultimo_mes(self):
        self.assertIn("setembro de 2026", self.t)       # dívida bruta vai até set/2026
        self.assertIn("agosto de 2026", self.t)         # as demais vão até ago/2026
        B = g.Base(json.loads(self.dados.read_text(encoding="utf-8")), json.loads((RAIZ / "data" / "copom_calendario.json").read_text(encoding="utf-8")), dt.date(2026, 11, 13))
        f = B.fis_stats()
        self.assertEqual(f["dbgg"]["mes"], "2026-09")
        self.assertEqual(f["dlsp"]["mes"], "2026-08")
        self.assertIsNotNone(f["dbgg"]["dif12"])

    def test_lede_nao_repete_o_mes_quando_as_series_coincidem(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            dados = json.loads(self.dados.read_text(encoding="utf-8"))
            dados["fiscal"]["dlsp"].append(["2026-09", 70.0])
            (d / "dados.json").write_text(json.dumps(dados), encoding="utf-8")
            g.gerar(d / "dados.json", d / "docs")
            t = (d / "docs" / "contas-publicas" / "index.html").read_text(encoding="utf-8")
            lede = re.search(r'<p class="lede">(.*?)</p>', t, re.S).group(1)
            self.assertNotIn("em setembro de 2026. No resultado", lede)
            self.assertIn("setor público, em <strong>", lede)

    def test_divida_em_reais(self):
        self.assertNotIn("A dívida em reais", self.t)          # sem os saldos em reais, a página fica só com % do PIB
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            dados = json.loads(self.dados.read_text(encoding="utf-8"))
            f = dados["fiscal"]
            pib = [[m, 13_000_000.0] for m, _ in f["dbgg"]]
            f["reais"] = {"pib12": pib, "dbgg": [[m, v / 100 * 13_000_000.0] for m, v in f["dbgg"]],
                          "dlsp": [[m, v / 100 * 13_000_000.0] for m, v in f["dlsp"]]}
            (d / "dados.json").write_text(json.dumps(dados), encoding="utf-8")
            g.gerar(d / "dados.json", d / "docs")
            t = (d / "docs" / "contas-publicas" / "index.html").read_text(encoding="utf-8")
            pct_bruta = f["dbgg"][-1][1]
            self.assertIn("A dívida em reais", t)
            self.assertIn("PIB de R$ 13,00 trilhões", t)
            self.assertIn(f"R$ {g.nf(pct_bruta * 0.13, 2)} trilhões de dívida bruta", t)
            self.assertIn(f"dão {g.pct(pct_bruta, 1)}", t)
            self.assertNotIn("dívida líquida, que desconta", t)   # dívida líquida ainda sem o mês da bruta: não mistura meses
            self.assertIn("Dívida bruta do governo geral (R$ trilhões)", t)
            self.assertIn("PIB em 12 meses (R$ trilhões)", t)
            self.assertIn("Como a dívida cresceu mais rápido que o PIB, a relação subiu.", t)   # no exemplo o PIB fica parado e a dívida sobe

    def test_sinal_do_resultado_fiscal(self):
        # no exemplo, a NFSP do Banco Central vem positiva (0,75) e significa déficit
        self.assertTrue(g.NFSP_POSITIVO_E_DEFICIT)
        self.assertIn("déficit de 0,8% do PIB", self.t)        # 0,75 arredonda para 0,8
        B = g.Base(json.loads(self.dados.read_text(encoding="utf-8")), json.loads((RAIZ / "data" / "copom_calendario.json").read_text(encoding="utf-8")), dt.date(2026, 11, 13))
        self.assertEqual(B.fis_stats()["primario"]["v"], -0.75)
        self.assertAlmostEqual(B.fis_stats()["primario"]["dif12"], -0.75 - (-0.40), places=9)
        self.assertEqual(g.resultado_txt(0.04), "resultado próximo de zero")
        self.assertEqual(g.resultado_txt(1.26), "superávit de 1,3% do PIB")

    def test_csv_com_sinal_natural_e_meses_diferentes(self):
        txt = (self.saida / "dados" / "resultado-fiscal.csv").read_bytes().decode("utf-8-sig").strip().split("\r\n")
        self.assertIn("negativo = déficit", txt[0])
        self.assertEqual(txt[-1].split(";")[0], "2026-08")
        self.assertEqual(txt[-1].split(";")[1], "-0,75")
        div = (self.saida / "dados" / "divida-publica.csv").read_bytes().decode("utf-8-sig").strip().split("\r\n")
        self.assertEqual(div[-1].split(";")[0], "2026-09")
        self.assertEqual(div[-1].split(";")[2], "")             # dívida líquida ainda sem set/2026: célula vazia, não "None"

    def test_graficos_texto_e_focus_fiscal(self):
        self.assertEqual(self.t.count("data-abre=") + self.t.count("data-fam-gr="), 2)
        self.assertIn("Dívida bruta e dívida líquida (% do PIB)", self.t)
        self.assertIn("Resultado primário e nominal em 12 meses", self.t)
        self.assertIn("O que o mercado espera", self.t)
        self.assertIn("81,2%", self.t)                          # Focus: dívida bruta 2026
        self.assertIn("Fonte: Banco Central do Brasil (SGS 5793 e 5727).", self.t)
        self.assertIn("Como ler as contas públicas", self.t)
        self.assertNotIn("investir", self.t.lower())

    def test_focus_fiscal_nao_aparece_na_home_nem_em_juros(self):
        for rel in ("index.html", "juros/index.html"):
            t = (self.saida / rel).read_text(encoding="utf-8")
            self.assertNotIn("Resultado primário", t.split("Contas públicas")[0] if rel == "index.html" else t, rel)

    def test_sem_fiscal_ou_serie_curta_some_a_pagina(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            dados = json.loads(gravar(d / "x.json").read_text(encoding="utf-8"))
            dados["fiscal"]["nominal"] = dados["fiscal"]["nominal"][:5]
            (d / "dados.json").write_text(json.dumps(dados), encoding="utf-8")
            cam = g.gerar(d / "dados.json", d / "docs")
            self.assertNotIn("/contas-publicas/", cam)
            self.assertFalse((d / "docs" / "contas-publicas").exists())
            home = (d / "docs" / "index.html").read_text(encoding="utf-8")
            self.assertNotIn("contas-publicas", home)
            self.assertNotIn("Contas públicas", home)


class TestEixos(unittest.TestCase):
    def test_todo_grafico_tem_unidade_no_eixo_y(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            dados = gravar(d / "dados.json")
            cam = g.gerar(dados, d / "docs")
            total = 0
            for c in cam:
                t = (d / "docs" / c.lstrip("/") / "index.html").read_text(encoding="utf-8")
                for bloco in re.findall(r'<div class="chart".*?</svg></div>', t, flags=re.S):
                    total += 1
                    rot = re.search(r'<text class="yl"[^>]*>(.*?)</text>', bloco)
                    self.assertIsNotNone(rot, c)
                    self.assertGreater(len(rot.group(1)), 2, c)
            self.assertEqual(total, 72)
            t = (d / "docs" / "cambio" / "index.html").read_text(encoding="utf-8")
            self.assertIn(">R$ por US$<", t)
            t = (d / "docs" / "contas-publicas" / "index.html").read_text(encoding="utf-8")
            self.assertIn("abaixo de zero = déficit", t)


    def test_barras_horizontais_tem_unidade(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            g.gerar(gravar(d / "dados.json"), d / "docs")
            for rel, n in (("index.html", 2), ("inflacao/index.html", 3)):      # regiões + composição do IPCA (1 na home, 2 em /inflacao/)
                t = (d / "docs" / rel).read_text(encoding="utf-8")
                self.assertEqual(t.count('class="hbars"'), n, rel)
                self.assertEqual(t.count('<div class="ul">'), n, rel)               # toda barra horizontal diz a unidade
                self.assertIn('<div class="ul">IPCA acumulado em 12 meses (%)</div>', t, rel)


def pt(n: int) -> str:
    return f"{n:,}".replace(",", ".")


class TestSetorExterno(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = Path(cls.tmp.name)
        cls.dados = gravar(cls.d / "dados.json")
        cls.saida = cls.d / "docs"
        cls.caminhos = g.gerar(cls.dados, cls.saida)
        cls.B = g.Base(json.loads(cls.dados.read_text(encoding="utf-8")), json.loads((RAIZ / "data" / "copom_calendario.json").read_text(encoding="utf-8")), dt.date(2026, 11, 13))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ler(self, rel):
        return (self.saida / rel).read_text(encoding="utf-8")

    def test_numeros_conferem_com_os_dados(self):
        e = self.B.ext_stats()
        ex = externo_exemplo()
        self.assertAlmostEqual(e["ca12"]["v"], ex["ca_12m"][-1][1] / 1000, 6)
        self.assertEqual(e["ca12"]["mes"], "2026-09")
        self.assertAlmostEqual(e["pib"]["v"], ex["ca_pib"][-1][1], 6)
        self.assertAlmostEqual(e["idp12"]["v"], sum(v for _, v in ex["idp_mensal"][-12:]) / 1000, 6)
        self.assertAlmostEqual(e["idp12"]["dif12"], (sum(v for _, v in ex["idp_mensal"][-12:]) - sum(v for _, v in ex["idp_mensal"][-24:-12])) / 1000, 6)
        self.assertAlmostEqual(e["res"]["v"], 358.2, 6)
        self.assertEqual(e["res"]["data"], dt.date(2026, 11, 12))
        self.assertEqual(e["res"]["mes"], "2026-11")
        bal = balanca_exemplo()
        exp12 = sum(v for _, v in bal["export"][-12:]) / 1000
        imp12 = sum(v for _, v in bal["import"][-12:]) / 1000
        b = e["bal"]
        self.assertEqual(b["mes"], "2026-10")
        self.assertAlmostEqual(b["exp12"], exp12, 6)
        self.assertAlmostEqual(b["imp12"], imp12, 6)
        self.assertAlmostEqual(b["sal12"], exp12 - imp12, 6)
        self.assertAlmostEqual(b["saldo"], (bal["export"][-1][1] - bal["import"][-1][1]) / 1000, 6)
        self.assertEqual(len(b["mensal"]), len(bal["export"]))
        self.assertEqual(len(b["serie12"]), len(bal["export"]) - 11)
        self.assertEqual(len(e["ca_idp"]), 60)

    def test_pagina_e_textos(self):
        t = self.ler("setor-externo/index.html")
        e = self.B.ext_stats()
        self.assertIn("US$ 358 bilhões em reservas internacionais", t)
        self.assertIn("12/11/2026", t)
        self.assertIn(f"déficit de US$ {g.nf(abs(e['ca12']['v']), 1)} bilhões", t)
        self.assertIn(f"US$ {g.nf(e['bal']['sal12'], 1)} bilhões", t)
        for slug in ("reservas-internacionais", "conta-corrente-pib", "conta-corrente-e-investimento-direto", "conta-corrente-mensal", "balanca-comercial-12-meses", "balanca-comercial-mensal"):
            self.assertIn(f'href="/dados/{slug}.csv"', t)
            self.assertTrue((self.saida / "dados" / f"{slug}.csv").exists(), slug)
        self.assertIn("Comex em Números", t)
        self.assertIn("Boletim Focus", t)              # o que o mercado espera para o dólar
        self.assertIn("não é recomendação de investimento", t)   # o portal mostra números e avisa que não recomenda nada

    def test_nav_home_e_csv(self):
        for rel in ("index.html", "juros/index.html", "setor-externo/index.html"):
            self.assertIn('href="/setor-externo/"', self.ler(rel), rel)
        self.assertIn("Dólar que entra e sai do país", self.ler("index.html"))
        csv = (self.saida / "dados" / "conta-corrente-pib.csv").read_bytes()
        self.assertTrue(csv.startswith(b"\xef\xbb\xbf"))
        linha = csv.decode("utf-8-sig").splitlines()[-1]
        self.assertRegex(linha, r"^2026-09;-?\d+,\d+$")
        d = self.ler("dados/index.html")
        self.assertIn("Setor externo", d)
        self.assertIn("/dados/reservas-internacionais.csv", d)
        self.assertIn("setor-externo", self.ler("sitemap.xml"))

    def gerar_sem(self, *chaves):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        d = Path(d.name)
        dados = json.loads(gravar(d / "x.json").read_text(encoding="utf-8"))
        for k in chaves:
            dados.pop(k, None)
        (d / "dados.json").write_text(json.dumps(dados), encoding="utf-8")
        cam = g.gerar(d / "dados.json", d / "docs")
        return d / "docs", cam

    def test_sem_balanca_a_pagina_continua(self):
        docs, cam = self.gerar_sem("balanca")
        self.assertIn("/setor-externo/", cam)
        t = (docs / "setor-externo" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("balanca-comercial", t)
        self.assertNotIn("Na balança comercial", t)
        self.assertIn("conta-corrente-pib", t)
        self.assertEqual(t.count("<h1"), 1)
        self.assertIsNone(re.search(r"\bNone\b|\bnan\b", t))

    def test_estrangeiros_em_acoes_conferem_com_os_dados(self):
        e = self.B.ext_stats()
        ac = externo_exemplo()["acoes_mensal"]
        a = e["acoes"]
        self.assertEqual(a["mes"], "2026-09")
        self.assertAlmostEqual(a["v"], sum(v for _, v in ac[-12:]) / 1000, 6)
        self.assertAlmostEqual(a["dif12"], (sum(v for _, v in ac[-12:]) - sum(v for _, v in ac[-24:-12])) / 1000, 6)
        self.assertAlmostEqual(a["mes_v"], ac[-1][1] / 1000, 6)
        self.assertAlmostEqual(a["ano"], sum(v for m, v in ac if m.startswith("2026")) / 1000, 6)
        self.assertEqual(a["ano_n"], 9)
        self.assertEqual(len(a["mensal"]), len(ac))
        self.assertEqual(len(e["idp_acoes"]), 60)
        m, i, x = e["idp_acoes"][-1]
        self.assertAlmostEqual(x, a["v"], 6)

    def test_pagina_mostra_graficos_texto_e_tabela_das_acoes(self):
        t = self.ler("setor-externo/index.html")
        a = self.B.ext_stats()["acoes"]
        self.assertIn("Em ações brasileiras, os estrangeiros", t)
        self.assertIn("aplicaram" if a["v"] >= 0 else "retiraram", t)
        self.assertIn("Estrangeiros em ações brasileiras, no mês (US$ bilhões)", t)
        self.assertIn("Dinheiro estrangeiro que fica e que vai e vem, em 12 meses", t)
        self.assertIn("Ações compradas por estrangeiros, 12 meses (US$ bi)", t)
        self.assertIn("não é igual ao saldo diário que a B3 divulga", t)
        self.assertIn("SGS 22927", t)
        self.assertEqual(t.count("<h1"), 1)
        self.assertIsNone(re.search(r"\bNone\b|\bnan\b", t))
        csv = (self.saida / "dados" / "estrangeiros-em-acoes-mensal.csv")
        self.assertTrue(csv.exists())
        self.assertEqual(len(csv.read_text(encoding="utf-8-sig").splitlines()), len(externo_exemplo()["acoes_mensal"]) + 1)

    def test_sem_a_serie_de_acoes_a_pagina_continua_igual(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        d = Path(d.name)
        dados = json.loads(gravar(d / "x.json").read_text(encoding="utf-8"))
        dados["externo"].pop("acoes_mensal")
        (d / "dados.json").write_text(json.dumps(dados), encoding="utf-8")
        g.gerar(d / "dados.json", d / "docs")
        t = (d / "docs" / "setor-externo" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("Em ações brasileiras", t)
        self.assertNotIn("estrangeiros-em-acoes", t)
        self.assertNotIn("investimento em ações por estrangeiros", t)
        self.assertIn("conta-corrente-e-investimento-direto", t)
        self.assertEqual(t.count("<h1"), 1)
        self.assertIsNone(re.search(r"\bNone\b|\bnan\b", t))

    def test_sem_externo_a_secao_some(self):
        docs, cam = self.gerar_sem("externo")
        self.assertNotIn("/setor-externo/", cam)
        self.assertFalse((docs / "setor-externo").exists())
        for rel in ("index.html", "juros/index.html"):
            t = (docs / rel).read_text(encoding="utf-8")
            self.assertNotIn("setor-externo", t)
            self.assertNotIn("Setor externo", t)

    def test_externo_curto_demais_e_ignorado(self):
        docs, cam = self.gerar_sem()
        dados = json.loads((docs.parent / "x.json").read_text(encoding="utf-8"))
        dados["externo"]["ca_12m"] = dados["externo"]["ca_12m"][:5]
        B = g.Base(dados, json.loads((RAIZ / "data" / "copom_calendario.json").read_text(encoding="utf-8")), dt.date(2026, 11, 13))
        self.assertFalse(B.tem_externo)
        dados["externo"] = externo_exemplo()
        dados["externo"].pop("reservas_ultima")
        self.assertFalse(g.Base(dados, json.loads((RAIZ / "data" / "copom_calendario.json").read_text(encoding="utf-8")), dt.date(2026, 11, 13)).tem_externo)


class TestBolsaFamilia(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = Path(cls.tmp.name)
        cls.dados = gravar(cls.d / "dados.json")
        cls.bfp = gravar_bf(cls.d / "bf.json")
        cls.saida = cls.d / "docs"
        cls.caminhos = g.gerar(cls.dados, cls.saida, bf_path=cls.bfp)
        cls.bf = bf_exemplo()
        cls.ult = cls.bf["meses"]["2026-10"]
        cls.esperados = {c for c in cls.ult if c in cls.bf["nomes"]}   # nomes conhecidos e presentes no último mês

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ler(self, rel):
        return (self.saida / rel).read_text(encoding="utf-8")

    def test_bolsa_familia_fica_logo_depois_de_emprego(self):
        topo = self.ler("index.html")
        topo = topo[topo.index("<nav"):topo.index("</nav>")]
        hrefs = re.findall(r'<a href="([^"]+)"', topo)
        self.assertLess(hrefs.index("/bolsa-familia/"), hrefs.index("/emprego/"))   # menu pela procura do público
        d = self.ler("dados/index.html")
        self.assertLess(d.index("<strong>Emprego por estado</strong>"), d.index("<h2>Bolsa Família</h2>"))
        self.assertLess(d.index("<h2>Bolsa Família</h2>"), d.index("<h2>Inflação</h2>"))
        s = self.ler("sobre/index.html")
        self.assertLess(s.index("<strong>Vagas formais:"), s.index("<strong>Bolsa Família por município:"))
        self.assertLess(s.index("<strong>Bolsa Família por município:"), s.index("<strong>IPCA do Brasil:"))

    def test_paginas_geradas(self):
        mun = [c for c in self.caminhos if c.count("/") == 4 and c.startswith("/bolsa-familia/")]
        self.assertEqual(len(mun), len(self.esperados))
        self.assertEqual(len(mun), 122)
        for c in ("/bolsa-familia/", "/bolsa-familia/bahia/", "/bolsa-familia/sao-paulo/", "/bolsa-familia/acre/"):
            self.assertIn(c, self.caminhos)
        self.assertEqual(len(self.caminhos), len(set(self.caminhos)))
        for c in self.caminhos:
            self.assertTrue((self.saida / c.lstrip("/") / "index.html").exists(), c)
        self.assertEqual(self.ler("sitemap.xml").count("<url>"), len(self.caminhos))

    def test_nomes_repetidos_nao_se_sobrepoem(self):
        for uf in ("bahia", "sao-paulo", "acre"):
            t = self.ler(f"bolsa-familia/{uf}/bom-jesus/index.html")
            self.assertIn("Bom Jesus", t)
        sigla = {"bahia": "(BA)", "sao-paulo": "(SP)", "acre": "(AC)"}
        for uf, s in sigla.items():
            self.assertIn(s, self.ler(f"bolsa-familia/{uf}/bom-jesus/index.html"))
        # "Poá" e "Poa" viram o mesmo endereço sem acento: o segundo ganha o código do IBGE
        a = self.ler("bolsa-familia/sao-paulo/poa/index.html")
        b = self.ler("bolsa-familia/sao-paulo/poa-350004/index.html")
        self.assertIn("Poá (SP)", a)
        self.assertIn("Poa (SP)", b)
        self.assertNotEqual(a, b)

    def test_numeros_do_municipio_e_do_estado(self):
        cod = "290002"
        f, p, v = self.ult[cod]
        t = self.ler("bolsa-familia/bahia/salvador/index.html")
        self.assertIn(f"<strong>{pt(f)} famílias</strong> de Salvador (BA)", t)
        self.assertIn(f"{pt(p)} pessoas", t)
        pop = self.bf["pop"][cod]
        self.assertIn(f"{g.nf(p / pop * 100, 1)}% da população", t)
        self.assertIn(g.brl_abrev(v), t)
        self.assertIn(f"<strong>R$ {g.nf(v / f, 0)}</strong> por família", t)
        ant = self.bf["meses"]["2025-10"][cod][0]
        self.assertIn(f"Há 12 meses eram {pt(ant)} famílias ({g.sinal((f / ant - 1) * 100, 1)}%)", t)
        self.assertIn("municípios da Bahia", t)
        self.assertIn("Brasil", t)
        ba = [c for c in self.esperados if c.startswith("29")]
        f_ba = sum(self.ult[c][0] for c in ba)
        tb = self.ler("bolsa-familia/bahia/index.html")
        self.assertIn(f"<strong>{pt(f_ba)} famílias</strong> da Bahia", tb)
        self.assertIn(f"Os {len(ba)} municípios da Bahia", tb)
        tn = self.ler("bolsa-familia/index.html")
        f_br = sum(self.ult[c][0] for c in self.esperados)
        self.assertIn(g.nf(f_br / 1e6, 1) + " milhão", tn)
        for nome in ("Bahia", "São Paulo", "Acre"):
            self.assertIn(nome, tn)

    def test_municipio_sem_populacao_e_municipio_novo(self):
        t = self.ler("bolsa-familia/acre/cidade-12-7/index.html")       # 120007 não tem população
        self.assertNotIn("da população estimada pelo IBGE", t)
        self.assertNotIn("posição entre", t)
        self.assertIn("–", t)
        t = self.ler("bolsa-familia/bahia/cidade-29-6/index.html")      # 290006 só existe no último mês
        self.assertNotIn("Há 12 meses eram", t)
        self.assertNotIn("em 12 meses", sem_dados(t).split("Comparação")[0])
        self.assertEqual(t.count("<h1"), 1)
        self.assertFalse((self.saida / "bolsa-familia" / "bahia" / "cidade-29-5").exists())   # 290005 sumiu do último mês

    def test_busca_indice_e_interface(self):
        itens = json.loads(self.ler("bolsa-familia/busca.json"))
        self.assertEqual(len(itens), 122)
        fam = [x[3] for x in itens]
        self.assertEqual(fam, sorted(fam, reverse=True))
        for nome, uf, url, f, cob in itens:
            self.assertTrue((self.saida / url.lstrip("/") / "index.html").exists(), url)
            self.assertIn(uf, ("BA", "SP", "AC"))
        self.assertIn("Poá", [x[0] for x in itens])
        self.assertIn("Poa", [x[0] for x in itens])
        self.assertTrue((self.saida / "assets" / "busca.js").exists())
        for rel in ("bolsa-familia/index.html", "bolsa-familia/bahia/index.html", "bolsa-familia/bahia/salvador/index.html"):
            t = self.ler(rel)
            self.assertIn('data-indice="/bolsa-familia/busca.json"', t)
            self.assertIn("/assets/busca.js", t)
            self.assertIn('id="bf-res"', t)

    def test_painel_csv_e_graficos_sem_csv_proprio(self):
        bruto = (self.saida / "dados" / "bolsa-familia-municipios.csv").read_bytes()
        self.assertTrue(bruto.startswith(b"\xef\xbb\xbf"))
        linhas = bruto.decode("utf-8-sig").splitlines()
        self.assertEqual(linhas[0], "Código IBGE;Município;UF;Mês;Famílias beneficiárias;Pessoas beneficiárias;Valor repassado (R$)")
        esperado = sum(1 for m, mes in self.bf["meses"].items() for c in mes if c in self.bf["nomes"] and c in self.ult) 
        self.assertEqual(len(linhas) - 1, esperado)
        self.assertNotIn("999999", bruto.decode("utf-8-sig"))
        self.assertIn("290002;Salvador;BA;2026-10;", "\n".join(linhas))
        # gráficos de estado e município apontam para o painel e não criam arquivo próprio
        nomes = {x.name for x in (self.saida / "dados").iterdir()}
        self.assertFalse([n for n in nomes if n.startswith("bf-")])
        t = self.ler("bolsa-familia/bahia/salvador/index.html")
        self.assertIn('href="/dados/bolsa-familia-municipios.csv" download>Baixar CSV de todos os municípios', t)
        for slug in ("bolsa-familia-familias", "bolsa-familia-valor-repassado", "bolsa-familia-beneficio-medio"):
            self.assertIn(slug + ".csv", nomes)
        d = self.ler("dados/index.html")
        self.assertIn("Bolsa Família", d)
        self.assertIn("/dados/bolsa-familia-municipios.csv", d)

    def test_html_limpo(self):
        for c in self.caminhos:
            if not c.startswith("/bolsa-familia/"):
                continue
            t = self.ler(c.lstrip("/") + "index.html")
            self.assertEqual(t.count("<h1"), 1, c)
            self.assertIsNone(re.search(r"\bNone\b|\bnan\b|\binf\b|undefined|\{\{", re.sub(r"<script.*?</script>", "", t, flags=re.S)), c)
            self.assertIn(f'<link rel="canonical" href="https://economiaemnumeros.com.br{c}">', t)
            n = t.count('class="chart"')
            self.assertEqual(t.count("Baixar CSV"), n, c)

    def test_nav_home_e_rodape(self):
        for rel in ("index.html", "setor-externo/index.html", "bolsa-familia/index.html"):
            self.assertIn('href="/bolsa-familia/"', self.ler(rel), rel)
        self.assertIn("Quantas famílias recebem, em cada município", self.ler("index.html"))
        self.assertIn("MDS", self.ler("sobre/index.html"))

    def test_sem_arquivo_ou_arquivo_curto_a_secao_some(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            dados = gravar(d / "dados.json")
            cam = g.gerar(dados, d / "docs")                                  # sem bf_path
            self.assertFalse([c for c in cam if "bolsa" in c])
            self.assertNotIn("Bolsa Família", (d / "docs" / "index.html").read_text(encoding="utf-8").replace("Dados em CSV", ""))
            bf = bf_exemplo()
            bf["meses"] = {k: v for k, v in list(bf["meses"].items())[:2]}    # só 2 meses
            (d / "bf2.json").write_text(json.dumps(bf), encoding="utf-8")
            cam = g.gerar(dados, d / "docs2", bf_path=d / "bf2.json")
            self.assertFalse([c for c in cam if "bolsa" in c])
            bf = bf_exemplo()
            for mes in bf["meses"].values():                                   # poucos municípios
                for c in list(mes)[20:]:
                    del mes[c]
            (d / "bf3.json").write_text(json.dumps(bf), encoding="utf-8")
            cam = g.gerar(dados, d / "docs3", bf_path=d / "bf3.json")
            self.assertFalse([c for c in cam if "bolsa" in c])
            cam = g.gerar(dados, d / "docs4", bf_path=d / "nao_existe.json")
            self.assertFalse([c for c in cam if "bolsa" in c])


class TestBolsaFamiliaPortal(unittest.TestCase):
    """Bolsa Família vindo do Portal da Transparência: famílias e valor, sem pessoas (o arquivo traz None no lugar)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = Path(cls.tmp.name)
        cls.dados = gravar(cls.d / "dados.json")
        puro = bf_exemplo()
        puro["fonte"] = "Portal da Transparência (CGU)"
        for ym, mes in puro["meses"].items():
            for cod in mes:
                mes[cod][1] = None
        puro["origem"] = {ym: "portal" for ym in puro["meses"]}
        misto = json.loads(json.dumps(puro))
        for ym, mes in bf_exemplo()["meses"].items():
            if ym <= "2026-07":                                      # os meses antigos ainda vêm do MDS, com pessoas
                misto["meses"][ym] = mes
                del misto["origem"][ym]
        cls.puro, cls.misto = puro, misto
        for nome, d in (("puro", puro), ("misto", misto)):
            (cls.d / f"{nome}.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            setattr(cls, f"cam_{nome}", g.gerar(cls.dados, cls.d / nome, bf_path=cls.d / f"{nome}.json"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ler(self, pasta, rel):
        return (self.d / pasta / rel).read_text(encoding="utf-8")

    def paginas(self, pasta, cam):
        return [c for c in cam if c.startswith("/bolsa-familia/") and c.endswith("/")]

    def test_sem_pessoas_as_paginas_trocam_a_proporcao_por_familias_por_mil_habitantes(self):
        for c in self.paginas("puro", self.cam_puro):
            t = self.ler("puro", c.lstrip("/") + "index.html")
            self.assertNotIn("Pessoas no programa", t, c)
            self.assertNotIn("% da população", t, c)
            self.assertNotIn("Pessoas (milhões)", t, c)
            self.assertIsNone(re.search(r"\bNone\b|\bnan\b|\binf\b|undefined", re.sub(r"<script.*?</script>", "", t, flags=re.S)), c)
            self.assertEqual(t.count("<h1"), 1, c)
        br = self.ler("puro", "bolsa-familia/index.html")
        self.assertIn("Famílias por mil habitantes", br)
        self.assertIn("Famílias por mil hab.", br)
        self.assertIn("Portal da Transparência", br)
        self.assertNotIn("Matriz de Informação Social", br)               # a fonte do texto acompanha a origem dos dados
        self.assertIn("não informa o número de pessoas", br)

    def test_pagina_do_municipio_mostra_a_proporcao_em_mil_habitantes(self):
        x = g.bf_prepara(self.puro)
        self.assertFalse(x["tem_p"])
        self.assertEqual(x["tipo_fonte"], "portal")
        m = x["mun"]["290003"]
        t = self.ler("puro", f"bolsa-familia/{m['uf_slug']}/{m['slug']}/index.html")
        self.assertIn(f'{g.nf(m["u"]["fmil"], 1)} famílias para cada mil habitantes', t)
        self.assertIn("Famílias beneficiárias por mil habitantes", t)       # quadro de comparação
        self.assertNotIn("Pessoas", t.replace("Pessoas pelo", ""))          # tabela do gráfico sem a coluna de pessoas
        self.assertIn("com dados do Portal da Transparência", t)

    def test_ranking_do_estado_usa_famílias_por_mil_habitantes(self):
        x = g.bf_prepara(self.puro)
        ba = [m for m in x["mun"].values() if m["uf2"] == "29" and m["u"]["rel"] is not None]
        melhor = max(ba, key=lambda m: m["u"]["fmil"])
        self.assertEqual(melhor["pos_cob"], 1)
        self.assertEqual(melhor["n_cob"], len(ba))

    def test_indice_de_busca_avisa_que_a_proporcao_e_por_mil_habitantes(self):
        itens = json.loads(self.ler("puro", "bolsa-familia/busca.json"))
        self.assertTrue(all(len(i) == 6 and i[5] == "m" for i in itens))
        com = [i for i in itens if i[4] is not None]
        self.assertTrue(com)
        js = (RAIZ / "site" / "busca.js").read_text(encoding="utf-8")
        self.assertIn("por mil habitantes", js)

    def test_csv_deixa_as_pessoas_em_branco(self):
        linhas = (self.d / "puro" / "dados" / "bolsa-familia-municipios.csv").read_text(encoding="utf-8-sig").splitlines()
        self.assertIn("Pessoas beneficiárias", linhas[0])
        col = [l.split(";")[5] if ";" in l else l.split(",")[5] for l in linhas[1:50]]
        self.assertTrue(all(c == "" for c in col), col[:5])

    def test_rodape_cita_a_cgu_quando_so_o_portal_alimenta_o_bolsa_familia(self):
        home = self.ler("puro", "index.html")
        self.assertIn("MDIC e CGU", home)
        self.assertNotIn("MDIC e MDS", home)
        self.assertIn("MDS", self.ler("puro", "sobre/index.html"))          # a página Sobre descreve as duas fontes

    def test_fonte_mista_explica_ate_quando_veio_do_mds(self):
        x = g.bf_prepara(self.misto)
        self.assertEqual(x["tipo_fonte"], "misto")
        self.assertEqual(x["portal_desde"], "2026-08")
        self.assertFalse(x["tem_p"])                                       # o último mês é do Portal
        t = self.ler("misto", "bolsa-familia/index.html")
        self.assertIn("MI Social", t)
        self.assertIn("Portal da Transparência", t)
        self.assertIn("Até julho de 2026", t)
        self.assertIn("MDIC, MDS e CGU", self.ler("misto", "index.html"))
        linhas = (self.d / "misto" / "dados" / "bolsa-familia-municipios.csv").read_text(encoding="utf-8-sig").splitlines()
        meses = {l.split(";")[3] if ";" in l else l.split(",")[3]: l for l in linhas[1:]}
        self.assertTrue(meses["2026-07"].split(";" if ";" in meses["2026-07"] else ",")[5])   # mês do MDS mantém as pessoas

    def test_com_pessoas_nada_muda(self):
        x = g.bf_prepara(bf_exemplo())
        self.assertTrue(x["tem_p"])
        self.assertEqual(x["tipo_fonte"], "mds")
        self.assertEqual(x["rot_rel"], "% da população")
        m = next(iter(x["mun"].values()))
        self.assertEqual(m["u"]["rel"], m["u"]["cob"])


class TestBuscaDoCabecalho(unittest.TestCase):
    """Busca no cabeçalho (familia-busca.js): toda página carrega o script e o índice cobre as páginas publicadas."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls.tmp.name)
        cls.dados = gravar(tmp / "dados.json")
        cls.docs = tmp / "docs"
        g.gerar(cls.dados, cls.docs)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_script_em_toda_pagina(self):
        self.assertTrue((self.docs / "assets" / "familia-busca.js").exists())
        for rel in ("index.html", "juros/index.html", "404.html"):
            t = (self.docs / rel).read_text(encoding="utf-8")
            self.assertIn('/assets/familia-busca.js?v=', t, rel)
            self.assertIn('data-indice="/busca-geral.json?v=', t, rel)

    def test_indice_aponta_para_paginas_que_existem(self):
        indice = json.loads((self.docs / "busca-geral.json").read_text(encoding="utf-8"))
        enderecos = [i[1] for i in indice]
        self.assertIn("/juros/", enderecos)
        self.assertEqual(len(enderecos), len(set(enderecos)))
        for titulo, endereco, tipo, *_ in indice:
            self.assertTrue(titulo and tipo)
            self.assertNotIn("| Economia em Números", titulo)
            self.assertTrue((self.docs / endereco.lstrip("/") / "index.html").exists(), endereco)


class TestCompartilhar(unittest.TestCase):
    """Botão Compartilhar (WhatsApp): o arquivo vai para os assets e toda página o carrega, depois do familia.js."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls.tmp.name)
        cls.dados = gravar(tmp / "dados.json")
        cls.docs = tmp / "docs"
        g.gerar(cls.dados, cls.docs)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_arquivo_copiado_e_carregado(self):
        js = (self.docs / "assets" / "familia-compartilhar.js")
        self.assertTrue(js.exists())
        self.assertIn("?incorporar=", js.read_text(encoding="utf-8"))   # código para incorporar o gráfico em outros sites
        for rel in ("index.html", "juros/index.html", "cambio/index.html", "404.html"):
            t = (self.docs / rel).read_text(encoding="utf-8")
            self.assertIn('/assets/familia-compartilhar.js?v=', t, rel)
            self.assertLess(t.index("/assets/familia.js"), t.index("/assets/familia-compartilhar.js"), rel)   # depois do botão de CSV, para ficarem lado a lado

    def test_script_cobre_os_quatro_portais_e_o_whatsapp(self):
        t = (self.docs / "assets" / "familia-compartilhar.js").read_text(encoding="utf-8")
        for host in ("oleoemnumeros.com.br", "comexemnumeros.com.br", "vooemnumeros.com.br", "economiaemnumeros.com.br"):
            self.assertIn(host, t)
        self.assertIn("https://wa.me/?text=", t)
        self.assertIn("navigator.canShare", t)

class TestComposicaoIPCA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = Path(cls.tmp.name)
        cls.dados = gravar(cls.d / "dados.json")
        cls.saida = cls.d / "docs"
        g.gerar(cls.dados, cls.saida)
        cls.B = g.Base(json.loads(cls.dados.read_text(encoding="utf-8")), json.loads((RAIZ / "data" / "copom_calendario.json").read_text(encoding="utf-8")), dt.date(2026, 11, 13))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ler(self, rel):
        return (self.saida / rel).read_text(encoding="utf-8")

    def test_contribuicao_de_12_meses_reproduz_o_ipca_acumulado(self):
        c = self.B.comp
        self.assertEqual(len(c["grupos"]), 9)
        soma12 = sum(x["c12"] for x in c["grupos"])
        self.assertAlmostEqual(soma12, c["ipca12_calc"], delta=0.03)       # decomposição pela cadeia de índices
        idx = 1.0
        for v in c["geral"]:
            idx *= 1 + v / 100
        self.assertAlmostEqual(c["ipca12_calc"], (idx - 1) * 100, places=9)
        self.assertAlmostEqual(sum(x["imp"][-1] for x in c["grupos"]), c["geral"][-1], delta=0.02)   # impactos do mês somam o índice geral

    def test_impacto_e_peso_vezes_variacao(self):
        s = max(self.B.comp["subs"], key=lambda x: x["imp"])
        self.assertAlmostEqual(s["imp"], s["w"] * s["v"] / 100, places=12)
        self.assertEqual(s["grupo"], next(x["nome"] for x in self.B.comp["grupos"] if x["cod"] in ("2", "5")))

    def test_secao_na_pagina_de_inflacao(self):
        t = self.ler("inflacao/index.html")
        self.assertIn('id="composicao"', t)
        self.assertIn("Composição do IPCA de setembro de 2026", t)
        self.assertIn("O grupo que mais pesou foi", t)
        self.assertIn("Itens que mais pressionaram o IPCA de setembro de 2026", t)
        self.assertIn("Itens que mais aliviaram", t)
        self.assertIn("Energia elétrica residencial", t)
        self.assertIn("contribuição para o IPCA do mês, em pontos percentuais", t)
        self.assertIn("contribuição para o IPCA em 12 meses, em pontos percentuais", t)
        for slug in ("ipca-contribuicao-grupos-mes", "ipca-contribuicao-grupos-12m", "ipca-itens-contribuicao"):
            self.assertTrue((self.saida / "dados" / f"{slug}.csv").exists(), slug)
        self.assertEqual(t.count("<h1"), 1)

    def test_csv_dos_itens_e_o_historico_dos_grupos(self):
        itens = (self.saida / "dados" / "ipca-itens-contribuicao.csv").read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(itens[0], "Código;Item;Grupo;Variação no mês (%);Peso (%);Contribuição (p.p.);Variação em 12 meses (%)")
        self.assertEqual(len([l for l in itens if l]), 1 + 63)
        cont = [float(l.split(";")[5].replace(",", ".")) for l in itens[1:] if l]
        self.assertEqual(cont, sorted(cont, reverse=True))                  # do que mais pesou para o que menos pesou
        hist = (self.saida / "dados" / "ipca-contribuicao-grupos-mes.csv").read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(hist[0], "Mês;Grupo;Variação (%);Peso (%);Contribuição (p.p.)")
        self.assertEqual(len([l for l in hist if l]), 1 + 12 * 9)

    def test_card_na_home_e_fonte_no_sobre(self):
        h = self.ler("index.html")
        self.assertIn("Composição do IPCA de setembro de 2026", h)
        self.assertIn('href="/inflacao/#composicao"', h)
        self.assertIn("Composição do IPCA:", self.ler("sobre/index.html"))
        self.assertIn("contribuição de cada item", self.ler("dados/index.html").lower())

    def test_sem_composicao_nada_quebra_nem_aparece(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            d = json.loads(self.dados.read_text(encoding="utf-8"))
            del d["composicao"]
            (tmp / "d.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            g.gerar(tmp / "d.json", tmp / "docs")
            for rel in ("inflacao/index.html", "index.html"):
                t = (tmp / "docs" / rel).read_text(encoding="utf-8")
                self.assertNotIn("Composição do IPCA de", t, rel)
                self.assertNotIn('id="composicao"', t, rel)
            self.assertFalse((tmp / "docs" / "dados" / "ipca-itens-contribuicao.csv").exists())

    def test_composicao_incompleta_e_ignorada(self):
        base = json.loads(self.dados.read_text(encoding="utf-8"))
        for ruim in ({**base["composicao"], "meses": base["composicao"]["meses"][:5]},
                     {**base["composicao"], "grupos": base["composicao"]["grupos"][:3]},
                     {**base["composicao"], "geral": {"v": ["x"] * 12}}):
            b2 = dict(base, composicao=ruim)
            B = g.Base(b2, json.loads((RAIZ / "data" / "copom_calendario.json").read_text(encoding="utf-8")), dt.date(2026, 11, 13))
            self.assertIsNone(B.comp)

    def test_texto_sem_lixo_e_com_sinal_de_menos_de_verdade(self):
        t = self.ler("inflacao/index.html")
        sec = t[t.index('id="composicao"'):t.index("<h2>Últimos 12 meses</h2>")]
        for ruim in (r"\bNone\b", r"\bnan\b", r"\bundefined\b"):
            self.assertIsNone(re.search(ruim, sec), ruim)
        self.assertNotRegex(sec, r"\d-\d")                                   # nada de hífen como sinal em número


class TestMunicipios(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = Path(cls.tmp.name)
        cls.dados = gravar(cls.d / "dados.json")
        cls.munp = gravar_mun(cls.d / "mun.json")
        cls.saida = cls.d / "docs"
        cls.caminhos = g.gerar(cls.dados, cls.saida, mun_path=cls.munp)
        cls.mun = municipios_exemplo()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ler(self, rel):
        return (self.saida / rel).read_text(encoding="utf-8")

    def gerar_outro(self, nome, mexe=None, **kw):
        """Gera o site em outra pasta, com o arquivo de municípios alterado por `mexe` (ou sem ele)."""
        d = json.loads(self.munp.read_text(encoding="utf-8"))
        if mexe:
            mexe(d)
        p = self.d / f"{nome}.json"
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        saida = self.d / nome
        return g.gerar(self.dados, saida, mun_path=p, **kw), saida

    def test_paginas_geradas(self):
        fichas = [c for c in self.caminhos if c.startswith("/municipios/") and c.count("/") == 4]
        self.assertEqual(len(fichas), 12)                                     # só as cidades da lista 'sel'
        for c in ("/municipios/", "/municipios/bahia/", "/municipios/sao-paulo/", "/municipios/minas-gerais/", "/municipios/bahia/salvador/"):
            self.assertIn(c, self.caminhos)
        self.assertNotIn("/municipios/bahia/abaira/", self.caminhos)          # município pequeno: entra nos totais, mas sem ficha
        self.assertEqual(len(self.caminhos), len(set(self.caminhos)))
        for c in self.caminhos:
            if c.startswith("/municipios/"):
                self.assertTrue((self.saida / c.strip("/") / "index.html").exists(), c)

    def test_menu_inicio_sobre_e_sitemap(self):
        topo = self.ler("index.html")
        hrefs = re.findall(r'<a href="([^"]+)"', topo[topo.index("<nav"):topo.index("</nav>")])
        self.assertIn("/municipios/", hrefs)
        self.assertEqual(hrefs[2], "/sumario/")      # Início, Resumos e Sumário primeiro
        self.assertEqual(hrefs[3], "/municipios/")   # depois, a sua cidade
        self.assertIn("Buscar uma cidade", topo)
        self.assertIn("Fichas de <strong>12 cidades</strong>", topo)
        self.assertIn("Siconfi", self.ler("sobre/index.html"))
        sm = self.ler("sitemap.xml")
        self.assertIn("/municipios/bahia/salvador/", sm)
        self.assertNotIn("/municipios/bahia/abaira/", sm)
        self.assertEqual(sm.count("/municipios/"), 16)

    def test_ficha_com_contas(self):
        h = self.ler("municipios/bahia/salvador/index.html")
        self.assertIn("<h1>População e PIB de Salvador (BA)</h1>", h)
        self.assertIn("do mesmo porte</h2>", h)  # liga as fichas da mesma UF entre si
        self.assertIn('href="/municipios/bahia/feira-de-santana/"', h)
        self.assertIn("2.417.000 habitantes", h)
        for sec in ("De onde vem o PIB de Salvador", "De onde vem o dinheiro da prefeitura de Salvador", "Para onde vai o dinheiro da prefeitura de Salvador", "Principais tributos e repasses"):
            self.assertIn(sec, h)
        pib = self.mun["pib"]["2927408"]["pib"] * 1000.0
        pc = pib / self.mun["pop_pib"]["2927408"]
        self.assertIn(g.nf(pc, 0), h)                                          # PIB per capita = PIB do ano / população do mesmo ano
        self.assertIn(g.brl_abrev(pib), h)
        self.assertIn("Saúde", h)
        self.assertIn("Transferências correntes", h)

    def test_texto_diz_de_que_ano_e_a_populacao_do_pib_per_capita(self):
        h = self.ler("municipios/bahia/salvador/index.html")
        self.assertIn("com a população de 2022", h)
        self.assertIn("divide o PIB pela população do IBGE de 2022", h)
        _, saida = self.gerar_outro("sem_ano_pop", lambda d: d.pop("pop_pib_ano"))              # arquivo antigo, sem o ano: o texto continua correto
        h2 = (saida / "municipios/bahia/salvador/index.html").read_text(encoding="utf-8")
        self.assertIn("divide o PIB pela população do IBGE.", h2)
        self.assertNotIn("com a população de", h2)

    def test_areas_de_despesa_em_ordem_do_maior_gasto_mesmo_com_arquivo_em_ordem_alfabetica(self):
        def mexe(d):                                                        # o robô grava com sort_keys=True
            f = d["contas"]["2927408"]["des"]["funcoes"]
            d["contas"]["2927408"]["des"]["funcoes"] = dict(sorted(f.items()))
        _, saida = self.gerar_outro("alfabetica", mexe)
        h = (saida / "municipios/bahia/salvador/index.html").read_text(encoding="utf-8")
        self.assertIn("a área em que mais gastou foi Saúde", h)
        bloco = h[h.index("Para onde vai o dinheiro"):]
        self.assertLess(bloco.index(">Saúde<"), bloco.index(">Administração<"))

    def test_setores_de_outro_ano_sao_avisados_e_percentuais_fecham_em_100(self):
        h = self.ler("municipios/bahia/salvador/index.html")
        self.assertIn("A divisão por setor mais recente nos dados abertos do IBGE é a de 2022, e não a de 2023.", h)
        self.assertIn("% do PIB de 2022", h)
        self.assertIn("setores do PIB de 2022", h)
        bloco = h[h.index("De onde vem o PIB de Salvador"):h.index("<details")]
        pcts = [float(x.replace(",", ".")) for x in re.findall(r'<span class="v">([\d,]+)%</span>', bloco)]
        self.assertEqual(len(pcts), 5)
        self.assertAlmostEqual(sum(pcts), 100.0, delta=0.3)
        _, saida = self.gerar_outro("mesmo_ano", lambda d: d.update({"setores_ano": "2023"}))
        h2 = (saida / "municipios/bahia/salvador/index.html").read_text(encoding="utf-8")
        self.assertNotIn("divisão por setor mais recente", h2)
        self.assertIn("% do PIB de 2023", h2)

    def test_formato_antigo_com_setores_dentro_do_pib_continua_valendo(self):
        def mexe(d):
            for c, st in d.pop("setores").items():
                d["pib"][c].update(st)
            d.pop("setores_ano")
        _, saida = self.gerar_outro("formato_antigo", mexe)
        h = (saida / "municipios/bahia/salvador/index.html").read_text(encoding="utf-8")
        self.assertIn("De onde vem o PIB de Salvador", h)
        self.assertIn("% do PIB de 2023", h)

    def test_ficha_sem_contas_mostra_aviso_e_continua_com_pib(self):
        h = self.ler("municipios/bahia/alagoinhas/index.html")
        self.assertIn("A prefeitura ainda não tem as contas anuais utilizáveis", h)
        self.assertNotIn("De onde vem o dinheiro da prefeitura", h)
        self.assertNotIn("Receita da prefeitura ·", h)
        self.assertIn("De onde vem o PIB de Alagoinhas", h)
        self.assertIn("160.000 habitantes", h)

    def test_links_para_sites_irmaos_so_quando_a_pagina_existe(self):
        def links(rel):
            h = self.ler(rel)
            return re.findall(r'href="(https://(?:comex|oleo)emnumeros\.com\.br/[^"]+)"', h)
        sal = links("municipios/bahia/salvador/index.html")
        self.assertIn("https://comexemnumeros.com.br/municipio/salvador-ba/", sal)
        self.assertIn("https://oleoemnumeros.com.br/royalties/bahia/salvador/", sal)
        esp = links("municipios/bahia/esplanada/index.html")
        self.assertIn("https://oleoemnumeros.com.br/royalties/bahia/esplanada/", esp)
        self.assertFalse([x for x in esp if "/municipio/" in x])               # Esplanada não tem página no Comex
        san = links("municipios/sao-paulo/santos/index.html")
        self.assertIn("https://comexemnumeros.com.br/municipio/santos-sp/", san)
        self.assertFalse([x for x in san if "/royalties/" in x])
        ala = self.ler("municipios/bahia/alagoinhas/index.html")
        self.assertNotIn("Mais sobre Alagoinhas", ala)                         # sem nenhum link, o bloco nem aparece
        self.assertFalse([x for x in links("municipios/bahia/alagoinhas/index.html") if "/municipio/" in x or "/royalties/" in x])

    def test_continue_explorando_na_ficha_so_com_paginas_que_existem(self):
        sal = self.ler("municipios/bahia/salvador/index.html")
        i = sal.index('class="continue"')
        bloco = sal[i:sal.index("</section>", i)]
        self.assertIn("https://vooemnumeros.com.br/aeroportos/ssa/", bloco)
        self.assertIn("https://comexemnumeros.com.br/municipio/salvador-ba/", bloco)
        self.assertIn('data-goatcounter-click="continue/economia-voo"', bloco)
        # cidade sem página nos outros portais: nada de índice geral de outro site na ficha
        ala = self.ler("municipios/bahia/alagoinhas/index.html")
        j = ala.index('class="continue"')
        self.assertNotRegex(ala[j:ala.index("</section>", j)], r"https://(?:comex|oleo|voo)emnumeros")
        self.assertIn("https://oleoemnumeros.com.br/precos/", self.ler_raiz("inflacao/index.html"))

    def ler_raiz(self, rel):
        return (self.saida / rel).read_text(encoding="utf-8")

    def test_link_do_bolsa_familia_so_quando_ha_dado_do_municipio(self):
        self.assertNotIn("/bolsa-familia/", self.ler("municipios/bahia/salvador/index.html").replace('href="/bolsa-familia/"', ""))   # sem BF no site
        bf = bf_exemplo()
        bf["nomes"]["292740"] = ["Salvador", "BA"]                              # o BF usa o código de 6 dígitos
        bf["pop"]["292740"] = 2_417_000
        for mes in bf["meses"].values():
            mes["292740"] = [90_000, 230_000, 61_000_000.0]
        bfp = self.d / "bf_salvador.json"
        bfp.write_text(json.dumps(bf, ensure_ascii=False), encoding="utf-8")
        _, saida = self.gerar_outro("com_bf", bf_path=bfp)
        sal = (saida / "municipios/bahia/salvador/index.html").read_text(encoding="utf-8")
        bfm = g.bf_prepara(bf)["mun"]["292740"]                                 # o fixture já tem outra "Salvador" no BF, então o endereço leva o código
        self.assertIn(f'href="/bolsa-familia/{bfm["uf_slug"]}/{bfm["slug"]}/"', sal)
        self.assertIn("Bolsa Família em Salvador", sal)
        lau = (saida / "municipios/bahia/lauro-de-freitas/index.html").read_text(encoding="utf-8")
        self.assertNotIn("Bolsa Família em Lauro de Freitas", lau)             # essa cidade não está nos dados do BF

    def test_posicoes_no_estado_e_no_pais(self):
        B = g.Base(json.loads(self.dados.read_text(encoding="utf-8")), json.loads((RAIZ / "data" / "copom_calendario.json").read_text(encoding="utf-8")),
                   dt.date(2026, 11, 13), mun=self.mun)
        x = B.mun
        ba = [c for c, v in self.mun["nomes"].items() if v[1] == "BA"]
        ordem = sorted(ba, key=lambda c: -self.mun["pib"][c]["pib"])
        self.assertEqual(x["mun"][ordem[0]]["pos_pib"], 1)
        self.assertEqual(x["mun"][ordem[-1]]["pos_pib"], len(ba))
        self.assertEqual(x["uf"]["29"]["n"], len(ba))                           # inclui o município sem ficha
        self.assertEqual(x["br"]["n"], len(self.mun["nomes"]))
        self.assertEqual(sorted(x["mun"][c]["pos_pib_br"] for c in x["mun"]), list(range(1, len(x["mun"]) + 1)))
        self.assertEqual(len(x["fichas"]), 12)
        self.assertAlmostEqual(x["br"]["pib"], sum(v["pib"] for v in x["mun"].values()), places=0)

    def test_busca_json(self):
        idx = json.loads(self.ler("municipios/busca.json"))
        self.assertEqual(len(idx), 12)
        nomes = {i[0] for i in idx}
        self.assertIn("Salvador", nomes)
        self.assertNotIn("Abaíra", nomes)
        sal = next(i for i in idx if i[0] == "Salvador")
        self.assertEqual(sal[1:3], ["BA", "/municipios/bahia/salvador/"])
        self.assertIn("habitantes", sal[3])
        self.assertIn('data-indice="/municipios/busca.json"', self.ler("municipios/index.html"))

    def test_csv_de_pib_e_de_contas(self):
        pib = self.ler("dados/municipios-pib.csv").lstrip("\ufeff").splitlines()
        self.assertEqual(len(pib), 1 + len(self.mun["nomes"]))                  # todos os municípios, com ou sem ficha
        self.assertTrue(any(l.startswith("2900108;Abaíra;BA;") for l in pib))
        contas = self.ler("dados/municipios-contas.csv").lstrip("\ufeff").splitlines()
        self.assertTrue(any(";Receita;" in l and l.startswith("2927408;Salvador;") for l in contas))
        self.assertTrue(any(";Despesa;Saúde;" in l and l.startswith("2927408;") for l in contas))
        self.assertFalse(any(l.startswith("2900702;") for l in contas))         # prefeitura sem contas utilizáveis
        d = self.ler("dados/index.html")
        self.assertIn("municipios-pib.csv", d)
        self.assertIn("municipios-contas.csv", d)

    def test_nada_de_numero_negativo_com_hifen_nem_nan(self):
        for c in self.caminhos:
            if c.startswith("/municipios/"):
                h = self.ler(c.strip("/") + "/index.html")
                self.assertNotIn("nan", re.sub(r"[^a-z]", " ", sem_dados(h).lower()).split(), c)
                self.assertNotIn("R$ -", h, c)
                self.assertNotIn("None", sem_dados(h), c)

    def test_sem_arquivo_ou_com_poucos_municipios_nao_aparece_nada(self):
        caminhos, saida = self.gerar_outro("sem_mun", lambda d: d.update({"pib": {}}))
        self.assertFalse([c for c in caminhos if c.startswith("/municipios")])
        self.assertFalse((saida / "municipios").exists())
        topo = (saida / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("/municipios/", topo)
        self.assertNotIn("municipios-pib", (saida / "dados/index.html").read_text(encoding="utf-8"))
        outro = g.gerar(self.dados, self.d / "sem_arq")
        self.assertFalse([c for c in outro if c.startswith("/municipios")])
        pouco, _ = self.gerar_outro("poucos", lambda d: [d["pib"].pop(c) for c in list(d["pib"])[3:]])
        self.assertFalse([c for c in pouco if c.startswith("/municipios")])

    def test_municipio_sem_setores_ou_sem_contas_degrada(self):
        def mexe(d):
            d["setores"].pop("2927408")                                         # sem a abertura por setor
            d["contas"].pop("3550308")                                          # São Paulo sem contas
        caminhos, saida = self.gerar_outro("degrada", mexe)
        sal = (saida / "municipios/bahia/salvador/index.html").read_text(encoding="utf-8")
        self.assertNotIn("De onde vem o PIB de Salvador", sal)
        self.assertIn("De onde vem o dinheiro da prefeitura de Salvador", sal)
        sp = (saida / "municipios/sao-paulo/sao-paulo/index.html").read_text(encoding="utf-8")
        self.assertIn("A prefeitura ainda não tem as contas anuais utilizáveis", sp)
        self.assertIn("/municipios/bahia/salvador/", caminhos)


class TestImagemDePrevia(unittest.TestCase):
    def test_todas_as_paginas_apontam_para_a_imagem_e_ela_existe(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            g.gerar(gravar(tmp / "d.json"), tmp / "docs")
            png = tmp / "docs" / "assets" / "og.png"
            self.assertTrue(png.exists())
            self.assertEqual(png.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            for rel in ("index.html", "inflacao/index.html", "juros/index.html", "sobre/index.html"):
                h = (tmp / "docs" / rel).read_text(encoding="utf-8")
                # abas com "Temas para postar" usam a imagem com os números do dia (post.png); as outras, a imagem padrão
                aba = rel.split("/")[0]
                img = (f"https://economiaemnumeros.com.br/{aba}/post.png" if f"/{aba}/" in g.TEMAS_PAGINAS and (tmp / "docs" / aba / "post.png").exists()
                       else "https://economiaemnumeros.com.br/assets/og.png")
                self.assertIn(f'<meta property="og:image" content="{img}">', h, rel)
                self.assertIn('<meta name="twitter:card" content="summary_large_image">', h, rel)
            try:
                from PIL import Image
            except ImportError:
                return
            self.assertEqual(Image.open(png).size, (1200, 630))
            self.assertEqual(Image.open(RAIZ / "site" / "og.png").size, (1200, 630))      # imagem de reserva


class TestTextoPtBr(unittest.TestCase):
    def test_slug(self):
        self.assertEqual(g.slugify("São João del-Rei"), "sao-joao-del-rei")
        self.assertEqual(g.slugify("Santa Bárbara d'Oeste"), "santa-barbara-d-oeste")
        self.assertEqual(g.slugify("Poá"), g.slugify("Poa"))

    def test_singular_e_plural(self):
        self.assertEqual(g.milh(1.2), "1,2 milhão")
        self.assertEqual(g.milh(0.3), "0,3 milhão")
        self.assertEqual(g.milh(19.3), "19,3 milhões")
        self.assertEqual(g.brl_abrev(1.1e6), "R$ 1,1 milhão")
        self.assertEqual(g.brl_abrev(13.04e9), "R$ 13,0 bilhões")
        self.assertEqual(g.brl_abrev(230.5e6), "R$ 230,5 milhões")
        self.assertEqual(g.brl_abrev(85_000), "R$ 85 mil")
        self.assertEqual(g.brl_abrev(640), "R$ 640")
        self.assertEqual(g.brl_partes(13.04e9), ("R$ 13,0", "bilhões"))

    def test_estado_com_artigo(self):
        self.assertEqual(g.uf_de("29", "Bahia"), "da Bahia")
        self.assertEqual(g.uf_em("29", "Bahia"), "na Bahia")
        self.assertEqual(g.uf_de("12", "Acre"), "do Acre")
        self.assertEqual(g.uf_em("12", "Acre"), "no Acre")
        self.assertEqual(g.uf_de("35", "São Paulo"), "de São Paulo")
        self.assertEqual(g.uf_em("35", "São Paulo"), "em São Paulo")
        for cod, (slug, nome, sigla) in g.UFS.items():
            self.assertTrue(g.uf_em(cod, nome).endswith(nome))


class TestResumoSemana(unittest.TestCase):
    """A manchete do resumo semanal destaca a maior mudança do Focus; sem mudança relevante, diz que o mercado manteve."""

    def item(self, ind, ano, med, ant):
        return {"indicador": ind, "ano": ano, "mediana": med, "semana_anterior": ant}

    def test_destaca_a_maior_mudanca(self):
        itens = [self.item("IPCA", 2026, 5.22, 5.21), self.item("IPCA", 2027, 4.90, 4.76), self.item("Selic", 2026, 13.75, 13.75)]
        self.assertEqual(g.focus_manchete(itens), "Mercado eleva a projeção de inflação para 2027: 4,90%")

    def test_queda_do_dolar(self):
        itens = [self.item("Câmbio", 2026, 5.30, 5.40), self.item("IPCA", 2026, 5.0, 5.0)]
        self.assertEqual(g.focus_manchete(itens), "Mercado reduz a projeção do dólar para o fim de 2026: R$ 5,30")

    def test_sem_mudanca_relevante(self):
        itens = [self.item("IPCA", 2026, 5.0, 5.01), self.item("Selic", 2026, 13.75, 13.75), self.item("IPCA", 2027, 4.0, 4.0)]
        self.assertEqual(g.focus_manchete(itens), "Mercado mantém as projeções para 2026: inflação em 5,00% e Selic em 13,75%")


class TestResumoMensalTexto(unittest.TestCase):
    """O texto do resumo do mês vem de regras: recorde da série, post do X dentro de 280 caracteres, insight com a meta."""

    def test_extremo(self):
        self.assertEqual(g._extremo([10, 11, 12, 13, 14, 20, 1, 2, 3, 4, 5, 6, 7, 19], 13), {"tipo": "maior", "n": 8, "janela": False})
        self.assertEqual(g._extremo(list(range(14)), 13), {"tipo": "maior", "n": 14, "janela": True})
        self.assertIsNone(g._extremo([5, 3, 9, 8, 7, 9, 6], 6))

    def test_post_x_cabe_em_280(self):
        url = "https://economiaemnumeros.com.br/resumo/mes/2026-10/"
        cab = "Inflação em outubro de 2026: IPCA de 0,14% no mês e 4,63% em 12 meses."
        extras = ["Acumulado em 12 meses: o maior em 14 meses.", "Maior pressão: " + "tomate " * 30]
        x = g.montar_x(url, cab, extras, "#ipca #inflacao")
        self.assertLessEqual(len(x.replace(url, "x" * 23)), 280)
        self.assertIn(url, x)
        self.assertIn("Acumulado em 12 meses", x)           # o extra curto fica; o comprido sai
        self.assertNotIn("tomate tomate", x)

    def test_insight_com_a_meta_e_o_peso_do_grupo(self):
        from types import SimpleNamespace as NS
        B = NS(selic=13.75)
        comp = {"grupos": [{"nome": "Alimentação e bebidas", "imp": [0.22]}, {"nome": "Transportes", "imp": [-0.12]}]}
        d = {"im": 0.14, "i12": 4.63, "comp": comp}
        t = g.resumo_ipca_insight(B, d)
        self.assertIn("pressionou o índice em +0,22 p.p., mais do que o IPCA do mês", t)   # impacto maior que o índice: compensado por outros grupos
        self.assertIn("acima do teto da meta (4,50%)", t)
        d = {"im": 0.30, "i12": 3.2, "comp": comp}
        t = g.resumo_ipca_insight(B, d)
        self.assertIn("respondeu por 73% do IPCA do mês", t)
        self.assertIn("dentro do intervalo da meta", t)


class TestJurosDosBancos(unittest.TestCase):
    def test_juros_prepara_marca_atipica_e_nomeia_bancos(self):
        import gerar_site as g
        taxas = [("BCO SOFISA S.A.", 0.06), ("BCO SAFRA S.A.", 1.63), ("CAIXA ECONOMICA FEDERAL", 3.2),
                 ("BCO DO BRASIL S.A.", 4.1), ("NU FINANCEIRA S.A. CFI", 6.2), ("SUMUP SCFI S.A", 21.4)]
        linhas = [["PESSOA FÍSICA", "Crédito pessoal não consignado - Prefixado", i + 1, n, "1", am, 0.0] for i, (n, am) in enumerate(taxas)]
        linhas.append(["PESSOA FÍSICA", "Cheque especial - Prefixado", 1, "CAIXA ECONOMICA FEDERAL", "1", 7.5, 138.0])
        j = {"inicio": "2026-10-30", "fim": "2026-11-06", "atual": linhas, "anterior": [l[:5] + [l[5] + 0.1, l[6]] for l in linhas], "mes": "2026-10",
             "mensal": [["", "Financiamento imobiliário com taxas reguladas - Pós-fixado referenciado em TR", 1, "CAIXA ECONOMICA FEDERAL", "1", 0.7, 8.7]]}
        J = g.juros_prepara(j)
        ep = J["mods"]["emprestimo-pessoal"]
        self.assertTrue(ep["linhas"][0]["atipica"])          # 0,06% ao mês fica marcada
        self.assertEqual(ep["barato"]["banco"], "Safra")      # o "mais barato" é o primeiro típico
        self.assertAlmostEqual(ep["linhas"][1]["ant"], 1.73)  # comparação com 4 semanas antes
        self.assertEqual(J["bancos"]["caixa"]["nome"], "Caixa")
        self.assertEqual(J["mes"], "novembro de 2026")
        self.assertEqual(g.juros_nome_banco("BCO INDUSTRIAL DO BRASIL S.A."), "Banco Industrial do Brasil")
        self.assertAlmostEqual(g._parcela(10000, 2, 12), 945.60, places=2)


class TestFpm(unittest.TestCase):
    """FPM por município (scripts/fpm.py -> data/transferencias): página da cidade, índice, busca e resumo na ficha."""

    @classmethod
    def setUpClass(cls):
        import gzip
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = Path(cls.tmp.name)
        cls.dados = gravar(cls.d / "dados.json")
        cls.munp = gravar_mun(cls.d / "mun.json")
        mun = municipios_exemplo()
        ufs = {u: "x" for u in ["AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA", "PB", "PR", "PE", "PI",
                                "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO"]}
        tr = cls.d / "transferencias"
        tr.mkdir()
        hoje = dt.datetime.fromisoformat(json.loads(cls.dados.read_text(encoding="utf-8"))["gerado_em"]).date()
        a, m = hoje.year - 2, hoje.month
        while (a, m) <= (hoje.year, hoje.month):
            ym = f"{a}-{m:02d}"
            reg = {}
            for i, cod in enumerate(mun["pop"]):
                chave = cod[:6] if i % 2 else cod                  # a API pode trazer o código com 6 dígitos
                reg[chave] = {"FPM/FPM": [100.0 + i, 50.0, 80.0, 230.0 + i], "FPM 1%/FPM 1%": [0.0, 0.0, 0.0, 0.0], "FUNDEB/FPM": [1.0, 1.0, 1.0, 3.0]}
            (tr / f"{ym}.json.gz").write_bytes(gzip.compress(json.dumps({"mes": ym, "ufs": ufs, "mun": reg}).encode()))
            a, m = (a + 1, 1) if m == 12 else (a, m + 1)
        (tr / "debug.json").write_text("{}", encoding="utf-8")
        cls.saida = cls.d / "docs"
        cls.caminhos = g.gerar(cls.dados, cls.saida, mun_path=cls.munp, transf_path=tr)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_paginas(self):
        self.assertIn("/fpm/", self.caminhos)
        fpm = [c for c in self.caminhos if c.endswith("/fpm/") and c.startswith("/municipios/")]
        self.assertEqual(len(fpm), 12)                                         # uma por cidade com ficha
        t = (self.saida / "municipios" / "bahia" / "salvador" / "fpm" / "index.html").read_text(encoding="utf-8")
        self.assertIn("<title>FPM de Salvador (BA):", t)
        self.assertIn("Repasses por decêndio", t)
        self.assertNotIn("FUNDEB", t.upper().split("<MAIN")[1].split("COMO LER")[0])   # a parcela do Fundeb não entra na soma
        self.assertIn('href="/dados/fpm-municipios.csv"', t)

    def test_resumo_na_ficha_e_busca(self):
        t = (self.saida / "municipios" / "bahia" / "salvador" / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="/municipios/bahia/salvador/fpm/"', t)
        idx = json.loads((self.saida / "fpm" / "busca.json").read_text(encoding="utf-8"))
        self.assertEqual(len(idx), 12)
        self.assertTrue(all(x[2].endswith("/fpm/") for x in idx))

    def test_datas_dos_repasses(self):
        datas = g.fpm_datas(dt.date(2026, 11, 27), 4)
        self.assertEqual(datas, [dt.date(2026, 11, 30), dt.date(2026, 12, 10), dt.date(2026, 12, 18), dt.date(2026, 12, 30)])   # 20/12 é domingo
        self.assertEqual(g.fpm_datas(dt.date(2027, 2, 21), 1), [dt.date(2027, 2, 26)])                                       # 28/02/2027 é domingo

    def test_sem_dados_sem_paginas(self):
        caminhos = g.gerar(self.dados, self.d / "sem", mun_path=self.munp, transf_path=self.d / "nao-existe")
        self.assertNotIn("/fpm/", caminhos)


class TestTemasParaPostar(unittest.TestCase):
    def test_abas_tem_a_caixa_com_post_do_x_e_legenda(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            g.gerar(gravar(tmp / "d.json"), tmp / "docs")
            h = (tmp / "docs" / "inflacao" / "index.html").read_text(encoding="utf-8")
            self.assertIn("Temas para postar", h)
            self.assertIn('id="post-x"', h)
            self.assertIn('id="post-ig"', h)
            self.assertNotIn("#", h[h.index('id="post-x"'):h.index("</textarea>", h.index('id="post-x"'))])  # sem hashtags no X
            self.assertNotIn("Temas para postar", (tmp / "docs" / "sobre" / "index.html").read_text(encoding="utf-8"))


class TestCalendarioBolsaFamilia(unittest.TestCase):
    def test_regra_reproduz_o_calendario_oficial_de_2026(self):
        for m in range(1, 10):  # outubro a dezembro de 2026 tiveram calendário extraordinário
            self.assertEqual(g.bf_previsao(2026, m), g.BF_OFICIAL[2026][m], m)

    def test_proximo_pagamento_vira_o_mes_depois_do_ultimo_dia(self):
        import datetime as dt
        self.assertEqual(g.bf_proximo(dt.date(2026, 12, 4)), (2026, 12))
        self.assertEqual(g.bf_proximo(dt.date(2026, 12, 15)), (2027, 1))
