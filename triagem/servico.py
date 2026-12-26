"""Regras do processo: da mensagem recebida à resposta aprovada."""

import json
import logging
import sqlite3
import uuid
from dataclasses import dataclass, field
from datetime import timedelta
from email.message import EmailMessage

from . import correio
from .banco import conectar, registrar
from .classificador import classificar, extrair
from .config import Config
from .leitura import Mensagem, ler, sem_citacao
from .privacidade import mascarar
from .respostas import rascunho

log = logging.getLogger("triagem")
PRAZO_HORAS = {"alta": 4, "normal": 24}


class AcaoInvalida(Exception):
    """A ação não vale mais para a situação atual da resposta."""


@dataclass
class Resumo:
    novos: int = 0
    continuacoes: int = 0
    automaticas: int = 0
    repetidas: int = 0
    falhas: list[str] = field(default_factory=list)


def processar(cfg: Config) -> Resumo:
    resumo = Resumo()
    with conectar(cfg.banco) as con, correio.abrir_entrada(cfg) as itens:
        for origem, bruto, marcar_lida in itens:
            try:
                resultado = _tratar(cfg, con, ler(bruto))
            except Exception as erro:  # uma mensagem com problema não pode parar as outras
                log.exception("Falha ao tratar %s", origem)
                resumo.falhas.append(f"{origem}: {erro}")
                continue
            setattr(resumo, resultado, getattr(resumo, resultado) + 1)
            marcar_lida()
    return resumo


def _tratar(cfg: Config, con: sqlite3.Connection, msg: Mensagem) -> str:
    if con.execute("SELECT 1 FROM mensagens WHERE chave = ?", (msg.chave,)).fetchone():
        return "repetidas"
    assunto, corpo = mascarar(msg.assunto), mascarar(msg.corpo)
    with con:  # tudo ou nada
        if msg.automatica:
            _gravar_mensagem(cfg, con, msg, None, assunto, corpo)
            return "automaticas"
        if chamado_id := _chamado_da_conversa(con, msg):
            _gravar_mensagem(cfg, con, msg, chamado_id, assunto, corpo)
            con.execute("UPDATE chamados SET situacao = 'revisar' WHERE id = ?", (chamado_id,))
            # O rascunho antigo não considera a mensagem nova.
            con.execute("UPDATE respostas SET situacao = 'descartada' WHERE chamado_id = ? "
                        "AND situacao = 'pendente'", (chamado_id,))
            registrar(con, chamado_id, "Cliente enviou nova mensagem")
            return "continuacoes"
        _abrir_chamado(cfg, con, msg, assunto, corpo)
        return "novos"


def _chamado_da_conversa(con: sqlite3.Connection, msg: Mensagem) -> int | None:
    """Exige o mesmo remetente: sem isso, qualquer pessoa entraria no chamado de outra."""
    for ref in msg.referencias:
        linha = con.execute(
            "SELECT c.id FROM chamados c WHERE c.remetente = ? AND ("
            " EXISTS (SELECT 1 FROM mensagens m WHERE m.chamado_id = c.id AND m.message_id = ?) OR"
            " EXISTS (SELECT 1 FROM respostas r WHERE r.chamado_id = c.id AND r.message_id = ?))",
            (msg.remetente, ref, ref)).fetchone()
        if linha:
            return linha["id"]
    return None


def _abrir_chamado(cfg, con, msg: Mensagem, assunto: str, corpo: str) -> None:
    texto = sem_citacao(corpo)
    c = classificar(assunto, texto)
    dados = extrair(f"{assunto}\n{texto}")
    prazo = msg.recebida_em + timedelta(hours=PRAZO_HORAS[c.prioridade])
    chamado_id = con.execute(
        "INSERT INTO chamados (remetente, nome, assunto, categoria, confianca, motivos, dados, prioridade,"
        " situacao, criado_em, prazo) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (msg.remetente, msg.nome, assunto, c.categoria, c.confianca, json.dumps(c.motivos),
         json.dumps(dados), c.prioridade, "revisar" if c.precisa_revisar else "aguardando",
         msg.recebida_em.isoformat(timespec="seconds"), prazo.isoformat(timespec="seconds"))).lastrowid
    protocolo = f"{msg.recebida_em:%Y}-{chamado_id:05d}"
    con.execute("UPDATE chamados SET protocolo = ? WHERE id = ?", (protocolo, chamado_id))
    _gravar_mensagem(cfg, con, msg, chamado_id, assunto, corpo)
    registrar(con, chamado_id, f"Chamado aberto (confiança {c.confianca:.0%})")
    if not c.precisa_revisar and (texto_resposta := rascunho(c.categoria, msg.nome, protocolo, dados)):
        _novo_rascunho(con, chamado_id, msg.message_id, texto_resposta)


def _novo_rascunho(con, chamado_id: int, em_resposta_a: str, corpo: str) -> None:
    con.execute("INSERT INTO respostas (chamado_id, em_resposta_a, corpo, situacao) VALUES (?,?,?,'pendente')",
                (chamado_id, em_resposta_a, corpo))


def _gravar_mensagem(cfg, con, msg: Mensagem, chamado_id, assunto: str, corpo: str) -> None:
    mensagem_id = con.execute(
        "INSERT INTO mensagens (chave, message_id, chamado_id, remetente, assunto, corpo, automatica, recebida_em)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (msg.chave, msg.message_id, chamado_id, msg.remetente, assunto, corpo, msg.automatica,
         msg.recebida_em.isoformat(timespec="seconds"))).lastrowid
    if msg.automatica:
        return
    for i, anexo in enumerate(msg.anexos, 1):
        arquivo = None
        if anexo.recusa is None:
            arquivo = f"{msg.chave[:16]}-{i}-{anexo.nome}"
            cfg.anexos.mkdir(parents=True, exist_ok=True)
            (cfg.anexos / arquivo).write_bytes(anexo.conteudo)
        con.execute("INSERT INTO anexos (mensagem_id, nome, arquivo, recusa) VALUES (?,?,?,?)",
                    (mensagem_id, anexo.nome, arquivo, anexo.recusa))


