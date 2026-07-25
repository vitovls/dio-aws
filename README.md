# Gerenciamento de Estoque Serverless (S3 + Lambda + DynamoDB)

Pipeline serverless para cadastro de estoque de uma loja de informática. Você sobe um CSV de produtos no S3, uma função Lambda valida cada linha e grava os produtos válidos no DynamoDB. Ao final, a Lambda escreve relatórios JSON no próprio bucket: o que entrou e o que foi rejeitado, com o motivo.

Projeto final do bootcamp AWS da [DIO](https://www.dio.me/).

```mermaid
flowchart LR
    A[produtos.csv] -->|upload em produtos/| B[(S3)]
    B -->|evento ObjectCreated| C[Lambda]
    C -->|PutItem| D[(DynamoDB)]
    C -->|relatórios JSON em sucesso/ e erros/| B
```

## Como funciona

1. Alguém faz upload de um `.csv` na pasta `produtos/` do bucket (via console, CLI, o que for).
2. O evento `ObjectCreated` do S3, filtrado por prefixo `produtos/` e sufixo `.csv`, invoca a Lambda.
3. A Lambda valida o cabeçalho e cada linha do arquivo.
4. Produtos válidos são gravados na tabela do DynamoDB. Como a partition key é o `nome`, o `PutItem` insere produtos novos e atualiza os que já existem, sem código extra.
5. A Lambda escreve um relatório em `sucesso/` com os produtos processados e, se houver linhas inválidas, outro em `erros/` com os motivos.

## Formato do CSV

```csv
nome,quantidade,preço,categoria
"Notebook Gamer X5",15,4500.00,Computadores
"Mouse Sem Fio Logitech",50,89.90,Periféricos
```

Regras de validação:

| Campo | Regra |
|---|---|
| `nome` | obrigatório, não vazio (é a chave da tabela) |
| `quantidade` | inteiro maior ou igual a zero |
| `preço` | número maior que zero |
| `categoria` | obrigatória, não vazia |

Arquivos de exemplo em [`exemplos/`](exemplos/): um totalmente válido e um com erros propositais para testar o caminho de `erros/`.

## Pré-requisitos

- Conta AWS
- [AWS CLI v2](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) instalado e autenticado (`aws configure`)
- `zip` disponível no terminal

Tudo aqui cabe no free tier: Lambda, DynamoDB on-demand e S3 nesses volumes custam centavos ou nada. Mesmo assim, a seção de limpeza no final remove tudo.

## Deploy passo a passo

Todos os comandos assumem que você está na raiz deste repositório.

### 0. Configuração

Este é o único bloco que você precisa editar. O resto é copiar e colar.

```bash
export AWS_REGION="us-east-1"
export BUCKET="dio-aws-estoque-SEU-NOME"   # nome de bucket é único no mundo, troque SEU-NOME
export TABELA="Estoque"
export FUNCAO="processar-estoque-csv"
export ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
```

### 1. Tabela DynamoDB

```bash
aws dynamodb create-table \
  --table-name "$TABELA" \
  --attribute-definitions AttributeName=nome,AttributeType=S \
  --key-schema AttributeName=nome,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST \
  --region "$AWS_REGION"

# Espera a tabela ficar ativa antes de continuar
aws dynamodb wait table-exists --table-name "$TABELA" --region "$AWS_REGION"
```

### 2. Bucket S3 e pastas

```bash
aws s3api create-bucket --bucket "$BUCKET" --region "$AWS_REGION"
```

> Se a sua região não for `us-east-1`, o comando muda um pouco:
> `aws s3api create-bucket --bucket "$BUCKET" --region "$AWS_REGION" --create-bucket-configuration LocationConstraint=$AWS_REGION`

As "pastas" no S3 são só prefixos, mas criá-las deixa o bucket organizado no console:

```bash
aws s3api put-object --bucket "$BUCKET" --key produtos/
aws s3api put-object --bucket "$BUCKET" --key sucesso/
aws s3api put-object --bucket "$BUCKET" --key erros/
```

### 3. Permissões (IAM)

A policy segue o princípio do menor privilégio: a Lambda só lê de `produtos/`, só escreve em `sucesso/` e `erros/`, e só faz `PutItem` na tabela do projeto.

```bash
cat > /tmp/trust-policy.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": {"Service": "lambda.amazonaws.com"},
    "Action": "sts:AssumeRole"
  }]
}
EOF

cat > /tmp/policy.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "LerCSVdeProdutos",
      "Effect": "Allow",
      "Action": "s3:GetObject",
      "Resource": "arn:aws:s3:::$BUCKET/produtos/*"
    },
    {
      "Sid": "EscreverResultados",
      "Effect": "Allow",
      "Action": "s3:PutObject",
      "Resource": [
        "arn:aws:s3:::$BUCKET/sucesso/*",
        "arn:aws:s3:::$BUCKET/erros/*"
      ]
    },
    {
      "Sid": "GravarNoDynamo",
      "Effect": "Allow",
      "Action": "dynamodb:PutItem",
      "Resource": "arn:aws:dynamodb:$AWS_REGION:$ACCOUNT_ID:table/$TABELA"
    }
  ]
}
EOF

export POLICY_ARN=$(aws iam create-policy \
  --policy-name estoque-lambda-policy \
  --policy-document file:///tmp/policy.json \
  --query 'Policy.Arn' --output text)

export ROLE_ARN=$(aws iam create-role \
  --role-name estoque-lambda-role \
  --assume-role-policy-document file:///tmp/trust-policy.json \
  --query 'Role.Arn' --output text)

aws iam attach-role-policy \
  --role-name estoque-lambda-role \
  --policy-arn "$POLICY_ARN"

# Logs no CloudWatch, essencial para debugar
aws iam attach-role-policy \
  --role-name estoque-lambda-role \
  --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
```

### 4. Função Lambda

```bash
cd src
zip function.zip lambda_function.py
cd ..

# Roles recém-criadas levam alguns segundos para propagar
sleep 10

aws lambda create-function \
  --function-name "$FUNCAO" \
  --runtime python3.12 \
  --handler lambda_function.lambda_handler \
  --role "$ROLE_ARN" \
  --zip-file fileb://src/function.zip \
  --timeout 60 \
  --memory-size 128 \
  --environment "Variables={TABELA_DYNAMO=$TABELA}" \
  --region "$AWS_REGION"
```

O nome da tabela vai por variável de ambiente. Para reaproveitar o projeto com outra tabela, basta mudar `TABELA` no passo 0, sem tocar no código. O nome do bucket nem precisa de variável: ele chega dentro do evento que o S3 envia à Lambda.

### 5. Trigger S3 → Lambda

Primeiro, autorize o S3 a invocar a função (no console isso é automático, na CLI é explícito):

```bash
aws lambda add-permission \
  --function-name "$FUNCAO" \
  --statement-id s3-invoke \
  --action lambda:InvokeFunction \
  --principal s3.amazonaws.com \
  --source-arn "arn:aws:s3:::$BUCKET" \
  --source-account "$ACCOUNT_ID" \
  --region "$AWS_REGION"
```

Depois, configure a notificação no bucket com filtro de prefixo e sufixo:

```bash
export LAMBDA_ARN=$(aws lambda get-function --function-name "$FUNCAO" \
  --query 'Configuration.FunctionArn' --output text --region "$AWS_REGION")

cat > /tmp/notification.json <<EOF
{
  "LambdaFunctionConfigurations": [{
    "Id": "csv-em-produtos",
    "LambdaFunctionArn": "$LAMBDA_ARN",
    "Events": ["s3:ObjectCreated:*"],
    "Filter": {
      "Key": {
        "FilterRules": [
          {"Name": "prefix", "Value": "produtos/"},
          {"Name": "suffix", "Value": ".csv"}
        ]
      }
    }
  }]
}
EOF

aws s3api put-bucket-notification-configuration \
  --bucket "$BUCKET" \
  --notification-configuration file:///tmp/notification.json
```

Os filtros fazem dois trabalhos ao mesmo tempo: restringem o processamento a arquivos `.csv` e impedem loop infinito. A Lambda escreve `.json` em `sucesso/` e `erros/`, fora do prefixo e fora do sufixo, então nenhuma saída dispara o trigger de novo.

### 6. Testar

```bash
aws s3 cp exemplos/produtos.csv "s3://$BUCKET/produtos/"

sleep 5

# Relatório gerado
aws s3 ls "s3://$BUCKET/sucesso/"

# Produtos na tabela
aws dynamodb scan --table-name "$TABELA" --region "$AWS_REGION" --output table
```

Para testar o caminho de erro, suba o arquivo com linhas inválidas e veja o relatório:

```bash
aws s3 cp exemplos/produtos-com-erros.csv "s3://$BUCKET/produtos/"
sleep 5
aws s3 ls "s3://$BUCKET/erros/"
```

Se algo não aparecer, os logs da Lambda contam o que aconteceu:

```bash
aws logs tail "/aws/lambda/$FUNCAO" --since 10m --region "$AWS_REGION"
```

## Decisões técnicas

- **`Decimal` no preço.** O DynamoDB rejeita `float` do Python. É a pegadinha mais comum nesse tipo de integração, por isso o código converte com `decimal.Decimal`.
- **`unquote_plus` na key do evento.** O S3 entrega o nome do objeto com URL encoding: espaço vira `+`, `ç` vira `%C3%A7`. Sem decodificar, arquivos com acento quebram o `GetObject`.
- **Encoding `utf-8-sig`.** CSV exportado pelo Excel vem com BOM no início do arquivo. Esse encoding descarta o BOM sem afetar arquivos normais.
- **Upsert de graça.** Com `nome` como partition key, `PutItem` cria produtos novos e sobrescreve existentes. O comportamento de "cadastrar ou atualizar" sai da modelagem, não de código.
- **Relatórios com timestamp no nome.** Uploads repetidos do mesmo arquivo geram relatórios distintos em vez de se sobrescreverem.

## Limpeza

Remove tudo o que o projeto criou:

```bash
aws s3 rm "s3://$BUCKET" --recursive
aws s3api delete-bucket --bucket "$BUCKET"

aws lambda delete-function --function-name "$FUNCAO" --region "$AWS_REGION"

aws dynamodb delete-table --table-name "$TABELA" --region "$AWS_REGION"

aws iam detach-role-policy --role-name estoque-lambda-role --policy-arn "$POLICY_ARN"
aws iam detach-role-policy --role-name estoque-lambda-role \
  --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
aws iam delete-role --role-name estoque-lambda-role
aws iam delete-policy --policy-arn "$POLICY_ARN"
```

## Estrutura do repositório

```
.
├── README.md
├── src/
│   └── lambda_function.py
└── exemplos/
    ├── produtos.csv
    └── produtos-com-erros.csv
```