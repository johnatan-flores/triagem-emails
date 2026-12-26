"""Rascunhos de resposta. Nada daqui é enviado sem aprovação no painel."""

_TEXTOS = {
    "segunda_via": "Recebemos seu pedido de segunda via{pedido}.{falta} Nossa equipe financeira vai conferir "
                   "os dados e responder neste mesmo e-mail.",
    "suporte": "Sentimos pelo transtorno. Sua solicitação{pedido} já está com a equipe de suporte. Se puder, "
               "responda com um print da tela e o horário em que o problema aconteceu.",
    "cancelamento": "Recebemos sua solicitação de cancelamento{pedido}.{falta} Ela ainda não foi concluída: "
                    "uma pessoa da equipe vai analisar o caso e confirmar os próximos passos.",
    "orcamento": "Obrigado pelo interesse. Para preparar a proposta, responda com a quantidade desejada, "
                 "a cidade e o prazo que você tem em mente.",
}


def rascunho(categoria: str, nome: str, protocolo: str, dados: dict[str, str]) -> str | None:
    texto = _TEXTOS.get(categoria)
    if texto is None:
        return None
    primeiro = nome.split()[0] if nome and "@" not in nome else ""
    pedido = f" referente ao pedido {dados['pedido']}" if "pedido" in dados else ""
    falta = "" if pedido else " Para agilizar, responda com o número do pedido."
    return (f"Olá{', ' + primeiro if primeiro else ''}!\n\n{texto.format(pedido=pedido, falta=falta)}\n\n"
            f"Protocolo: {protocolo}\n\nAtendimento")