# ------------------------------------------------------------ decisões da pessoa que revisa

def reclassificar(con: sqlite3.Connection, chamado_id: int, categoria: str) -> None:
    """A pessoa escolhe a categoria e recebe um rascunho novo para revisar."""
    with con:
        c = con.execute("SELECT * FROM chamados WHERE id = ?", (chamado_id,)).fetchone()
        if c is None:
            raise AcaoInvalida("Chamado não encontrado.")
        if con.execute("SELECT 1 FROM respostas WHERE chamado_id = ? AND situacao = 'enviando'",
                       (chamado_id,)).fetchone():
            raise AcaoInvalida("Há um envio em andamento neste chamado.")
        con.execute("UPDATE respostas SET situacao = 'descartada' WHERE chamado_id = ? AND situacao = 'pendente'",
                    (chamado_id,))
        con.execute("UPDATE chamados SET categoria = ?, situacao = 'aguardando' WHERE id = ?",
                    (categoria, chamado_id))
        ultima = con.execute("SELECT message_id FROM mensagens WHERE chamado_id = ? ORDER BY id DESC",
                             (chamado_id,)).fetchone()
        texto = rascunho(categoria, c["nome"], c["protocolo"], json.loads(c["dados"]))
        # Sem modelo pronto, a pessoa recebe um rascunho mínimo para escrever.
        _novo_rascunho(con, chamado_id, ultima["message_id"],
                       texto or f"Olá!\n\n\n\nProtocolo: {c['protocolo']}\n\nAtendimento")
        registrar(con, chamado_id, f"Categoria definida por uma pessoa: {categoria}")


def descartar(con: sqlite3.Connection, resposta_id: int) -> None:
    with con:
        r = _reservar(con, resposta_id, "descartada")
        con.execute("UPDATE chamados SET situacao = 'encerrado' WHERE id = ?", (r["chamado_id"],))
        registrar(con, r["chamado_id"], "Encerrado sem resposta")


def aprovar(cfg: Config, con: sqlite3.Connection, resposta_id: int, corpo: str) -> None:
    corpo = corpo.replace("\r\n", "\n").strip()
    if not corpo:
        raise AcaoInvalida("A resposta está vazia.")

    # 1. Reserva a resposta e confirma no banco antes de enviar. Dois cliques não enviam duas vezes.
    message_id = f"<{uuid.uuid4().hex}@triagem.local>"
    with con:
        r = _reservar(con, resposta_id, "enviando")
        con.execute("UPDATE respostas SET corpo = ?, message_id = ? WHERE id = ?", (corpo, message_id, resposta_id))
        registrar(con, r["chamado_id"], "Resposta aprovada por uma pessoa")

    msg = EmailMessage()
    msg["From"], msg["To"] = cfg.remetente, r["remetente"]
    assunto = r["assunto"]
    msg["Subject"] = assunto if assunto.lower().startswith("re:") else f"Re: {assunto}"
    msg["Message-ID"] = message_id
    msg["Auto-Submitted"] = "auto-replied"  # outros robôs sabem que não devem responder
    if r["em_resposta_a"]:
        msg["In-Reply-To"] = msg["References"] = r["em_resposta_a"]
    msg.set_content(corpo)

    # 2. Envia. Na dúvida se saiu, fica em "enviando" para conferência, sem reenviar sozinho.
    try:
        correio.enviar(cfg, msg)
    except correio.EnvioIncerto as erro:
        with con:
            registrar(con, r["chamado_id"], "Envio não confirmado: confira a caixa de saída")
        raise AcaoInvalida("O servidor não confirmou o envio. Confira a caixa antes de responder de novo.") from erro
    except Exception as erro:
        log.exception("Falha no envio da resposta %s", resposta_id)
        with con:
            con.execute("UPDATE respostas SET situacao = 'pendente', message_id = NULL WHERE id = ?", (resposta_id,))
            registrar(con, r["chamado_id"], "Falha no envio; a resposta voltou para a fila")
        raise AcaoInvalida("Não foi possível enviar. A resposta voltou para a fila.") from erro

    with con:
        con.execute("UPDATE respostas SET situacao = 'enviada' WHERE id = ?", (resposta_id,))
        # Se o cliente escreveu durante o envio, o chamado já voltou para "revisar" e continua lá.
        con.execute("UPDATE chamados SET situacao = 'respondido' WHERE id = ? AND situacao = 'aguardando'",
                    (r["chamado_id"],))
        registrar(con, r["chamado_id"], "Resposta enviada")


def _reservar(con: sqlite3.Connection, resposta_id: int, nova: str) -> sqlite3.Row:
    mudou = con.execute("UPDATE respostas SET situacao = ? WHERE id = ? AND situacao = 'pendente'",
                        (nova, resposta_id)).rowcount
    if not mudou:
        raise AcaoInvalida("Esta resposta já foi tratada ou não existe.")
    return con.execute("SELECT r.*, c.remetente, c.assunto FROM respostas r JOIN chamados c ON c.id = r.chamado_id"
                       " WHERE r.id = ?", (resposta_id,)).fetchone()
