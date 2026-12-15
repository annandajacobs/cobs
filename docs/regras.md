# Regras financeiras

Como o COBS calcula saldos e trata cada tipo de lançamento. Para a visão geral do projeto, veja o [README](../README.md).

## Saldos

Os saldos não são armazenados: são calculados a partir das movimentações, o que impede divergência entre saldo e histórico. Para corrigir o saldo de uma conta, informe o saldo atual (`current_balance` no `PATCH`): o servidor ajusta o saldo inicial para chegar a ele, sem criar movimentação, então relatórios e orçamentos não mudam. Cartões não têm esse ajuste. Apenas movimentações realizadas entram no saldo atual; o previsto inclui as pendentes. Os indicadores usam o fuso de `TIME_ZONE`, e o saldo total considera somente contas ativas.

## Consistência

Toda gravação passa por `config/integrity.py`. Se duas requisições simultâneas violarem uma restrição de unicidade, ou se um registro referenciado for removido no meio da operação, o conflito vira uma resposta 400 com a mesma mensagem de uma requisição comum, em vez de erro 500. Violações inesperadas continuam sendo propagadas.

## Movimentações e recursos

**Situação das movimentações.** Só realizadas e pendentes afetam valores.

| Situação | Saldo atual | Saldo previsto | Relatórios e orçamentos |
|---|---|---|---|
| Realizada | entra | entra | entra como gasto ou receita |
| Pendente | não | entra | à parte, como valor comprometido |
| Cancelada | não | não | não |

```mermaid
stateDiagram-v2
    direction LR
    [*] --> Pendente
    [*] --> Realizada
    Pendente --> Realizada: o dinheiro se moveu
    Realizada --> Pendente: desfazer
    Pendente --> Cancelada: não vai acontecer
    Cancelada --> Pendente: desfazer
```

Cancelar vale só para o que ainda não aconteceu (pendente → cancelada) e pode ser desfeito. Movimentações novas só podem nascer realizadas ou pendentes.

**Estornos.** Uma despesa realizada é desfeita com um estorno: uma movimentação própria (tipo `refund`), ligada à despesa por `refund_of` e registrada em `POST /api/transactions/<id>/refund/`.
- Entra na conta na data em que o dinheiro volta (pode ser outra conta) e pode ser parcial. Vários estornos somados não passam do valor da despesa, mesmo com requisições simultâneas.
- Não é receita: reduz as despesas do mês em que acontece, na categoria da compra original, inclusive no orçamento. O mês da compra continua como aconteceu, então relatórios passados não mudam.
- Pendente significa "aguardando crédito" e entra só na previsão.
- A despesa estornada continua realizada, não pode ser excluída e não pode ter o valor reduzido abaixo do total estornado. O estorno não pode ter tipo, categoria ou despesa de origem alterados.
- Transferências e receitas não são estornadas: registre o movimento contrário.

**Orçamentos** (`budgets`). Há um limite por mês: o geral, que vale para todas as despesas, ou um por categoria de despesa. O gasto, o disponível, o comprometido e o percentual são sempre calculados a partir das movimentações. O nível fica "próximo do limite" a partir de 80% e "ultrapassado" acima de 100%, considerando tanto o realizado quanto a previsão com as pendentes. Transferências não são gasto.

**Metas** (`goals`).
- Cada meta indica a conta onde o dinheiro fica guardado. O acumulado (aportes menos resgates) é uma *reserva* do saldo dessa conta: não cria movimentação nem altera saldos, então o patrimônio nunca é contado duas vezes.
- Só é possível reservar dinheiro real. Um aporte usa apenas o **saldo livre** da conta, que é o saldo atual (só realizadas) menos o já reservado para outras metas não canceladas.
- Cancelar uma meta libera a reserva. Reativá-la, ou mudar a conta dela, exige saldo livre para o acumulado.
- As contas e o dashboard mostram o reservado e o livre (`reserved_balance`, `available_balance`, `reserved_for_goals`).
- Se o dinheiro reservado for gasto depois, a meta mantém o histórico e aparece como "reserva descoberta" (`account_shortfall`).
- A meta é concluída automaticamente ao atingir o valor e reaberta se um resgate a deixar abaixo dele.
- Aportes e resgates simultâneos bloqueiam a meta e a conta, então o mesmo dinheiro não é reservado duas vezes.
- Opcionalmente, o aporte aponta para a movimentação que o originou, e cada movimentação comprova um único aporte.

