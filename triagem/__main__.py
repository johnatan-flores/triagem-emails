"""Linha de comando: python -m triagem {demo,processar,painel}."""

import argparse
import logging
import secrets
import sys
from dataclasses import replace

from . import demo
from .config import ConfiguracaoInvalida, carregar
from .servico import processar


def _processar(cfg) -> int:
    r = processar(cfg)
    print(f"Chamados novos: {r.novos} | continuações: {r.continuacoes} | "
          f"automáticas ignoradas: {r.automaticas} | já tratadas: {r.repetidas} | falhas: {len(r.falhas)}")
    for falha in r.falhas:
        print(f"  - {falha}", file=sys.stderr)
    return 1 if r.falhas else 0


def _painel(cfg, porta: int) -> int:
    import uvicorn

    from .painel import criar_app
    if not cfg.painel_senha:
        cfg = replace(cfg, painel_senha=secrets.token_urlsafe(9))
        print(f"Senha temporária do painel: {cfg.painel_senha}")
    print(f"Painel em http://127.0.0.1:{porta} (usuário: {cfg.painel_usuario})", flush=True)
    uvicorn.run(criar_app(cfg), host="127.0.0.1", port=porta, log_level="warning")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(prog="triagem", description=__doc__)
    sub = p.add_subparsers(dest="comando", required=True)
    sub.add_parser("demo", help="cria a caixa fictícia (se ainda não existir) e processa")
    sub.add_parser("processar", help="lê a caixa e abre os chamados")
    painel = sub.add_parser("painel", help="abre o painel de revisão")
    painel.add_argument("--porta", type=int, default=8000)
    args = p.parse_args()
    logging.basicConfig(level=logging.CRITICAL if args.comando != "painel" else logging.INFO)
    try:
        cfg = carregar()
    except ConfiguracaoInvalida as erro:
        print(f"Configuração inválida: {erro}", file=sys.stderr)
        return 2
    if args.comando == "painel":
        return _painel(cfg, args.porta)
    if args.comando == "demo":
        if cfg.modo != "pasta":
            print("A demonstração só roda com MODO=pasta.", file=sys.stderr)
            return 2
        if not any(cfg.entrada.glob("*.eml")):
            print(f"Caixa fictícia criada com {demo.gerar(cfg.entrada)} mensagens.")
    return _processar(cfg)


if __name__ == "__main__":
    sys.exit(main())
