"""Classificação por regras: cada decisão mostra os termos que a causaram."""

import re
import unicodedata
from dataclasses import dataclass

CONFIANCA_MINIMA = 0.6

# termo (sem acento, expressão regular) -> peso
REGRAS: dict[str, dict[str, int]] = {
    "segunda_via": {r"2a via|segunda via": 4, r"boletos?": 3, r"faturas?": 2, r"codigo de barras": 3,
                    r"nota fiscal": 3, r"vencimento|vence": 1},
    "suporte": {r"erros?": 2, r"nao (funciona|abre|carrega|consigo)": 3, r"travad[oa]|travando": 3,
                r"defeito": 3, r"parou de funcionar": 4, r"fora do ar": 4, r"senha": 2, r"acess(o|ar)": 1},
    "cancelamento": {r"cancel(ar|amento|em)": 4, r"reembolso|estorno": 3, r"desist(ir|i|encia)": 3,
                     r"devolu(cao|coes)|devolver": 3},
    "orcamento": {r"orcamentos?": 4, r"cotac(ao|oes)": 4, r"proposta": 3, r"precos?": 2, r"contratar": 2,
                  r"quanto custa": 3},
}
URGENCIA = re.compile(r"\b(urgente|urgencia|imediat[oa]|procon|fora do ar|parou de funcionar)\b")
ROTULOS = {"segunda_via": "Segunda via", "suporte": "Suporte", "cancelamento": "Cancelamento",
           "orcamento": "Orçamento", "outros": "Outros"}


@dataclass
class Classificacao:
    categoria: str
    confianca: float
    motivos: list[str]
    prioridade: str

    @property
    def precisa_revisar(self) -> bool:
        return self.confianca < CONFIANCA_MINIMA


def normalizar(texto: str) -> str:
    texto = texto.replace("ª", "a").replace("º", "o")
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", sem_acento.lower())


def classificar(assunto: str, corpo: str) -> Classificacao:
    assunto, corpo = normalizar(assunto), normalizar(corpo)
    pontos: dict[str, int] = {}
    motivos: dict[str, list[str]] = {}
    for categoria, termos in REGRAS.items():
        for termo, peso in termos.items():
            padrao = re.compile(rf"\b(?:{termo})\b")
            no_assunto, no_corpo = padrao.search(assunto), padrao.search(corpo)
            if achado := no_assunto or no_corpo:
                pontos[categoria] = pontos.get(categoria, 0) + peso * (2 if no_assunto else 1)
                motivos.setdefault(categoria, []).append(achado[0])

    urgente = bool(URGENCIA.search(f"{assunto} {corpo}"))
    if not pontos:
        return Classificacao("outros", 0.0, [], "alta" if urgente else "normal")

    vencedora = max(pontos, key=pontos.__getitem__)
    # Domínio sobre as outras categorias, reduzido quando há pouca evidência no total.
    confianca = pontos[vencedora] / sum(pontos.values()) * min(1, pontos[vencedora] / 4)
    alta = urgente or vencedora == "cancelamento"
    return Classificacao(vencedora, round(confianca, 2), motivos[vencedora], "alta" if alta else "normal")


def extrair(texto: str) -> dict[str, str]:
    """Dados úteis para o atendimento."""
    dados = {}
    if m := re.search(r"\b(?:pedido|contrato)\s*(?:n[º°o.]*\s*)?[:#]?\s*#?(\d{4,12})\b", texto, re.I):
        dados["pedido"] = m[1]
    if m := re.search(r"R\$\s*(\d{1,3}(?:\.\d{3})+(?:,\d{2})?|\d+(?:,\d{2})?)", texto):
        dados["valor"] = f"R$ {m[1]}"
    if m := re.search(r"\b(\d{2}/\d{2}/\d{4})\b", texto):
        dados["data"] = m[1]
    return dados
