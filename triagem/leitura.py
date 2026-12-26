"""Converte um e-mail bruto em dados simples de usar."""

import hashlib
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email import message_from_bytes, policy
from email.message import EmailMessage
from email.utils import parseaddr
from html.parser import HTMLParser
from pathlib import PurePosixPath

EXTENSOES_ACEITAS = {".pdf", ".png", ".jpg", ".jpeg", ".txt", ".csv", ".xlsx", ".docx"}
TAMANHO_MAXIMO = 10 * 1024 * 1024


@dataclass
class Anexo:
    nome: str
    conteudo: bytes = field(repr=False)
    recusa: str | None = None


@dataclass
class Mensagem:
    chave: str
    message_id: str
    referencias: list[str]
    remetente: str
    nome: str
    assunto: str
    corpo: str
    recebida_em: datetime
    automatica: bool
    anexos: list[Anexo]


class _TextoDoHtml(HTMLParser):
    QUEBRAS = {"p", "br", "div", "li", "tr", "h1", "h2", "h3"}

    def __init__(self):
        super().__init__()
        self.partes: list[str] = []
        self.ignorar = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.ignorar += 1
        elif tag in self.QUEBRAS:
            self.partes.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self.ignorar:
            self.ignorar -= 1

    def handle_data(self, data):
        if not self.ignorar:
            self.partes.append(data)


def html_para_texto(html: str) -> str:
    leitor = _TextoDoHtml()
    leitor.feed(html)
    leitor.close()
    linhas = (re.sub(r"\s+", " ", linha).strip() for linha in "".join(leitor.partes).splitlines())
    return "\n".join(linha for linha in linhas if linha)


def nome_seguro(nome: str) -> str:
    """Remove pastas e caracteres especiais: o nome do anexo vem de quem enviou."""
    base = PurePosixPath(nome.replace("\\", "/")).name
    base = re.sub(r"[^\w.\- ]", "_", base).strip(". ")
    if len(base) > 100:
        extensao = PurePosixPath(base).suffix[:10]
        base = base[:100 - len(extensao)] + extensao
    return base or "anexo"


def _corpo(msg: EmailMessage) -> str:
    parte = msg.get_body(preferencelist=("plain", "html"))
    if parte is None:
        return ""
    try:
        texto = parte.get_content()
    except LookupError:  # codificação desconhecida no cabeçalho
        texto = parte.get_payload(decode=True).decode("utf-8", "replace")
    return html_para_texto(texto) if parte.get_content_type() == "text/html" else texto.strip()


def sem_citacao(corpo: str) -> str:
    """Só o texto novo: sem a conversa anterior citada numa resposta."""
    novas = []
    for linha in corpo.splitlines():
        if re.match(r"\s*(Em .+ escreveu:|On .+ wrote:|-+ ?Mensagem original)", linha, re.I):
            break
        if not linha.lstrip().startswith(">"):
            novas.append(linha)
    return "\n".join(novas).strip()


def _anexos(msg: EmailMessage) -> list[Anexo]:
    anexos = []
    for parte in msg.iter_attachments():
        nome = nome_seguro(parte.get_filename() or "anexo")
        conteudo = parte.get_payload(decode=True) or b""
        recusa = None
        if PurePosixPath(nome).suffix.lower() not in EXTENSOES_ACEITAS:
            recusa = "tipo de arquivo não aceito"
        elif len(conteudo) > TAMANHO_MAXIMO:
            recusa = "arquivo maior que 10 MB"
        anexos.append(Anexo(nome, conteudo, recusa))
    return anexos


def _automatica(msg: EmailMessage, remetente: str) -> bool:
    """Robôs, listas e avisos de erro nunca recebem resposta, para não criar um ciclo."""
    if str(msg.get("Auto-Submitted", "no")).strip().lower() != "no":
        return True
    if msg.get("List-Id") or str(msg.get("Precedence", "")).strip().lower() in {"bulk", "junk", "list"}:
        return True
    usuario = remetente.partition("@")[0]
    return bool(re.fullmatch(r"(no-?reply|nao-?responda|mailer-daemon|postmaster)([+.\-].*)?", usuario))


def ler(bruto: bytes) -> Mensagem:
    msg = message_from_bytes(bruto, policy=policy.default)
    nome, remetente = parseaddr(str(msg.get("From", "")))
    remetente = remetente.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+", remetente):
        raise ValueError("mensagem sem remetente válido")

    message_id = str(msg.get("Message-ID", "")).strip()
    assunto = re.sub(r"\s+", " ", str(msg.get("Subject", ""))).strip()
    corpo = _corpo(msg)
    anexos = _anexos(msg)
    data = getattr(msg.get("Date"), "datetime", None) or datetime.now(UTC)
    if data.tzinfo is None:
        data = data.replace(tzinfo=UTC)

    # O Message-ID é escolhido por quem envia. Sozinho, permitiria que uma mensagem nova
    # fosse descartada como repetida; por isso a chave inclui também o conteúdo.
    resumo = hashlib.sha256()
    for parte in (message_id, remetente, str(msg.get("Date", "")), assunto, corpo):
        resumo.update(parte.encode("utf-8", "replace") + b"\0")
    for anexo in anexos:
        resumo.update(hashlib.sha256(anexo.conteudo).digest())

    referencias = re.findall(r"<[^<>\s]+>", f"{msg.get('In-Reply-To', '')} {msg.get('References', '')}")
    return Mensagem(resumo.hexdigest(), message_id, referencias, remetente, nome or remetente,
                    assunto or "(sem assunto)", corpo, data.astimezone(UTC),
                    _automatica(msg, remetente), anexos)
