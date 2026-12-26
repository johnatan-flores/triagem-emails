"""Painel de revisão."""

import hmac
import json
import secrets
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import servico
from .banco import conectar
from .classificador import ROTULOS
from .config import Config

PASTA = Path(__file__).parent
SITUACOES = {"revisar": "Revisar", "aguardando": "Aguardando aprovação",
             "respondido": "Respondido", "encerrado": "Encerrado"}


def _data(iso: str) -> str:
    return datetime.fromisoformat(iso).astimezone(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m/%Y %H:%M")


def criar_app(cfg: Config) -> FastAPI:
    if not cfg.painel_senha:
        raise ValueError("O painel exige uma senha.")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.mount("/static", StaticFiles(directory=PASTA / "static"), name="static")
    telas = Jinja2Templates(directory=PASTA / "templates")
    telas.env.filters["data"] = _data
    telas.env.globals.update(rotulos=ROTULOS, situacoes=SITUACOES)
    basic = HTTPBasic()
    # O navegador reenvia a senha sozinho. O token impede que outro site use isso para aprovar respostas.
    token = secrets.token_urlsafe(32)

    def autenticar(cred: Annotated[HTTPBasicCredentials, Depends(basic)]):
        usuario = hmac.compare_digest(cred.username.encode(), cfg.painel_usuario.encode())
        senha = hmac.compare_digest(cred.password.encode(), cfg.painel_senha.encode())
        if not (usuario and senha):
            raise HTTPException(401, "Usuário ou senha inválidos.", {"WWW-Authenticate": "Basic"})

    def conferir_token(csrf: Annotated[str, Form()] = ""):
        if not hmac.compare_digest(csrf.encode(), token.encode()):
            raise HTTPException(403, "Formulário expirado. Recarregue a página.")

    logado = [Depends(autenticar)]
    formulario = [Depends(autenticar), Depends(conferir_token)]

    def detalhe(request: Request, chamado_id: int, erro: str = "", codigo: int = 200):
        with conectar(cfg.banco) as con:
            c = con.execute("SELECT * FROM chamados WHERE id = ?", (chamado_id,)).fetchone()
            if c is None:
                raise HTTPException(404, "Chamado não encontrado.")
            busca = "SELECT * FROM {} WHERE chamado_id = ? ORDER BY id"
            mensagens = con.execute(busca.format("mensagens"), (chamado_id,)).fetchall()
            respostas = con.execute(busca.format("respostas"), (chamado_id,)).fetchall()
            eventos = con.execute(busca.format("eventos"), (chamado_id,)).fetchall()
            anexos = con.execute("SELECT a.* FROM anexos a JOIN mensagens m ON m.id = a.mensagem_id"
                                 " WHERE m.chamado_id = ? ORDER BY a.id", (chamado_id,)).fetchall()
        return telas.TemplateResponse(request, "chamado.html", {
            "c": c, "mensagens": mensagens, "respostas": respostas, "eventos": eventos, "anexos": anexos,
            "motivos": json.loads(c["motivos"]), "dados": json.loads(c["dados"]), "csrf": token, "erro": erro,
        }, status_code=codigo)

    @app.get("/", response_class=HTMLResponse, dependencies=logado)
    def inicio(request: Request, situacao: str = ""):
        with conectar(cfg.banco) as con:
            totais = dict(con.execute("SELECT situacao, COUNT(*) FROM chamados GROUP BY situacao").fetchall())
            chamados = con.execute(
                "SELECT * FROM chamados WHERE ? = '' OR situacao = ? ORDER BY situacao IN ('respondido','encerrado'),"
                " prioridade = 'normal', prazo", (situacao, situacao)).fetchall()
        return telas.TemplateResponse(request, "inicio.html", {
            "chamados": chamados, "totais": totais, "filtro": situacao,
            "agora": datetime.now(UTC).isoformat(timespec="seconds")})

    @app.get("/chamados/{chamado_id}", response_class=HTMLResponse, dependencies=logado)
    def ver(request: Request, chamado_id: int):
        return detalhe(request, chamado_id)

    def executar(request: Request, chamado_id: int, acao):
        try:
            with conectar(cfg.banco) as con:
                acao(con)
        except servico.AcaoInvalida as erro:
            return detalhe(request, chamado_id, str(erro), 409)
        return RedirectResponse(f"/chamados/{chamado_id}", 303)

    def conferir_dono(con, chamado_id: int, resposta_id: int):
        if not con.execute("SELECT 1 FROM respostas WHERE id = ? AND chamado_id = ?",
                           (resposta_id, chamado_id)).fetchone():
            raise HTTPException(404, "Resposta não encontrada.")

    @app.post("/chamados/{chamado_id}/categoria", dependencies=formulario)
    def categoria(request: Request, chamado_id: int, categoria: Annotated[str, Form()]):
        if categoria not in ROTULOS:
            raise HTTPException(422, "Categoria desconhecida.")
        return executar(request, chamado_id, lambda con: servico.reclassificar(con, chamado_id, categoria))

    @app.post("/chamados/{chamado_id}/respostas/{resposta_id}/aprovar", dependencies=formulario)
    def aprovar(request: Request, chamado_id: int, resposta_id: int, corpo: Annotated[str, Form()] = ""):
        def acao(con):
            conferir_dono(con, chamado_id, resposta_id)
            servico.aprovar(cfg, con, resposta_id, corpo)
        return executar(request, chamado_id, acao)

    @app.post("/chamados/{chamado_id}/respostas/{resposta_id}/descartar", dependencies=formulario)
    def descartar(request: Request, chamado_id: int, resposta_id: int):
        def acao(con):
            conferir_dono(con, chamado_id, resposta_id)
            servico.descartar(con, resposta_id)
        return executar(request, chamado_id, acao)

    return app
