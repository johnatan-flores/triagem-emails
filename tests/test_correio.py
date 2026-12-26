"""IMAP e SMTP com servidores simulados."""

import smtplib
from dataclasses import replace
from email.message import EmailMessage

import pytest

from triagem import correio
from triagem.servico import processar

BRUTO = b"From: ana@example.com\r\nSubject: Oi\r\nMessage-ID: <1@example.com>\r\n\r\nOla"


class ImapFalso:
    def __init__(self, *_, **__):
        ImapFalso.comandos = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def login(self, *_):
        pass

    def select(self, *_):
        pass

    def uid(self, comando, *args):
        self.comandos.append((comando, args))
        if comando == "SEARCH":
            return "OK", [b"7 8"]
        if comando == "FETCH":
            return "OK", [(b"cabecalho", BRUTO if args[0] == "7" else b"Subject: ruim\r\n\r\n"), b")"]
        return "OK", []


def test_imap_so_marca_como_lida_o_que_foi_gravado(cfg, monkeypatch):
    monkeypatch.setattr(correio.imaplib, "IMAP4_SSL", ImapFalso)
    r = processar(replace(cfg, modo="servidor"))
    assert r.novos == 1 and len(r.falhas) == 1
    assert [a[0] for c, a in ImapFalso.comandos if c == "STORE"] == ["7"]
    assert all("PEEK" in a[1] for c, a in ImapFalso.comandos if c == "FETCH")


def test_smtp_que_cai_no_envio_e_incerto(cfg, monkeypatch):
    class SmtpFalso:
        def __init__(self, *_, **__):
            self.tls = False

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def starttls(self, context):
            self.tls = True

        def login(self, *_):
            assert self.tls

        def send_message(self, _):
            raise smtplib.SMTPServerDisconnected("caiu")
    monkeypatch.setattr(correio.smtplib, "SMTP", SmtpFalso)
    with pytest.raises(correio.EnvioIncerto):
        correio.enviar(replace(cfg, modo="servidor"), EmailMessage())
