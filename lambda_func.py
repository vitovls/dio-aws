import csv
import io
import json
import os
from datetime import datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import unquote_plus

import boto3

s3 = boto3.client("s3")
dynamodb = boto3.resource("dynamodb")

TABELA = os.environ["TABELA_DYNAMO"]
COLUNAS_ESPERADAS = {"nome", "quantidade", "preço", "categoria"}


def validar_linha(linha, numero):
    """Valida uma linha do CSV. Retorna (item, None) se válida ou (None, motivo) se inválida."""
    nome = (linha.get("nome") or "").strip()
    categoria = (linha.get("categoria") or "").strip()

    if not nome:
        return None, f"Linha {numero}: nome vazio"
    if not categoria:
        return None, f"Linha {numero}: categoria vazia"

    try:
        quantidade = int((linha.get("quantidade") or "").strip())
        if quantidade < 0:
            return None, f"Linha {numero}: quantidade negativa"
    except ValueError:
        return None, f"Linha {numero}: quantidade não é um número inteiro"

    try:
        preco = Decimal((linha.get("preço") or "").strip())
        if preco <= 0:
            return None, f"Linha {numero}: preço deve ser maior que zero"
    except InvalidOperation:
        return None, f"Linha {numero}: preço não é um número válido"

    item = {
        "nome": nome,
        "quantidade": quantidade,
        "preco": preco,          # Decimal: obrigatório no DynamoDB (float não é aceito)
        "categoria": categoria,
        "atualizado_em": datetime.utcnow().isoformat(),
    }
    return item, None


def lambda_handler(event, context):
    registro = event["Records"][0]
    bucket = registro["s3"]["bucket"]["name"]
    # O S3 manda a key com URL encoding (espaço vira +, ç vira %C3%A7 etc.)
    key = unquote_plus(registro["s3"]["object"]["key"])

    print(f"Processando s3://{bucket}/{key}")

    # 1. Baixa e lê o CSV
    resposta = s3.get_object(Bucket=bucket, Key=key)
    conteudo = resposta["Body"].read().decode("utf-8-sig")  # utf-8-sig ignora BOM do Excel
    leitor = csv.DictReader(io.StringIO(conteudo))

    # Valida o cabeçalho antes de tudo
    colunas = set(leitor.fieldnames or [])
    if colunas != COLUNAS_ESPERADAS:
        erro = f"Cabeçalho inválido. Esperado: nome,quantidade,preço,categoria. Recebido: {leitor.fieldnames}"
        salvar_resultado(bucket, key, "erros", {"arquivo": key, "erro_fatal": erro})
        return {"statusCode": 400, "body": erro}

    # 2. Valida linha a linha e grava as válidas no Dynamo
    tabela = dynamodb.Table(TABELA)
    sucessos, erros = [], []

    for numero, linha in enumerate(leitor, start=2):  # linha 1 é o cabeçalho
        item, motivo = validar_linha(linha, numero)
        if motivo:
            erros.append(motivo)
            continue
        tabela.put_item(Item=item)  # insere ou atualiza pela partition key "nome"
        item["preco"] = str(item["preco"])  # Decimal não é serializável em JSON
        sucessos.append(item)

    # 3. Escreve os relatórios no bucket
    if sucessos:
        salvar_resultado(bucket, key, "sucesso", {
            "arquivo": key,
            "total_processados": len(sucessos),
            "produtos": sucessos,
        })
    if erros:
        salvar_resultado(bucket, key, "erros", {
            "arquivo": key,
            "total_erros": len(erros),
            "erros": erros,
        })

    print(f"Concluído: {len(sucessos)} sucesso(s), {len(erros)} erro(s)")
    return {"statusCode": 200, "body": f"{len(sucessos)} produtos gravados, {len(erros)} erros"}


def salvar_resultado(bucket, key_original, pasta, dados):
    nome_arquivo = key_original.split("/")[-1].replace(".csv", "")
    timestamp = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    key_saida = f"{pasta}/{nome_arquivo}-{timestamp}.json"
    s3.put_object(
        Bucket=bucket,
        Key=key_saida,
        Body=json.dumps(dados, ensure_ascii=False, indent=2).encode("utf-8"),
        ContentType="application/json",
    )