"""Banco SQLite."""

import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS chamados (
  id INTEGER PRIMARY KEY, protocolo TEXT UNIQUE, remetente TEXT NOT NULL, nome TEXT NOT NULL,
  assunto TEXT NOT NULL, categoria TEXT NOT NULL, confianca REAL NOT NULL, motivos TEXT NOT NULL,
  dados TEXT NOT NULL, prioridade TEXT NOT NULL,
  situacao TEXT NOT NULL CHECK (situacao IN ('revisar','aguardando','respondido','encerrado')),
  criado_em TEXT NOT NULL, prazo TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS mensagens (
  id INTEGER PRIMARY KEY, chave TEXT NOT NULL UNIQUE, message_id TEXT NOT NULL,
  chamado_id INTEGER REFERENCES chamados(id), remetente TEXT NOT NULL, assunto TEXT NOT NULL,
  corpo TEXT NOT NULL, automatica INTEGER NOT NULL, recebida_em TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_mensagens_message_id ON mensagens(message_id);
CREATE TABLE IF NOT EXISTS anexos (
  id INTEGER PRIMARY KEY, mensagem_id INTEGER NOT NULL REFERENCES mensagens(id),
  nome TEXT NOT NULL, arquivo TEXT, recusa TEXT);
CREATE TABLE IF NOT EXISTS respostas (
  id INTEGER PRIMARY KEY, chamado_id INTEGER NOT NULL REFERENCES chamados(id),
  em_resposta_a TEXT NOT NULL, corpo TEXT NOT NULL, message_id TEXT,
  situacao TEXT NOT NULL CHECK (situacao IN ('pendente','enviando','enviada','descartada')));
CREATE TABLE IF NOT EXISTS eventos (
  id INTEGER PRIMARY KEY, chamado_id INTEGER NOT NULL REFERENCES chamados(id),
  quando TEXT NOT NULL, texto TEXT NOT NULL);
"""


def agora() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@contextmanager
def conectar(caminho: Path):
    """Abre o banco e fecha no fim. Cada gravação usa `with con:` como transação."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(caminho, timeout=10)
    try:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        con.executescript(ESQUEMA)
        yield con
    finally:
        con.close()


def registrar(con: sqlite3.Connection, chamado_id: int, texto: str) -> None:
    con.execute("INSERT INTO eventos (chamado_id, quando, texto) VALUES (?,?,?)", (chamado_id, agora(), texto))