**Recorrências** (`recurrences`). A regra não é uma movimentação. Ela gera ocorrências, que são movimentações comuns, sempre **pendentes**: o usuário confirma cada uma quando o dinheiro se move. As ocorrências são geradas até 30 dias à frente. Isso acontece quando a regra é criada, ao abrir o app (`POST /api/recurrences/generate/`) e pelo comando `generate_recurrences`, que pode ser agendado no cron. Ocorrências não se duplicam: a regra fica bloqueada durante a geração e há uma constraint única para (regra, data). Ocorrências excluídas ou canceladas não são recriadas. Pausar interrompe a geração; ao retomar, as datas que caíram durante a pausa são puladas. Alterar a regra afeta só as próximas ocorrências. Excluir a regra remove as ocorrências futuras pendentes e mantém as demais.

**Parcelamentos** (`installments`). A compra guarda o valor total e identifica a origem, mas o total não é lançado. Cada parcela é uma despesa pendente com o próprio vencimento (todo mês no mesmo dia, ou no último dia em meses mais curtos), e só ela entra em saldos, relatórios e orçamentos. Os centavos que sobram da divisão vão para as primeiras parcelas, de modo que a soma é sempre igual ao total (R$ 100,00 em 3x = 33,34 + 33,33 + 33,33). O valor e o tipo de uma parcela não podem ser editados, e ela não pode ser excluída sozinha: cancele-a ou exclua a compra. A compra só pode ser excluída se nenhuma parcela tiver sido paga.

**Cartão de crédito.** Na tela fica em **Cartões**, separado das contas; na API é uma conta (`credit_card`) com limite, dia de fechamento e dia de vencimento (1 a 28). Compras e estornos no cartão pertencem a uma **fatura**, identificada pelo mês em que fecha: compras até o dia do fechamento (inclusive) entram na fatura do mês; as seguintes, na do mês seguinte. O mês fica gravado em cada compra (`invoice_month`), então mudar o dia de fechamento só vale para compras novas. A fatura não é um registro: é a soma das despesas do cartão naquele mês, menos estornos, menos os pagamentos. Situações: aberta (ainda recebe compras), fechada, vencida (passou do vencimento com valor em aberto) e paga.

```mermaid
flowchart LR
    C["Compra no cartão<br/>(despesa)"] --> F["Fatura do mês<br/>em que fecha"]
    E["Estorno"] --> F
    F --> P["Pagamento: transferência<br/>da conta para o cartão"]
    P --> L["Limite liberado"]
```

- **Limite.** Todas as compras não pagas consomem o limite, inclusive parcelas futuras: uma compra de R$ 900,00 em 3x usa R$ 900,00 de uma vez, e o limite volta conforme as faturas são pagas. Estornos devolvem limite. Compra acima do limite disponível é recusada (também ao aumentar o valor de uma compra, ou ao mover uma despesa para o cartão). Reduzir o limite do cartão nunca trava edições que não aumentam o uso. Recorrências no cartão não são bloqueadas por falta de limite.
- **Pagamento.** Pagar a fatura é uma **transferência** de uma conta para o cartão (`POST /api/accounts/<id>/invoices/<AAAA-MM>/pay/`), nunca uma despesa: a compra já foi contada no mês em que aconteceu, então nada é contado duas vezes em relatórios ou orçamentos. O pagamento quita o valor restante inteiro (pagamento parcial não é suportado) e dá por realizadas as compras ainda pendentes da fatura, como as parcelas. Excluir o pagamento reabre a fatura. A operação bloqueia o cartão: dois pagamentos simultâneos pagam uma vez só.
- **Parcelamento no cartão.** Em um cartão, `first_due_date` é a data da compra: a parcela 1 entra na fatura em que a compra cai e cada parcela seguinte, na fatura do mês seguinte (mesmo quando o dia é ajustado em meses curtos).
- **Restrições.** Cartões não recebem receitas, não transferem dinheiro e não guardam metas. Uma conta com movimentações não vira cartão (nem deixa de ser).
- **Saldo.** O saldo do cartão é a dívida (negativo) e entra no patrimônio e no saldo livre; use `used_limit` e `available_limit` para o limite.

