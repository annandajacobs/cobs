# COBS

**Gestão financeira pessoal com inteligência artificial.** Contas, cartões, orçamentos, metas e importação de extratos bancários, com um assistente que responde perguntas sobre os seus dados e uma IA que sugere categorias para o que você importa.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-6.1-092E20?logo=django&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-6-3178C6?logo=typescript&logoColor=white)
![Gemini](https://img.shields.io/badge/IA-Gemini-8E75B2?logo=googlegemini&logoColor=white)

![Dashboard do COBS](docs/images/dashboard.png)

> As telas usam dados fictícios.

## O que o COBS faz

| Recurso | Descrição |
|---|---|
| **Dashboard** | Saldo, receitas, despesas e resultado do mês, evolução de 6 meses, gastos por categoria e orçamentos |
| **Movimentações** | Receitas, despesas, transferências e estornos, com filtros, situação (pendente, realizada, cancelada) e ações em lote |
| **Cartões** | Limite, faturas por mês de fechamento e pagamento da fatura |
| **Orçamentos e metas** | Limite mensal geral ou por categoria; metas com dinheiro reservado numa conta |
| **Recorrências e parcelas** | Contas fixas geradas automaticamente e compras parceladas |
| **Importação de extratos** | Arquivos OFX ou CSV, com prévia, conciliação e sem duplicar |
| **Assistente de IA** | Responde perguntas sobre os seus dados, só consultando |
| **Categorias pela IA** | Sugere categorias (existentes ou novas) para o que foi importado; você revisa antes de gravar |

## Telas

<table>
  <tr>
    <td width="50%"><img src="docs/images/movimentacoes.png" alt="Lista de movimentações"><br><sub><b>Movimentações</b>: filtros, situação e ações por linha</sub></td>
    <td width="50%"><img src="docs/images/orcamentos.png" alt="Orçamentos do mês"><br><sub><b>Orçamentos</b>: consumo, previsão com pendentes e alertas</sub></td>
  </tr>
  <tr>
    <td><img src="docs/images/importacao-ia.png" alt="Importação de extrato com categorias sugeridas pela IA"><br><sub><b>Importação de extrato</b>: categorias sugeridas pela IA, marcadas com "IA"</sub></td>
    <td><img src="docs/images/categorizar-ia.png" alt="Janela Categorizar com IA"><br><sub><b>Categorizar com IA</b>: revisão antes de aplicar</sub></td>
  </tr>
  <tr>
    <td><img src="docs/images/metas.png" alt="Metas com progresso"><br><sub><b>Metas</b>: progresso e quanto falta</sub></td>
    <td align="center">
      <img src="docs/images/dashboard-celular.png" alt="Dashboard no celular" width="45%">
      <img src="docs/images/menu-celular.png" alt="Menu no celular" width="45%"><br>
      <sub><b>No celular</b>: layout adaptado e menu recolhível</sub>
    </td>
  </tr>
</table>

## Arquitetura

```mermaid
flowchart LR
    U(["Usuário"]) --> F["Frontend<br/>React + TypeScript"]
    F -- "JSON, sessão + CSRF" --> A["API<br/>Django REST Framework"]
    A --> DB[("PostgreSQL 16")]
    A -- "ferramentas e<br/>saída estruturada" --> G["Gemini<br/>(Google)"]
```

O backend é dividido em apps por assunto (`accounts`, `categories`, `transactions`, `budgets`, `goals`, `recurrences`, `installments`, `statements`, `reports`, `assistant`). Dentro de cada um, a requisição passa pelas mesmas camadas:

```mermaid
flowchart TD
    V["views + serializers<br/>HTTP, validação de entrada e saída"] --> S["services<br/>escritas e regras de negócio"]
    V --> SE["selectors<br/>leituras, sempre filtradas por usuário"]
    S --> M["models<br/>constraints do PostgreSQL"]
    SE --> M
    AI["assistant<br/>IA"] --> SE
```

Decisões principais:

- **Saldos calculados, não armazenados.** Vêm sempre das movimentações, então não divergem do histórico.
- **Integridade em duas camadas.** Os services validam com mensagens claras, e as constraints do banco protegem contra requisições simultâneas. Conflitos previsíveis viram resposta 400, não erro 500 ([`config/integrity.py`](backend/config/integrity.py)).
- **Cada usuário só vê os próprios dados.** Ids de outros usuários são tratados como inexistentes ([`config/fields.py`](backend/config/fields.py)).
- **A IA reaproveita os selectors.** O assistente consulta pelas mesmas funções do dashboard, sem acesso direto ao banco.

Modelo de dados simplificado:

```mermaid
erDiagram
    User ||--o{ Account : possui
    User ||--o{ Category : possui
    Account ||--o{ Transaction : registra
    Category |o--o{ Transaction : classifica
    Transaction |o--o{ Transaction : "estorno de"
    InstallmentPurchase ||--|{ Transaction : "gera parcelas"
    RecurringTransaction ||--o{ Transaction : "gera ocorrências"
    Category |o--o{ Budget : limita
    Account ||--o{ Goal : guarda
    Goal ||--o{ GoalContribution : recebe
```

As regras de cada recurso (estornos, faturas, metas, recorrências, importação) estão em [docs/regras.md](docs/regras.md).

## Inteligência artificial

As duas funções usam a API do Gemini e seguem o mesmo princípio: **o modelo sugere, o código controla.**

### Assistente (somente leitura)

```mermaid
sequenceDiagram
    actor U as Usuário
    participant API as COBS (backend)
    participant G as Gemini
    participant DB as PostgreSQL
    U->>API: "Quanto gastei com mercado?"
    API->>G: pergunta + 9 ferramentas disponíveis
    G-->>API: chama get_spending_by_category
    API->>DB: consulta do usuário da sessão,<br/>em transação somente leitura
    DB-->>API: totais calculados pelo banco
    API->>G: resultado da ferramenta
    G-->>API: resposta em texto
    API-->>U: resposta + fontes consultadas
```

- O modelo não acessa o banco: só pede uma das [ferramentas de consulta](backend/assistant/tools.py) (resumo, categorias, evolução, contas, movimentações, orçamentos, metas, faturas e compromissos).
- O usuário vem da sessão, parâmetros desconhecidos são recusados e as somas são feitas pelo banco, não pelo modelo.
- O laço de chamadas é escrito à mão, com no máximo 8 passos, para manter o controle de cada etapa.
- **Avaliação:** 22 perguntas sobre um cenário fictício conferem os valores das respostas, incluindo uma tentativa de *prompt injection* numa descrição de extrato. Resultado no `gemini-3.5-flash-lite`: 22/22 ([evaluation.py](backend/assistant/evaluation.py)).

### Categorias sugeridas

```mermaid
flowchart LR
    A["Lançamentos<br/>sem categoria"] --> B["Agrupa descrições<br/>iguais"]
    B --> C["Gemini<br/>JSON com schema"]
    C --> D{"Validação"}
    D -->|"categoria existente"| E["Sugere a categoria"]
    D -->|"nome novo válido"| F["Sugere criar<br/>(até 10 por pedido)"]
    D -->|"inventada ou inativa"| X["Descarta"]
    E & F --> R["Usuário revisa"]
    R --> S["Grava só o que<br/>foi aprovado"]
```

- Funciona na revisão do extrato (**Sugerir categorias com IA**) e para o que já foi gravado (**Movimentações › Categorizar com IA**).
- A resposta do modelo é tratada como entrada não confiável: cada nome é conferido com as categorias do usuário.
- Categorias novas só são criadas quando o usuário confirma.
- Nas próximas importações, a mesma descrição recebe a categoria pelo histórico, sem chamar a IA.

### Ligar a IA

1. Crie uma chave no [Google AI Studio](https://aistudio.google.com/apikey).
2. Defina `GEMINI_API_KEY` e `ASSISTANT_ENABLED=True` em `backend/.env` e reinicie a API.

| Variável | Padrão | Uso |
|---|---|---|
| `ASSISTANT_MODEL` | `gemini-3.5-flash-lite` | Modelo usado |
| `ASSISTANT_THINKING_LEVEL` | vazio (padrão do modelo) | `minimal`, `low`, `medium` ou `high` |
| `ASSISTANT_THROTTLE_RATE` | `10/min` | Pedidos por usuário, somando perguntas e sugestões |

**Privacidade.**
- No assistente, as perguntas, a conversa e os dados consultados (nomes de contas e categorias, descrições, valores e datas) vão para o Google. A tela pede o aceite antes do primeiro uso, e a conversa não é salva no COBS.
- Na sugestão de categorias vão só a descrição, o tipo e o valor, e os nomes das categorias ativas. Datas e contas não vão.
- Nome e e-mail do cadastro nunca são enviados.
- No nível gratuito da API do Gemini, o Google pode usar o conteúdo enviado para melhorar seus produtos, inclusive com revisão humana. Para dados financeiros reais, use um projeto com faturamento ativo e confira os termos atuais.

**Avaliação manual.** `python manage.py eval_assistant --confirm` roda as perguntas de avaliação na API real e consome a cota da chave. Use `--only 1 2` para poucas perguntas, e `--model` ou `--thinking` para comparar. Os testes automatizados usam um cliente falso e não chamam a API.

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

# API em http://localhost:8100
cd backend
python manage.py migrate
python manage.py runserver
```

```bash
# Frontend em http://localhost:5180 (outro terminal)
cd frontend
npm install
npm run dev
```

O Vite encaminha `/api` para `http://localhost:8100`. Para usar outras portas, defina `BACKEND_PORT` e `FRONTEND_PORT` (nos dois terminais) e ajuste `CSRF_TRUSTED_ORIGINS` no `backend/.env`; `API_URL` aponta o Vite para outro endereço da API.

## Verificações

```bash
cd backend
python manage.py test
ruff check . && ruff format --check .

cd ../frontend
npm run lint && npm test && npm run build
```

As mesmas verificações rodam no GitHub Actions ([ci.yml](.github/workflows/ci.yml)) a cada pull request e a cada push na `main`, com um PostgreSQL 16 de verdade. Para executar o pipeline localmente: `act pull_request`.

Os testes do frontend (Vitest + Testing Library) renderizam a aplicação inteira e substituem só a camada HTTP, então verificam o que o usuário vê e o que é enviado à API.

## Documentação

- [Regras financeiras](docs/regras.md): saldos, estornos, cartões e faturas, orçamentos, metas, recorrências, parcelas e importação.
- [API](docs/api.md): rotas, autenticação e filtros.
- [Andamento](IMPLEMENTATION_STATUS.md): o que já foi feito e o que falta.

## Produção

- Com `DEBUG=False`, cookies seguros, redirecionamento HTTPS e HSTS são ativados. Defina `ALLOWED_HOSTS` e `CSRF_TRUSTED_ORIGINS`, rode `python manage.py check --deploy` e sirva a API e o build do frontend (`frontend/dist`) sob a mesma origem.
- Agende `python manage.py generate_recurrences` (por exemplo, diariamente no cron) para lançar as ocorrências mesmo de usuários que não abrirem o app.
- O limite de tentativas de login usa o cache em memória, que é separado por processo. Com vários workers, configure um cache compartilhado.
