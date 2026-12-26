from email.message import EmailMessage

import pytest

from triagem.config import Config


@pytest.fixture
def cfg(tmp_path):
    c = Config(dados=tmp_path, painel_senha="senha-de-teste")
    c.entrada.mkdir()
    return c


@pytest.fixture
def receber(cfg):
    """Coloca um e-mail na caixa de entrada."""
    def _receber(ident, assunto="Oi", corpo="Olá", de="Ana Reis <ana@example.com>", anexos=(), html=False, **cab):
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = de, "atendimento@example.com", assunto
        msg["Message-ID"], msg["Date"] = f"<{ident}@example.com>", "Fri, 25 Dec 2026 12:00:00 +0000"
        for k, v in cab.items():
            msg[k.replace("_", "-")] = v
        msg.set_content(corpo, subtype="html" if html else "plain")
        for nome, conteudo in anexos:
            msg.add_attachment(conteudo, maintype="application", subtype="octet-stream", filename=nome)
        (cfg.entrada / f"{len(list(cfg.entrada.iterdir())):03d}.eml").write_bytes(msg.as_bytes())
    return _receber
