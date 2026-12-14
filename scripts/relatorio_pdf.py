"""PDFs prontos do relatório das 50 maiores cidades: abre cada página do site gerado (docs/) num Chromium sem tela e
imprime em A4, igual ao "Baixar PDF" do navegador. Se um PDF falhar, o botão daquela cidade volta a imprimir pelo
navegador, para nunca apontar para um arquivo que não existe.

Uso: python scripts/relatorio_pdf.py [docs]
"""
from __future__ import annotations

import functools
import http.server
import json
import sys
import threading
from pathlib import Path


def servidor(raiz: Path) -> tuple[http.server.ThreadingHTTPServer, int]:
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(raiz))
    h.log_message = lambda *a, **k: None
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, s.server_address[1]


def volta_para_impressao(pagina: Path, pdf: str, cod: str) -> None:
    t = pagina.read_text(encoding="utf-8")
    t = t.replace(f'<a class="rel-btn" href="{pdf}" download data-goatcounter-click="relatorio/pdf/{cod}">Baixar PDF</a>',
                  f'<button class="rel-btn" type="button" id="rel-imprimir" data-goatcounter-click="relatorio/imprimir/{cod}">Baixar PDF</button>')
    pagina.write_text(t, encoding="utf-8")


def main(docs: Path) -> int:
    fila_arq = docs / "assets" / "relatorio-pdfs.json"
    if not fila_arq.exists():
        print("Sem relatórios para imprimir.")
        return 0
    fila = json.loads(fila_arq.read_text(encoding="utf-8"))
    ok, falhas = 0, []
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sync_playwright = None
    s, porta = servidor(docs)
    try:
        if sync_playwright is None:
            raise RuntimeError("Playwright não instalado")
        with sync_playwright() as p:
            nav = p.chromium.launch()
            pg = nav.new_page(viewport={"width": 1100, "height": 1400})
            for url, pdf, cod in fila:
                destino = docs / url.strip("/") / pdf
                try:
                    pg.goto(f"http://127.0.0.1:{porta}{url}", wait_until="networkidle", timeout=60000)
                    pg.wait_for_selector("body[data-pronto='1']", timeout=30000)
                    pg.emulate_media(media="print")
                    pg.pdf(path=str(destino), format="A4", print_background=True, prefer_css_page_size=True,
                           margin={"top": "0", "bottom": "0", "left": "0", "right": "0"})
                    pg.emulate_media(media="screen")
                    ok += 1
                except Exception as e:  # noqa: BLE001
                    falhas.append(f"{url}: {e}"[:200])
                    volta_para_impressao(docs / url.strip("/") / "index.html", pdf, cod)
            nav.close()
    except Exception as e:  # noqa: BLE001
        falhas.append(f"geral: {e}"[:200])
        for url, pdf, cod in fila:
            if not (docs / url.strip("/") / pdf).exists():
                volta_para_impressao(docs / url.strip("/") / "index.html", pdf, cod)
    finally:
        s.shutdown()
    print(f"PDFs prontos: {ok} de {len(fila)}")
    for f in falhas[:10]:
        print("::warning::PDF do relatório:", f)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1] if len(sys.argv) > 1 else "docs")))
