"""Sonda temporária: fontes do Investimento em Números respondem ao GitHub?"""
import io, json, zipfile, requests
UA = {"User-Agent": "InvestimentoEmNumeros/1.0 (+https://oleoemnumeros.github.io)"}
def tenta(nome, url, metodo="GET", **kw):
    try:
        r = requests.request(metodo, url, headers={**UA, **kw.pop("headers", {})}, timeout=120, **kw)
        b = r.content
        info = f"{r.status_code} {len(b)} bytes {r.headers.get('content-type','')}"
        if b[:2] == b"PK":
            z = zipfile.ZipFile(io.BytesIO(b))
            info += " ZIP: " + ", ".join(f"{i.filename}({i.file_size})" for i in z.infolist()[:25])
            for i in z.infolist()[:40]:
                if any(k in i.filename for k in ("valor_mobiliario", "posicao_acionaria", "ipe_cia", "DRE_con", "composicao_capital")):
                    t = z.read(i.filename)[:700].decode("latin-1", "replace")
                    info += f"\n   [{i.filename}] {t!r}"
            if "COTAHIST" in url:
                n = z.infolist()[0].filename
                linhas = z.read(n).decode("latin-1").splitlines()
                info += f"\n   linhas {len(linhas)}; " + " | ".join(l for l in linhas if "VALE3" in l or "PETR4" in l)[:600]
        else:
            info += " " + b[:400].decode("utf-8", "replace").replace("\n", " ")
        print("==", nome, info, flush=True)
    except Exception as e:
        print("==", nome, "ERRO", type(e).__name__, e, flush=True)
C = "https://dados.cvm.gov.br/dados/CIA_ABERTA"
tenta("cotahist dia", "https://bvmf.bmfbovespa.com.br/InstDados/SerHist/COTAHIST_D28112026.ZIP")
tenta("cotahist dia 27", "https://bvmf.bmfbovespa.com.br/InstDados/SerHist/COTAHIST_D27112026.ZIP")
tenta("cadastro cvm", f"{C}/CAD/DADOS/cad_cia_aberta.csv")
tenta("fca 2026", f"{C}/DOC/FCA/DADOS/fca_cia_aberta_2026.zip")
tenta("itr 2026", f"{C}/DOC/ITR/DADOS/itr_cia_aberta_2026.zip")
tenta("ipe 2026", f"{C}/DOC/IPE/DADOS/ipe_cia_aberta_2026.zip")
tenta("fre 2026", f"{C}/DOC/FRE/DADOS/fre_cia_aberta_2026.zip")
tenta("rad cvm", "https://www.rad.cvm.gov.br/ENET/frmConsultaExternaCVM.aspx")
tenta("fnet lista", "https://fnet.bmfbovespa.com.br/fnet/publico/pesquisarGerenciadorDocumentosDados?d=1&s=0&l=5&o%5B0%5D%5BdataEntrega%5D=desc&tipoFundo=1",
      headers={"X-Requested-With": "XMLHttpRequest"})
tenta("b3 proventos", "https://sistemaswebb3-listados.b3.com.br/listedCompaniesProxy/CompanyCall/GetListedSupplementCompany/eyJpc3N1aW5nQ29tcGFueSI6IlZBTEUiLCJsYW5ndWFnZSI6InB0LWJyIn0=")
