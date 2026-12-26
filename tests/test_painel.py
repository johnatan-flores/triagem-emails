import re

import pytest
from fastapi.testclient import TestClient

from triagem.painel import criar_app
from triagem.servico import processar

LOGIN = ("admin", "senha-de-teste")


@pytest.fixture
def web(cfg, receber):
    receber("1", "Orçamento <script>alert(1)</script>")
    receber("2", "Dúvida", de="bia@example.com")
    processar(cfg)
    return TestClient(criar_app(cfg), follow_redirects=False)


def token(web):
    return re.search(r'name="csrf" value="([^"]+)"', web.get("/chamados/1", auth=LOGIN).text)[1]


def test_exige_login(web):
    assert web.get("/").status_code == 401
    assert web.get("/", auth=("admin", "errada")).status_code == 401
    assert web.get("/", auth=LOGIN).status_code == 200


def test_sem_token_nao_aprova(web, cfg):
    r = web.post("/chamados/1/respostas/1/aprovar", data={"corpo": "x"}, auth=LOGIN)
    assert r.status_code == 403
    assert not cfg.saida.exists()


def test_conteudo_do_email_nao_vira_html(web):
    assert "<script>" not in web.get("/", auth=LOGIN).text
    assert "<script>" not in web.get("/chamados/1", auth=LOGIN).text


def test_aprova_e_recusa_segundo_clique(web, cfg):
    dados = {"corpo": "Texto final", "csrf": token(web)}
    url = "/chamados/1/respostas/1/aprovar"
    assert web.post(url, data=dados, auth=LOGIN).status_code == 303
    assert web.post(url, data=dados, auth=LOGIN).status_code == 409
    assert len(list(cfg.saida.iterdir())) == 1


def test_revisao_define_categoria_e_gera_rascunho(web):
    r = web.post("/chamados/2/categoria", data={"categoria": "suporte", "csrf": token(web)}, auth=LOGIN)
    assert r.status_code == 303
    assert "Resposta sugerida" in web.get("/chamados/2", auth=LOGIN).text


def test_resposta_de_outro_chamado_nao_e_aceita(web):
    r = web.post("/chamados/2/respostas/1/aprovar", data={"corpo": "x", "csrf": token(web)}, auth=LOGIN)
    assert r.status_code == 404


def test_painel_exige_senha_configurada(cfg):
    from dataclasses import replace
    with pytest.raises(ValueError):
        criar_app(replace(cfg, painel_senha=""))
