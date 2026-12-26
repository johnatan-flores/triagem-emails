"""Configuração lida do ambiente ou do .env, nunca do código."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


class ConfiguracaoInvalida(Exception):
    """Falta uma variável obrigatória ou o valor não é aceito."""


@dataclass(frozen=True)
class Config:
    dados: Path = Path("dados")
    modo: str = "pasta"
    remetente: str = "atendimento@example.com"
    painel_usuario: str = "admin"
    painel_senha: str = field(default="", repr=False)
    imap_host: str = ""
    imap_usuario: str = ""
    imap_senha: str = field(default="", repr=False)
    smtp_host: str = ""
    smtp_porta: int = 587
    smtp_usuario: str = ""
    smtp_senha: str = field(default="", repr=False)

    @property
    def banco(self) -> Path:
        return self.dados / "triagem.db"

    @property
    def entrada(self) -> Path:
        return self.dados / "entrada"

    @property
    def saida(self) -> Path:
        return self.dados / "saida"

    @property
    def anexos(self) -> Path:
        return self.dados / "anexos"


def carregar() -> Config:
    load_dotenv(Path(".env"))
    env = os.environ.get
    modo = env("MODO", "pasta").strip().lower()
    if modo not in {"pasta", "servidor"}:
        raise ConfiguracaoInvalida(f"MODO deve ser 'pasta' ou 'servidor' (valor atual: {modo!r}).")
    if modo == "servidor":
        exigidas = ["IMAP_HOST", "IMAP_USUARIO", "IMAP_SENHA",
                    "SMTP_HOST", "SMTP_USUARIO", "SMTP_SENHA", "REMETENTE"]
        faltando = [nome for nome in exigidas if not env(nome, "").strip()]
        if faltando:
            raise ConfiguracaoInvalida(f"MODO=servidor exige: {', '.join(faltando)}.")
    try:
        porta = int(env("SMTP_PORTA") or 587)
    except ValueError as erro:
        raise ConfiguracaoInvalida("SMTP_PORTA deve ser um número.") from erro
    return Config(
        dados=Path(env("PASTA_DADOS") or "dados"), modo=modo,
        remetente=env("REMETENTE") or "atendimento@example.com",
        painel_usuario=env("PAINEL_USUARIO") or "admin", painel_senha=env("PAINEL_SENHA", ""),
        imap_host=env("IMAP_HOST", ""), imap_usuario=env("IMAP_USUARIO", ""), imap_senha=env("IMAP_SENHA", ""),
        smtp_host=env("SMTP_HOST", ""), smtp_porta=porta,
        smtp_usuario=env("SMTP_USUARIO", ""), smtp_senha=env("SMTP_SENHA", ""),
    )
