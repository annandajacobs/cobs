# Status da implementação do COBS

| # | Etapa | Status |
|---|---|---|
| 1 | Configurações e infraestrutura do backend | Concluída |
| 2 | Models, serializers e rotas | Concluída |
| 3 | Autenticação e usuários | Concluída |
| 4 | Services e selectors | Concluída |
| 5 | Contas, categorias e transações | Concluída |
| 6 | Dashboard e indicadores | Concluída |
| 7 | Testes e validações | Concluída |
| 8 | Frontend | Concluída |
| 9 | Documentação e entrega | Concluída |

## Fase 1 — Confiabilidade e qualidade

| Item | Status |
|---|---|
| Testes automatizados no frontend (Vitest + Testing Library) | Concluído |
| Erros 500 em cadastros simultâneos e corridas de exclusão | Concluído |
| Integração contínua (GitHub Actions) | Concluído |

## Fase 2 — Planejamento financeiro

| Item | Status |
|---|---|
| Situações cancelada e estornada, com regras de transição | Concluído |
| Orçamentos mensais (geral e por categoria) com indicadores | Concluído |
| Metas com aportes, resgates e histórico | Concluído |
| Recorrências (diária, semanal, mensal, anual) com pausa e retomada | Concluído |
| Compras parceladas com distribuição de centavos | Concluído |
| Telas, alerta de orçamentos no dashboard e testes | Concluído |

As regras estão em [README.md](README.md#regras-financeiras).

## Revisão — estornos e metas

| Item | Status |
|---|---|
| Estorno como movimentação própria, na data da devolução, total ou parcial | Concluído |
| Conversão das antigas movimentações "estornadas" (migrations 0004–0006) | Concluído |
| Metas ligadas a uma conta, limitadas ao saldo livre, com aviso de reserva descoberta | Concluído |

## Revisão — cartão de crédito

| Item | Status |
|---|---|
| Conta do tipo cartão com limite, fechamento e vencimento | Concluído |
| Faturas por mês de fechamento (aberta, fechada, vencida, paga) | Concluído |
| Limite consumido pelo total das compras e parcelas, com checagem concorrente | Concluído |
| Parcelas distribuídas nas faturas seguintes | Concluído |
| Pagamento da fatura como transferência (sem dupla contagem) | Concluído |
| Telas de cartão, faturas e pagamento | Concluído |

## Importação de extratos

| Item | Status |
|---|---|
| OFX em contas, com prévia e sem duplicar | Concluído |
| Conciliação com pendentes, faturas e transferências; categorias sugeridas | Concluído |
| OFX de cartão e CSV (contas e cartões) | Concluído |
| Categorias sugeridas pela IA, com criação de categorias novas ao confirmar | Concluído |
| Categorizar com IA movimentações já gravadas sem categoria | Concluído |

## Assistente de IA

| Item | Status |
|---|---|
| Ferramentas de leitura, laço com a API do Gemini e tela de conversa | Concluído |
| Perguntas de avaliação e comando `eval_assistant` | Concluído |
| Avaliação na API real (`gemini-3.5-flash-lite`, 14/12/2026) | 22/22 aprovadas |
| Sugestão de categorias na importação, testada na API real | Pendente |
| Ações com confirmação e registro de auditoria | Não iniciado |

## Verificação

- Backend: testes da API, das regras de negócio e de concorrência real no
  PostgreSQL (incluindo orçamentos, resgates simultâneos e geração paralela
  de recorrências), `ruff` e schema OpenAPI sem avisos.
- Frontend: testes de comportamento (autenticação, contas, categorias,
  movimentações, dashboard, orçamentos, metas, recorrências, parcelamentos e
  erros da API), `lint` e `build`.
- CI: [.github/workflows/ci.yml](.github/workflows/ci.yml), também executável
  localmente com `act pull_request`.

## Mudanças de contrato da API

- A listagem de movimentações é paginada (`count`, `next`, `previous`, `results`).
- O detalhe da movimentação passou a ser `/api/transactions/<id>/` (com barra).
- As requisições aceitam somente JSON.
- Movimentações têm duas novas situações (`cancelled`, `refunded`) e campos
  somente leitura de origem (`recurrence`, `occurrence_date`,
  `installment_purchase`, `installment_number`, `installment_count`).
- `PATCH` de situação segue transições válidas; parcelas não aceitam mudança
  de valor ou tipo nem exclusão individual.
- O saldo previsto das contas deixou de incluir movimentações canceladas.
- A situação `refunded` foi removida. Estornos são o tipo `refund`
  (`POST /api/transactions/<id>/refund/`). Despesas trazem `refunded_amount`
  e o resumo do dashboard traz `refunds`, que já vem descontado de `expense`.
- Contas trazem `credit_limit`, `closing_day`, `due_day`, `used_limit` e
  `available_limit` (nulos fora de cartões). Movimentações trazem
  `invoice_month`. Novas rotas de faturas em `/api/accounts/<id>/invoices/`.
- Novas rotas `/api/imports/preview/` (única que aceita `multipart`) e
  `/api/imports/` (antes `/api/imports/ofx/...`). Cada linha da confirmação tem uma `action`
  (`create`, `match`, `transfer`, `invoice`) e o resultado traz `matched`.
- Metas exigem `account`. Contas trazem `reserved_balance` e
  `available_balance`; o resumo traz `reserved_for_goals` e
  `available_balance`.

## Próximas tarefas

- [ ] Testes de ponta a ponta no navegador (Playwright) rodando no CI.
- [ ] Atualizar o ESLint e o `typescript-eslint`: o `npm audit` aponta alertas
      nessas ferramentas de desenvolvimento (não afetam o build publicado).
- [ ] Recuperação de senha por e-mail (requer provedor de e-mail).
- [ ] Configuração de deploy (servidor de aplicação, arquivos estáticos, cache
      compartilhado para o limite de tentativas).
- [ ] Exclusão da própria conta de usuário e exportação dos dados.
- [ ] Metas antigas, sem conta, precisam que o usuário escolha a conta antes de
      novos aportes.
- [ ] Pagamento parcial de fatura e juros do rotativo (hoje o pagamento quita o
      valor restante inteiro).
- [ ] Compras recorrentes no cartão consomem limite até 30 dias à frente
      (as ocorrências geradas contam como pendentes).
- [ ] Vincular um aporte de meta a uma movimentação pela tela (a API já aceita).
- [ ] Agendar `generate_recurrences` no ambiente de produção.
- [ ] `eval_assistant` esperar e tentar de novo quando a API devolver limite de uso (429).
- [ ] Assistente com ações confirmadas pelo usuário e registro de auditoria.

## Limitações conhecidas

- Uma única moeda (BRL).
- Ocorrências recorrentes são geradas até 30 dias à frente; datas que caem
  durante uma pausa não são lançadas retroativamente.
- Recorrências aceitam data inicial de até um ano atrás.
