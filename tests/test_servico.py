import pytest

from triagem import correio, demo
from triagem.banco import conectar
from triagem.leitura import nome_seguro
from triagem.servico import AcaoInvalida, aprovar, descartar, processar, reclassificar


def linhas(cfg, sql):
    with conectar(cfg.banco) as con:
        return [dict(r) for r in con.execute(sql)]


def test_abre_chamado_com_rascunho_sem_enviar_nada(cfg, receber):
    receber("1", "Segunda via do boleto", "Pedido 48213. CPF 529.982.247-25")
    assert processar(cfg).novos == 1
    [c] = linhas(cfg, "SELECT * FROM chamados")
    assert (c["categoria"], c["situacao"], c["protocolo"]) == ("segunda_via", "aguardando", "2026-00001")
    [r] = linhas(cfg, "SELECT * FROM respostas")
    assert r["situacao"] == "pendente" and "48213" in r["corpo"] and "Olá, Ana!" in r["corpo"]
    assert not cfg.saida.exists()
    assert b"529.982.247-25" not in cfg.banco.read_bytes()


def test_rodar_de_novo_nao_duplica(cfg, receber):
    receber("1")
    processar(cfg)
    r = processar(cfg)
    assert (r.novos, r.repetidas) == (0, 1)


def test_message_id_repetido_com_outro_conteudo_nao_e_descartado(cfg, receber):
    receber("1", corpo="primeira")
    receber("1", corpo="segunda", de="outro@example.com")
    assert processar(cfg).novos == 2


def test_resposta_do_cliente_continua_o_chamado(cfg, receber):
    receber("1", "Orçamento")
    receber("2", "Re: Orçamento", "Mais um detalhe", In_Reply_To="<1@example.com>")
    r = processar(cfg)
    assert (r.novos, r.continuacoes) == (1, 1)
    assert linhas(cfg, "SELECT situacao FROM chamados") == [{"situacao": "revisar"}]
    assert linhas(cfg, "SELECT situacao FROM respostas") == [{"situacao": "descartada"}]


def test_outra_pessoa_nao_entra_no_chamado(cfg, receber):
    receber("1", "Orçamento")
    receber("2", "Re: Orçamento", de="intruso@example.com", In_Reply_To="<1@example.com>")
    assert processar(cfg).novos == 2


@pytest.mark.parametrize("extra", [
    {"Auto_Submitted": "auto-replied"}, {"Precedence": "bulk"}, {"de": "no-reply@example.com"}])
def test_mensagem_automatica_nao_gera_resposta(cfg, receber, extra):
    receber("1", "Orçamento", **extra)
    assert processar(cfg).automaticas == 1
    assert linhas(cfg, "SELECT * FROM respostas") == []


def test_mensagem_com_problema_nao_para_as_outras(cfg, receber):
    (cfg.entrada / "000.eml").write_bytes(b"Subject: sem remetente\n\noi")
    receber("1")
    r = processar(cfg)
    assert r.novos == 1 and len(r.falhas) == 1


def test_anexos(cfg, receber):
    receber("1", anexos=[("../../fora.pdf", b"ok"), ("virus.exe", b"MZ")])
    processar(cfg)
    bom, ruim = linhas(cfg, "SELECT * FROM anexos ORDER BY id")
    assert (cfg.anexos / bom["arquivo"]).read_bytes() == b"ok"
    assert not (cfg.dados.parent / "fora.pdf").exists()
    assert ruim["arquivo"] is None and "não aceito" in ruim["recusa"]


def test_nome_longo_mantem_extensao():
    nome = nome_seguro("a" * 300 + ".pdf")
    assert len(nome) == 100 and nome.endswith(".pdf")


def test_email_so_em_html(cfg, receber):
    receber("1", corpo="<style>p{}</style><p>Quero um <b>orçamento</b></p><script>x()</script>", html=True)
    processar(cfg)
    assert linhas(cfg, "SELECT corpo FROM mensagens") == [{"corpo": "Quero um orçamento"}]


def test_aprovar_envia_uma_unica_vez(cfg, receber):
    receber("1", "Orçamento")
    processar(cfg)
    with conectar(cfg.banco) as con:
        aprovar(cfg, con, 1, "Texto revisado")
        with pytest.raises(AcaoInvalida):
            aprovar(cfg, con, 1, "De novo")
    [arquivo] = cfg.saida.iterdir()
    conteudo = arquivo.read_text()
    assert "Texto revisado" in conteudo and "In-Reply-To: <1@example.com>" in conteudo
    assert linhas(cfg, "SELECT situacao FROM chamados") == [{"situacao": "respondido"}]


def test_falha_no_envio_volta_para_a_fila(cfg, receber, monkeypatch):
    receber("1", "Orçamento")
    processar(cfg)

    def falhar(*_):
        raise OSError("sem rede")
    monkeypatch.setattr(correio, "enviar", falhar)
    with conectar(cfg.banco) as con, pytest.raises(AcaoInvalida):
        aprovar(cfg, con, 1, "Texto")
    assert linhas(cfg, "SELECT situacao FROM respostas") == [{"situacao": "pendente"}]


def test_envio_incerto_nao_e_repetido(cfg, receber, monkeypatch):
    receber("1", "Orçamento")
    processar(cfg)

    def cair(*_):
        raise correio.EnvioIncerto("caiu")
    monkeypatch.setattr(correio, "enviar", cair)
    with conectar(cfg.banco) as con:
        with pytest.raises(AcaoInvalida):
            aprovar(cfg, con, 1, "Texto")
        with pytest.raises(AcaoInvalida):
            reclassificar(con, 1, "suporte")
    assert linhas(cfg, "SELECT situacao FROM respostas") == [{"situacao": "enviando"}]


def test_descartar_encerra(cfg, receber):
    receber("1", "Orçamento")
    processar(cfg)
    with conectar(cfg.banco) as con:
        descartar(con, 1)
    assert linhas(cfg, "SELECT situacao FROM chamados") == [{"situacao": "encerrado"}]
    assert not cfg.saida.exists()


def test_demonstracao(cfg):
    demo.gerar(cfg.entrada)
    r = processar(cfg)
    assert (r.novos, r.continuacoes, r.automaticas, r.falhas) == (6, 1, 1, [])
