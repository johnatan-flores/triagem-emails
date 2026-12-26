import pytest

from triagem.classificador import classificar, extrair
from triagem.privacidade import mascarar


@pytest.mark.parametrize(("assunto", "corpo", "categoria"), [
    ("2ª via do boleto", "Preciso pagar hoje", "segunda_via"),
    ("Sistema travado", "Não consigo entrar", "suporte"),
    ("Cancelamento", "Quero o reembolso", "cancelamento"),
    ("ORÇAMENTO", "Qual o preço?", "orcamento"),
])
def test_reconhece_as_categorias(assunto, corpo, categoria):
    r = classificar(assunto, corpo)
    assert r.categoria == categoria
    assert not r.precisa_revisar
    assert r.motivos


@pytest.mark.parametrize(("assunto", "corpo"), [
    ("Dúvida", "Vocês abrem no sábado?"),
    ("", "Perdi o acesso"),
    ("Boleto com erro", "O boleto não abre. Vou cancelar."),
])
def test_na_duvida_pede_revisao(assunto, corpo):
    assert classificar(assunto, corpo).precisa_revisar


def test_prioridade():
    assert classificar("Orçamento urgente", "").prioridade == "alta"
    assert classificar("Orçamento", "").prioridade == "normal"


def test_termo_so_vale_como_palavra_inteira():
    assert classificar("Terror no cinema", "Filme de terroristas").categoria == "outros"


def test_extrai_dados():
    assert extrair("Pedido nº 48213, R$ 1.249,90 em 10/01/2027") == {
        "pedido": "48213", "valor": "R$ 1.249,90", "data": "10/01/2027"}
    assert extrair("R$ 1500,00")["valor"] == "R$ 1500,00"
    assert extrair("sem dados") == {}


def test_mascara_cpf_e_cartao_e_preserva_outros_numeros():
    texto = mascarar("CPF 529.982.247-25, cartão 4111 1111 1111 1111, pedido 12345678901")
    assert "529" not in texto and "4111 1111" not in texto
    assert "[cartão final 1111]" in texto
    assert "12345678901" in texto
