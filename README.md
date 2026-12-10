# COBS
### Plataforma inteligente de gestão financeira pessoal
COBS é um projeto de desenvolvimento de uma plataforma web para gestão financeira pessoal, com foco em organização, análise de dados e inteligência artificial aplicada às finanças.

A proposta é ir além do controle convencional de receitas e despesas, oferecendo recursos que auxiliem os usuários a compreender seus hábitos financeiros, acompanhar objetivos e tomar decisões mais conscientes.

### Objetivos

- Centralizar informações financeiras em um único ambiente.

- Facilitar o acompanhamento de receitas e despesas.

- Oferecer visualizações e relatórios financeiros.

- Permitir o planejamento de orçamentos e metas.

- Utilizar inteligência artificial para analisar dados financeiros e gerar recomendações contextualizadas.

> Orçamentos, metas e recursos de IA ainda não foram implementados. O andamento está em [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md).

## Tecnologias

- **Backend:** Python 3.12, Django 6.1, Django REST Framework, PostgreSQL 16.
- **Frontend:** React 19, TypeScript, Vite, TanStack Query, Recharts.

## Como executar

Requisitos: Python 3.12+, Node.js 22+ e Docker.

```bash
# Backend (primeira vez)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # defina SECRET_KEY

# Banco (na raiz do projeto)
cd .. && docker compose up -d db

# API em http://localhost:8000
cd backend
python manage.py migrate
python manage.py runserver
```

```bash
# Frontend em http://localhost:5173 (outro terminal)
cd frontend
npm install
npm run dev
```

O Vite encaminha `/api` para `http://localhost:8000`. Use `API_URL` para outro endereço.

## Verificações

```bash
cd backend
python manage.py test
ruff check . && ruff format --check .

cd ../frontend
npm run lint && npm test && npm run build
```

As mesmas verificações rodam no GitHub Actions ([.github/workflows/ci.yml](.github/workflows/ci.yml)) a cada pull request e a cada push na `main`. Para executar o pipeline localmente: `act pull_request`.

Os testes do frontend (Vitest + Testing Library) ficam em `frontend/src/test/`. Eles renderizam a aplicação inteira e substituem apenas a camada HTTP (`mockApi`), então verificam o que o usuário vê e o que é enviado à API.

## Arquitetura do backend

```
views / serializers   HTTP: entrada, saída e permissões
services.py           escritas e regras de negócio
selectors.py          leituras, sempre filtradas por usuário
models.py             consistência e restrições no banco
```

Toda gravação passa por `config/integrity.py`. Se duas requisições simultâneas violarem uma restrição de unicidade, ou se um registro referenciado for removido no meio da operação, o conflito vira uma resposta 400 com a mesma mensagem de uma requisição comum, em vez de erro 500. Violações inesperadas continuam sendo propagadas.

Os saldos não são armazenados: são calculados a partir das movimentações, o que impede divergência entre saldo e histórico. Apenas movimentações realizadas entram no saldo atual; o previsto inclui as pendentes. Os indicadores usam o fuso de `TIME_ZONE`, e o saldo total considera somente contas ativas.

## API

O schema OpenAPI fica em `/api/schema/` (requer login). A autenticação usa sessão em cookie; antes de escrever, obtenha o token em `GET /api/auth/csrf/` e envie-o no cabeçalho `X-CSRFToken`. O corpo das requisições é JSON.

| Rota | Métodos | Descrição |
|---|---|---|
| `/api/auth/register/`, `login/`, `logout/` | POST | Cadastro e sessão |
| `/api/auth/me/` | GET, PATCH | Perfil |
| `/api/auth/password/` | POST | Troca de senha |
| `/api/accounts/` e `<id>/` | GET, POST, PATCH, DELETE | Contas e saldos |
| `/api/categories/` e `<id>/` | GET, POST, PATCH, DELETE | Categorias |
| `/api/transactions/` e `<id>/` | GET, POST, PATCH, DELETE | Movimentações |
| `/api/dashboard/summary/` | GET `?month=AAAA-MM` | Totais do mês e saldos |
| `/api/dashboard/by-category/` | GET `?month=&type=` | Totais por categoria |
| `/api/dashboard/monthly/` | GET `?months=&until=` | Evolução mensal |

A listagem de movimentações é paginada (`page`, `page_size`) e aceita `date_from`, `date_to`, `type`, `status`, `account`, `category`, `search` e `ordering`.

## Preparação para o agente de IA

Um agente futuro deve usar `services` e `selectors` (ou a API), sempre em nome do usuário autenticado, sem acesso direto ao banco. Todas essas funções recebem o usuário ou um registro já filtrado por ele; nunca aceite o id do usuário vindo do modelo de linguagem.

## Produção

Com `DEBUG=False`, cookies seguros, redirecionamento HTTPS e HSTS são ativados. Defina `ALLOWED_HOSTS` e `CSRF_TRUSTED_ORIGINS`, rode `python manage.py check --deploy` e sirva a API e o build do frontend (`frontend/dist`) sob a mesma origem.

O limite de tentativas de login usa o cache em memória, que é separado por processo. Com vários workers, configure um cache compartilhado.
