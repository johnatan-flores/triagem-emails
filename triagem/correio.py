"""Entrada e saída de e-mails: por pasta (demonstração) ou por IMAP e SMTP."""

import imaplib
import smtplib
import ssl
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from email.message import EmailMessage
from pathlib import Path

from .config import Config

# (identificação, conteúdo, função que marca como lida)
Item = tuple[str, bytes, Callable[[], None]]


class EnvioIncerto(Exception):
    """A conexão caiu depois de iniciar o envio: a mensagem pode ou não ter saído."""


def _da_pasta(pasta: Path) -> Iterator[Item]:
    # A pasta não é alterada: mensagens já tratadas são reconhecidas pelo banco.
    for arquivo in sorted(pasta.glob("*.eml")):
        yield arquivo.name, arquivo.read_bytes(), lambda: None


def _do_imap(cfg: Config) -> Iterator[Item]:
    with imaplib.IMAP4_SSL(cfg.imap_host, ssl_context=ssl.create_default_context(), timeout=30) as imap:
        imap.login(cfg.imap_usuario, cfg.imap_senha)
        imap.select("INBOX")
        _, resposta = imap.uid("SEARCH", None, "UNSEEN")
        for uid in (resposta[0] or b"").split():
            uid = uid.decode()
            # PEEK não marca como lida: isso só acontece depois de gravar no banco.
            _, partes = imap.uid("FETCH", uid, "(BODY.PEEK[])")
            bruto = next((p[1] for p in partes if isinstance(p, tuple)), None)
            if bruto is not None:
                yield f"UID {uid}", bruto, lambda uid=uid: imap.uid("STORE", uid, "+FLAGS", r"(\Seen)")


@contextmanager
def abrir_entrada(cfg: Config):
    itens = _do_imap(cfg) if cfg.modo == "servidor" else _da_pasta(cfg.entrada)
    try:
        yield itens
    finally:
        itens.close()


def enviar(cfg: Config, msg: EmailMessage) -> None:
    if cfg.modo == "pasta":
        cfg.saida.mkdir(parents=True, exist_ok=True)
        nome = str(msg["Message-ID"]).strip("<>").partition("@")[0]
        (cfg.saida / f"{nome}.eml").write_bytes(msg.as_bytes())
        return
    with smtplib.SMTP(cfg.smtp_host, cfg.smtp_porta, timeout=30) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        smtp.login(cfg.smtp_usuario, cfg.smtp_senha)
        try:
            smtp.send_message(msg)
        except (smtplib.SMTPServerDisconnected, TimeoutError, ConnectionError) as erro:
            raise EnvioIncerto(str(erro)) from erro