**Importação de extrato** (`statements`). Contas e cartões importam arquivos OFX (1.x e 2.x) ou CSV, em UTF-8 ou Windows-1252, até 2 MB e 2000 lançamentos, em duas etapas: a prévia lê o arquivo sem gravar nada, e a confirmação executa a ação escolhida para cada linha, todas ou nenhuma. Valores positivos são entradas e negativos, saídas; há uma opção para inverter.

```mermaid
flowchart TD
    A["Arquivo OFX ou CSV"] --> B["Prévia<br/>(nada é gravado)"]
    B --> C{"Para cada linha"}
    C -->|"já importada"| D["Pula: mesmo external_id"]
    C -->|"já lançada à mão"| E["Conciliar com o lançamento"]
    C -->|"valor de fatura em aberto"| F["Pagar a fatura"]
    C -->|"outra conta própria"| G["Transferência"]
    C -->|"crédito no cartão"| H["Estorno ou pagamento"]
    C -->|"nova"| I["Criar despesa ou receita<br/>categoria: histórico ou IA"]
    E & F & G & H & I --> J["Usuário revisa e confirma"]
    J --> K["Confirmação: tudo ou nada,<br/>regras conferidas de novo"]
```

- **CSV.** Separador `;`, `,` ou tabulação. As colunas de data, valor (ou crédito e débito) e descrição são reconhecidas pelo cabeçalho; se não forem, o usuário as indica.
- **Cartão.** Um extrato de cartão só entra em um cartão. A compra vai para a fatura da data, ou para a fatura que o usuário indicar para o arquivo, e não é barrada pelo limite. Um crédito é um estorno de uma compra ou um pagamento feito por uma conta (que quita a fatura quando o valor é o que está em aberto): o usuário escolhe.
- **Outro formato.** Uma linha com mesmo dia e valor de outra já importada com identificador diferente (OFX e depois CSV) aparece como possível duplicata, desmarcada.
- **Sem repetição.** Cada linha guarda um `external_id` (FITID, data e valor), único por conta. Reimportar o arquivo, ou um período que se sobrepõe, não duplica. Excluir a movimentação permite importá-la de novo.
- **Conciliação.** A prévia sugere um destino para cada linha, e o usuário pode trocar. A confirmação confere tudo de novo no servidor.
  - *Conciliar:* a linha é ligada a um lançamento da conta com o mesmo sentido e o mesmo valor, sem criar outro. Um pendente (recorrência, parcela) a até 5 dias passa a realizado na data do extrato; um realizado a até 3 dias não muda.
  - *Pagar fatura:* uma saída igual ao valor em aberto de uma fatura (de 10 dias antes do fechamento a 30 dias depois do vencimento) paga essa fatura.
  - *Transferência:* é lançada uma vez só. No extrato da outra conta, a linha é reconhecida e conciliada com ela.
- **Categorias sugeridas.** A usada por último em uma movimentação do mesmo tipo com a mesma descrição, ignorando maiúsculas, acentos, números e pontuação. Vale o mesmo para sugerir uma transferência já importada antes. São regras simples, sem IA.
- **Categorias pela IA.** Com o assistente ligado, o botão **Sugerir categorias com IA** preenche as linhas que ficaram sem categoria. O modelo escolhe uma categoria existente do mesmo tipo ou propõe um nome novo (até 10 por pedido); a resposta é conferida com as categorias do usuário, e nomes inválidos, inativos ou inventados são descartados. Sugestões aparecem marcadas com "IA" e podem ser trocadas. Uma categoria nova só é criada ao confirmar a importação, dentro da mesma operação: se ela falhar, nada fica gravado. Para o que já foi gravado sem categoria, **Movimentações › Categorizar com IA** faz o mesmo com as 200 movimentações mais recentes sem categoria (sem transferências, estornos, parcelas e canceladas): mostra as sugestões e só grava as que o usuário aplicar. Uma movimentação que ganhou categoria nesse meio-tempo não é sobrescrita.
- **Limites.** O valor precisa ser exatamente igual (uma recorrência de valor variável não é reconhecida); pagamento parcial de fatura não é conciliado; uma linha de parcela sem compra parcelada cadastrada entra como despesa comum.
