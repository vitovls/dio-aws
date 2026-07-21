# Guardião Financeiro — Stack de IA (Step Functions)

Infraestrutura serverless para processar mensagens do bot: texto (transação/consulta) ou arquivo (foto/PDF via OCR).

## Recursos

- **S3 (`MyDataBucket`)** — armazena temporariamente fotos/PDFs recebidos; o arquivo é deletado após o OCR.
- **DynamoDB (`MyDynamoDBTable`)** — tabela de transações, chave composta `userId` + `sortKey`, com GSI por `categoria`.
- **IAM Role (`MyStateMachineRole`)** — permissões restritas: Lambda só do prefixo do fluxo, DynamoDB só nesta tabela/índices, S3 só neste bucket, Bedrock só nos dois model ARNs abaixo.
- **Step Functions (`MyStateMachine`)** — orquestra o fluxo completo.

## Modelos Bedrock (estratégia de custo)

| Parâmetro | Modelo padrão | Uso |
|---|---|---|
| `BedrockTextModelArn` | Nova Micro | extração/normalização de transação e interpretação de consulta (texto puro) |
| `BedrockOcrModelArn` | Nova Lite | OCR de foto/PDF (único ponto multimodal do fluxo) |

## Fluxo

```
HTTP → valida tipo → Escolha
  ├─ TXT → Bedrock (texto) → transação ou consulta?
  │         ├─ consulta → Bedrock → Lambda → Query DynamoDB → Lambda final
  │         └─ transação → Bedrock → Lambda normaliza → PutItem DynamoDB
  └─ ARQ → PutObject S3 → Bedrock OCR → Bedrock extrai transação → PutItem DynamoDB
```

## Parâmetros

- `Environment`: dev | homolog | prod
- `BedrockTextModelArn` / `BedrockOcrModelArn`: ARNs dos modelos (trocáveis sem editar o template)
