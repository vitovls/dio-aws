# Assistente Financeiro com AWS Step Functions (Simulação de Bot do Telegram)

Projeto de estudo desenvolvido durante o bootcamp da DIO, simulando o fluxo de um bot de finanças pessoais no Telegram usando AWS Step Functions como orquestrador. O workflow recebe uma mensagem do usuário (texto ou arquivo), extrai as transações financeiras com IA e registra tudo no banco antes de responder ao bot.

![Diagrama da máquina de estados](stepfunctions_graph.svg)

## Visão geral

A máquina de estados orquestra todo o ciclo de vida de uma mensagem: desde a chegada via API do Telegram até a resposta final ao usuário. O ponto central é um estado **Choice** que decide o caminho de processamento conforme o tipo da entrada:

- **Texto (string):** a mensagem vai direto para o modelo de IA interpretar a transação.
- **Arquivo (imagem ou PDF):** o comprovante é armazenado no S3, passa por OCR e análise item a item, e depois é removido do bucket.

Nos dois casos, as transações extraídas são gravadas no DynamoDB e o resultado é devolvido ao bot.

## Fluxo resumido

1. O usuário envia uma mensagem ao bot e o workflow é iniciado com uma chamada HTTPS (**Call HTTPS APIs**).
2. O estado **É string ou arquivo** (Choice) avalia o tipo da entrada.

**Caminho de texto:**

3. **Bedrock InvokeModel** interpreta a mensagem e extrai os dados da transação.
4. **Tratar Prompt** (Lambda) normaliza a saída do modelo.
5. **DynamoDB PutItem** registra a transação no banco.

**Caminho de arquivo (imagem ou PDF):**

3. **Upload Img or PDF** salva o arquivo no S3 (`PutObject`).
4. **File Analysis** (Map) itera sobre os itens extraídos do arquivo. Para cada item:
   - **OCR PDF or IMG** (Bedrock) faz a leitura do comprovante.
   - **Tratar dados** (Lambda) estrutura os dados extraídos.
5. **Registrar Transferencias** grava as transações no DynamoDB (`PutItem`).
6. **Delete Img or PDF** remove o arquivo temporário do S3 (`DeleteObject`).

**Convergência:**

7. **Voltar mensagem BOT** (Lambda) envia a confirmação de volta ao usuário no Telegram e o workflow é encerrado.

## Serviços utilizados

| Serviço | Papel no fluxo |
|---|---|
| AWS Step Functions | Orquestração de todo o workflow |
| HTTP Endpoint | Integração com a API do Telegram |
| Amazon Bedrock | Interpretação de texto e OCR de comprovantes |
| AWS Lambda | Tratamento de prompt, tratamento de dados e resposta ao bot |
| Amazon S3 | Armazenamento temporário de imagens e PDFs |
| Amazon DynamoDB | Persistência das transações financeiras |

## Observações

- O estado Map (**File Analysis**) permite processar comprovantes com múltiplas transações, tratando cada item de forma independente.
- O arquivo enviado é excluído do S3 após o processamento, evitando custo de armazenamento desnecessário.
- Projeto criado para fins de estudo, inspirado em um bot real de finanças pessoais no Telegram.