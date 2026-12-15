# API

Referência das rotas do backend. Para a visão geral do projeto, veja o [README](../README.md).

O schema OpenAPI fica em `/api/schema/` (requer login). A autenticação usa sessão em cookie; antes de escrever, obtenha o token em `GET /api/auth/csrf/` e envie-o no cabeçalho `X-CSRFToken`. O corpo das requisições é JSON.

| Rota | Métodos | Descrição |
|---|---|---|
| `/api/auth/register/`, `login/`, `logout/` | POST | Cadastro e sessão |
| `/api/auth/me/` | GET, PATCH | Perfil |
| `/api/auth/password/` | POST | Troca de senha |
| `/api/accounts/` e `<id>/` | GET, POST, PATCH, DELETE | Contas e saldos (cartões: limite usado e disponível) |
| `/api/accounts/<id>/invoices/` | GET | Faturas do cartão |
| `/api/accounts/<id>/invoices/<AAAA-MM>/` | GET | Fatura com compras e pagamentos |
| `/api/accounts/<id>/invoices/<AAAA-MM>/pay/` | POST | Paga o valor restante da fatura |
| `/api/categories/` e `<id>/` | GET, POST, PATCH, DELETE | Categorias |
| `/api/transactions/` e `<id>/` | GET, POST, PATCH, DELETE | Movimentações |
| `/api/transactions/<id>/refund/` | POST | Estorno total ou parcial de uma despesa |
| `/api/transactions/bulk-delete/` | POST | Exclui várias movimentações (`ids`, até 100); devolve as que não puderam sair, com o motivo |
| `/api/transactions/bulk-categorize/` | POST | Dá categoria (existente ou nova) a até 200 movimentações sem categoria; devolve as recusadas, com o motivo |
| `/api/dashboard/summary/` | GET `?month=AAAA-MM` | Totais do mês e saldos |
| `/api/dashboard/by-category/` | GET `?month=&type=` | Totais por categoria |
| `/api/dashboard/monthly/` | GET `?months=&until=` | Evolução mensal |
| `/api/budgets/` e `<id>/` | GET `?month=`, POST, PATCH, DELETE | Orçamentos com consumo |
| `/api/budgets/copy/` | POST | Copia os orçamentos do mês anterior |
| `/api/goals/` e `<id>/` | GET, POST, PATCH, DELETE | Metas e progresso |
| `/api/goals/<id>/contributions/` e `<id>/` | GET, POST, DELETE | Aportes e resgates |
| `/api/recurrences/` e `<id>/` | GET, POST, PATCH, DELETE | Regras de recorrência |
| `/api/recurrences/<id>/pause/`, `resume/` | POST | Pausar e retomar |
| `/api/recurrences/generate/` | POST | Gera as ocorrências devidas |
| `/api/installments/` e `<id>/` | GET, POST, DELETE | Compras parceladas e parcelas |
| `/api/installments/<id>/cancel/` | POST | Cancela as parcelas pendentes |
| `/api/imports/preview/` | POST (`multipart`) | Lê um extrato OFX ou CSV sem gravar |
| `/api/imports/` | POST | Executa a ação de cada linha escolhida |
| `/api/assistant/` | GET | Informa se o assistente está ligado |
| `/api/assistant/chat/` | POST | Responde à última pergunta da conversa |
| `/api/assistant/categorize/` | POST | Sugere categorias para linhas de extrato, sem gravar |
| `/api/assistant/categorize-transactions/` | POST | Sugere categorias para as movimentações sem categoria, sem gravar |

A listagem de movimentações é paginada (`page`, `page_size`) e aceita `date_from`, `date_to`, `type`, `status`, `account`, `category`, `recurrence`, `installment_purchase`, `search` e `ordering`.
