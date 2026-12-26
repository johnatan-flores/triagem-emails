"""Caixa de entrada fictícia. Pessoas, pedidos e endereços são inventados (domínio example.com)."""

from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

# minutos atrás, id, nome, usuário, assunto, corpo, extras
_CAIXA = [
    (300, "a1", "Marina Alves", "marina", "Segunda via do boleto",
     "Bom dia,\n\nPreciso da segunda via do boleto do pedido 48213, no valor de R$ 1.249,90, "
     "com vencimento em 10/01/2027.\nMeu CPF é 529.982.247-25.\n\nObrigada!", {}),
    (280, "a2", "Rafael Nunes", "rafael", "Sistema fora do ar - URGENTE",
     "O sistema parou de funcionar e aparece um erro na tela de acesso. A equipe inteira está parada.",
     {"anexos": [("erro.png", b"\x89PNG imagem ficticia")]}),
    (250, "a3", "Célia Prado", "celia", "Quero cancelar minha compra",
     "Gostaria de cancelar o pedido #51877 e receber o reembolso.", {}),
    (200, "a4", "Otávio Lima", "otavio", "Orçamento para 40 licenças",
     "Podem enviar uma proposta com preço para 40 licenças?",
     {"anexos": [("requisitos.pdf", b"%PDF-1.4 ficticio"), ("planilha.exe", b"MZ ficticio")]}),
    (150, "a5", "Bia Torres", "bia", "Dúvida", "Oi, vocês atendem aos sábados?", {}),
    (120, "a6", "Igor Matos", "igor", "Boleto com erro",
     "O boleto não abre, aparece erro. Se não resolver, vou cancelar.", {}),
    (90, "a7", "Resposta automática", "ferias", "Ausência temporária",
     "Estou de férias e retorno na próxima semana.", {"Auto-Submitted": "auto-replied"}),
    (30, "a8", "Marina Alves", "marina", "Re: Segunda via do boleto",
     "Esqueci de avisar: o endereço de cobrança mudou.\n\nEm sex., Marina escreveu:\n> Preciso da segunda via",
     {"In-Reply-To": "<a1@example.com>"}),
]


def gerar(pasta: Path) -> int:
    pasta.mkdir(parents=True, exist_ok=True)
    agora = datetime.now(UTC)
    for minutos, ident, nome, usuario, assunto, corpo, extras in _CAIXA:
        msg = EmailMessage()
        msg["From"], msg["To"] = f'"{nome}" <{usuario}@example.com>', "atendimento@example.com"
        msg["Subject"], msg["Message-ID"] = assunto, f"<{ident}@example.com>"
        msg["Date"] = agora - timedelta(minutes=minutos)
        msg.set_content(corpo)
        for chave, valor in extras.items():
            if chave == "anexos":
                for arquivo, conteudo in valor:
                    msg.add_attachment(conteudo, maintype="application", subtype="octet-stream", filename=arquivo)
            else:
                msg[chave] = valor
        (pasta / f"{ident}.eml").write_bytes(msg.as_bytes())
    return len(_CAIXA)
