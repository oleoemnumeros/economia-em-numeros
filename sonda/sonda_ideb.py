"""Sonda temporária: Ideb por município (Inep).

O servidor download.inep.gov.br não envia o certificado intermediário, então a verificação falha com
"unable to get local issuer certificate". A correção mantém a verificação ligada: lê o endereço do
intermediário no próprio certificado do site (campo AIA, "CA Issuers"), baixa esse intermediário e o
junta à lista de autoridades do certifi. Se o intermediário não fechar a cadeia até uma raiz confiável,
a conexão continua falhando.
"""
import gzip
import io
import json
import os
import socket
import ssl
import zipfile

import certifi
import requests
from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding
from cryptography.hazmat.primitives.serialization.pkcs7 import load_der_pkcs7_certificates
from cryptography.x509.oid import AuthorityInformationAccessOID, ExtensionOID

HOST = "download.inep.gov.br"
OUT = "sonda/out4"
os.makedirs(OUT, exist_ok=True)
log = {}


def folha():
    """Certificado do servidor, só para ler o campo AIA (o download em si é verificado).
    Tenta Python com TLS 1.3 e 1.2 e, por fim, o openssl de linha de comando."""
    import subprocess
    import time
    erros = []
    for tent in range(6):
        for maxv in (None, ssl.TLSVersion.TLSv1_2):
            try:
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                if maxv:
                    ctx.maximum_version = maxv
                with socket.create_connection((HOST, 443), timeout=60) as s:
                    with ctx.wrap_socket(s, server_hostname=HOST) as t:
                        log["folha_via"] = f"python {maxv or 'padrão'} tentativa {tent}"
                        return x509.load_der_x509_certificate(t.getpeercert(binary_form=True))
            except Exception as e:
                erros.append(f"python {maxv}: {e}"[:200])
        try:
            r = subprocess.run(["openssl", "s_client", "-connect", f"{HOST}:443", "-servername", HOST, "-showcerts"],
                               input=b"", capture_output=True, timeout=60)
            txt = r.stdout.decode("latin-1")
            if "BEGIN CERTIFICATE" in txt:
                pem = txt[txt.index("-----BEGIN CERTIFICATE-----"):txt.index("-----END CERTIFICATE-----") + 25]
                log["folha_via"] = f"openssl tentativa {tent}"
                log["openssl_cadeia"] = [l for l in txt.splitlines() if l.strip().startswith(("0 s:", "1 s:", "2 s:", "i:"))][:8]
                return x509.load_pem_x509_certificate(pem.encode())
            erros.append(("openssl: " + r.stderr.decode("latin-1"))[:300])
        except Exception as e:
            erros.append(f"openssl: {e}"[:200])
        time.sleep(20)
    log["folha_erros"] = erros
    raise RuntimeError("não foi possível ler o certificado do servidor")


def intermediarios(cert, prof=0):
    """Segue os endereços 'CA Issuers' até 3 níveis, devolvendo os certificados em PEM."""
    if prof > 3:
        return []
    try:
        aia = cert.extensions.get_extension_for_oid(ExtensionOID.AUTHORITY_INFORMATION_ACCESS).value
    except x509.ExtensionNotFound:
        return []
    out = []
    for d in aia:
        if d.access_method != AuthorityInformationAccessOID.CA_ISSUERS:
            continue
        url = d.access_location.value
        r = requests.get(url, timeout=60)
        log.setdefault("aia", []).append({"url": url, "status": r.status_code, "tam": len(r.content)})
        b = r.content
        certs = []
        try:
            certs = [x509.load_der_x509_certificate(b)]
        except Exception:
            try:
                certs = [x509.load_pem_x509_certificate(b)]
            except Exception:
                certs = load_der_pkcs7_certificates(b)
        for c in certs:
            log.setdefault("intermediarios", []).append({"assunto": c.subject.rfc4514_string(), "emissor": c.issuer.rfc4514_string()})
            out.append(c.public_bytes(Encoding.PEM).decode())
            if c.subject != c.issuer:
                out += intermediarios(c, prof + 1)
    return out


def principal():
    f = folha()
    log["folha"] = {"assunto": f.subject.rfc4514_string(), "emissor": f.issuer.rfc4514_string(), "validade": str(f.not_valid_after_utc)}
    pacote = "/tmp/ca-inep.pem"
    with open(pacote, "w") as fh:
        fh.write(open(certifi.where()).read() + "\n" + "\n".join(intermediarios(f)))

    S = requests.Session()
    S.verify = pacote
    S.headers["User-Agent"] = "Mozilla/5.0 (dados abertos; sonda)"

    for etapa in ("anos_iniciais", "anos_finais", "ensino_medio"):
        for ano in (2025, 2023):
            k = f"{etapa}_{ano}"
            url = f"https://{HOST}/ideb/resultados/divulgacao_{etapa}_municipios_{ano}.zip"
            try:
                r = S.get(url, timeout=300)
            except Exception as e:
                log[k] = {"erro": str(e)[:400]}
                continue
            log[k] = {"status": r.status_code, "tam": len(r.content)}
            if r.status_code != 200 or r.content[:2] != b"PK":
                continue
            z = zipfile.ZipFile(io.BytesIO(r.content))
            log[k]["arquivos"] = z.namelist()
            nome = [n for n in z.namelist() if n.lower().endswith((".xlsx", ".xls"))]
            if not nome:
                continue
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(z.read(nome[0])), read_only=True)
            ws = wb[wb.sheetnames[0]]
            linhas = [[("" if c is None else str(c)) for c in l] for l in ws.iter_rows(values_only=True)]
            log[k]["linhas"] = len(linhas)
            with gzip.open(f"{OUT}/ideb_{k}.json.gz", "wt", encoding="utf-8") as g:
                json.dump(linhas, g, ensure_ascii=False)
            sal = [l for l in linhas if "2927408" in l]
            json.dump({"cabecalho_amostra": linhas[:12], "salvador": sal}, open(f"{OUT}/ideb_{k}_salvador.json", "w"), ensure_ascii=False, indent=1)
            break  # ano mais recente que existir


try:
    principal()
except Exception as e:  # o log sai mesmo com erro, para o commit da sonda
    log["erro_geral"] = f"{type(e).__name__}: {e}"[:500]
json.dump(log, open(f"{OUT}/_log.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(log, ensure_ascii=False, indent=1))
