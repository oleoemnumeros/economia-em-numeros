"""Funções comuns aos robôs do Investimento em Números."""
from __future__ import annotations

import csv
import gzip
import io
import json
import time
import zipfile
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "data"
UA = {"User-Agent": "InvestimentoEmNumeros/1.0 (dados publicos da CVM e da B3)"}
CVM = "https://dados.cvm.gov.br/dados/CIA_ABERTA"


def log(*a):
    print(*a, flush=True)


def baixa(url: str, tentativas: int = 4, timeout: int = 180, **kw) -> bytes:
    """GET com novas tentativas; devolve o conteúdo ou levanta o último erro. 404 não é repetido."""
    ult = None
    for t in range(tentativas):
        try:
            r = requests.get(url, headers={**UA, **kw.pop("headers", {})}, timeout=timeout, **kw)
            if r.status_code == 404:
                raise FileNotFoundError(url)
            r.raise_for_status()
            return r.content
        except FileNotFoundError:
            raise
        except Exception as e:  # noqa: BLE001
            ult = e
            time.sleep(5 * (t + 1))
    raise RuntimeError(f"{url}: {ult}")


def csv_do_zip(conteudo: bytes, nome: str):
    """Linhas (dicts) de um CSV ';' em latin-1 dentro de um zip."""
    z = zipfile.ZipFile(io.BytesIO(conteudo))
    with z.open(nome) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="latin-1", newline=""), delimiter=";")


def nomes_zip(conteudo: bytes) -> list:
    return zipfile.ZipFile(io.BytesIO(conteudo)).namelist()


def grava_json(caminho: Path, obj, gz: bool = False):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    txt = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    if gz:
        caminho.write_bytes(gzip.compress(txt.encode("utf-8"), mtime=0))
    else:
        caminho.write_text(txt, encoding="utf-8")


def le_json(caminho: Path, padrao=None):
    if not caminho.exists():
        return padrao
    b = caminho.read_bytes()
    if caminho.suffix == ".gz":
        b = gzip.decompress(b)
    return json.loads(b.decode("utf-8"))


def num(txt) -> float | None:
    try:
        return float(str(txt).strip())
    except (TypeError, ValueError):
        return None
