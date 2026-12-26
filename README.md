# Triagem de e-mails

Automação que lê uma caixa de entrada, classifica cada e-mail, abre um chamado com prioridade e prazo e prepara a resposta. **Nenhuma resposta sai sem a aprovação de uma pessoa.**

![Lista de chamados](docs/painel.png)

## Como funciona

```mermaid
flowchart LR
    E[Caixa de entrada] --> L[Leitura e máscara de CPF e cartão]
    L --> C{Classificação}
    C -- confiança de 60% ou mais --> R[Chamado com resposta sugerida]
    C -- abaixo de 60% --> P[Pessoa define a categoria]
    P --> R
    R --> A{Aprovação no painel}
    A -- aprovar --> S[Envio]
    A -- encerrar --> F[Sem resposta]
```

- **Categorias:** segunda via, suporte, cancelamento, orçamento e outros.
- **Extração:** número do pedido, valor, data e anexos.
- **Conversas:** a resposta do cliente entra no chamado que já existe e volta para revisão.
- **Histórico:** cada etapa do chamado fica registrada.

![Chamado com resposta sugerida](docs/chamado.png)

## Rodar no Windows

Precisa do Python 3.11 ou mais novo. A demonstração usa e-mails fictícios, sem conta externa.

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m triagem demo
.venv\Scripts\python -m triagem painel
```

No Linux ou macOS, use `python3` e `.venv/bin/python`.

Abra http://127.0.0.1:8000 e entre com o usuário `admin` e a senha mostrada no terminal. As respostas aprovadas viram arquivos `.eml` em `dados/saida`; nada é enviado pela internet.

Testes: `.venv\Scripts\python -m pytest`

## Decisões técnicas

- **Regras em vez de IA na primeira versão.** Cada classificação mostra os termos que a causaram, e o projeto roda sem chave nem custo. A desvantagem é não entender frases fora do vocabulário previsto; esses casos vão para revisão.
- **A confiança não é uma probabilidade.** Ela mede quanto uma categoria domina as outras e reduz a nota quando há poucos termos. O corte de 60% é um ponto de partida, ainda não calibrado com e-mails reais.
- **Aprovar duas vezes não envia duas vezes.** A resposta é reservada no banco antes do envio. Se a conexão cair no meio, o chamado fica como "envio não confirmado", sem reenvio automático.
- **Um e-mail com problema não para os outros.** No IMAP, a mensagem só é marcada como lida depois de gravada; se falhar, será lida de novo.
- **O e-mail recebido não é confiável.** Só o mesmo remetente continua um chamado, o nome do anexo é limpo, arquivos executáveis são recusados e o texto nunca é tratado como HTML.
- **Sem ciclo de respostas.** Avisos automáticos, listas e endereços `no-reply` não abrem chamado.
- **Painel protegido.** Exige senha, usa token contra envio de formulários por outros sites e só aceita acesso do próprio computador.

## Limitações

- O modo `servidor` (IMAP e SMTP, ver `.env.example`) foi testado com servidores simulados, não com um provedor real. Use uma caixa de testes. Provedores que exigem OAuth não são aceitos.
- A máscara cobre CPF e cartão no assunto e no texto. Nome, e-mail, outros dados pessoais, o conteúdo dos anexos e os `.eml` originais não são mascarados.
- O remetente de um e-mail pode ser falsificado; o sistema não confere SPF nem DKIM.
- O prazo conta horas corridas, sem calendário comercial.

## Próximos passos

1. Classificação opcional por IA, comparada com as regras num conjunto de e-mails rotulados
2. Execução agendada e alerta de prazo
3. Indicadores: volume por categoria, tempo de resposta e taxa de correção humana

## Autor

Johnatan Flores · [Portfólio](https://johnatanflores.com.br) · [GitHub](https://github.com/johnatan-flores)
