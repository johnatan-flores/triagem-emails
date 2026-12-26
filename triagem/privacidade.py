"""Mascara CPF e cartão antes de qualquer texto ser gravado no banco."""

import re

_CPF = re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")
_CARTAO = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)")


def cpf_valido(texto: str) -> bool:
    n = [int(c) for c in texto if c.isdigit()]
    if len(n) != 11 or len(set(n)) == 1:
        return False
    for tamanho in (9, 10):
        soma = sum(d * p for d, p in zip(n, range(tamanho + 1, 1, -1), strict=False))
        if soma * 10 % 11 % 10 != n[tamanho]:
            return False
    return True


def cartao_valido(texto: str) -> bool:
    """Algoritmo de Luhn."""
    n = [int(c) for c in texto if c.isdigit()][::-1]
    if len(set(n)) == 1:
        return False
    return sum(d if i % 2 == 0 else sum(divmod(d * 2, 10)) for i, d in enumerate(n)) % 10 == 0


def mascarar(texto: str) -> str:
    def cartao(m: re.Match) -> str:
        if not cartao_valido(m[0]):
            return m[0]
        return "[cartão final " + re.sub(r"\D", "", m[0])[-4:] + "]"

    texto = _CARTAO.sub(cartao, texto)
    return _CPF.sub(lambda m: "[CPF removido]" if cpf_valido(m[0]) else m[0], texto)
