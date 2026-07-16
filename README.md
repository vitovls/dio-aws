# Servidor Web com AWS CloudFormation (EC2 + Apache)

Projeto de estudo desenvolvido durante o bootcamp da DIO, usando Infraestrutura como Código (IaC) com AWS CloudFormation. O template provisiona uma instância EC2 com Amazon Linux, instala o Apache automaticamente e publica uma página "Hello World" acessível pela internet.

## Visão geral

O template cria toda a infraestrutura necessária em uma única stack:

- **Security Group** liberando a porta 80 (HTTP) para acesso ao site e a porta 22 (SSH) para administração.
- **Instância EC2** (`t3.micro`) com Amazon Linux, configurada via UserData para instalar e iniciar o Apache no primeiro boot.
- **Output** com a URL pública do site, exibida ao final da criação da stack.

## Fluxo resumido

1. A stack é criada no CloudFormation a partir do template YAML.
2. O Security Group é provisionado com as regras de entrada (portas 80 e 22).
3. A instância EC2 é iniciada com o Security Group associado.
4. O script do UserData executa automaticamente no boot:
   - Atualiza os pacotes do sistema (`dnf update`).
   - Instala o Apache (`httpd`).
   - Inicia o serviço e o habilita para iniciar junto com o sistema.
   - Cria a página `index.html` com o Hello World.
5. Ao final, o CloudFormation exibe no Output o link para acessar o site.

## Como usar

1. Tenha um key pair chamado `ChavesLinux` criado na região (ou ajuste o `KeyName` no template).
2. Crie a stack pelo Console (CloudFormation > Create stack) ou pela CLI:

```bash
aws cloudformation create-stack \
  --stack-name servidor-web \
  --template-body file://template.yaml
```

3. Aguarde o status `CREATE_COMPLETE` e acesse a URL exibida na aba **Outputs**.

Para remover tudo e não gerar custos:

```bash
aws cloudformation delete-stack --stack-name servidor-web
```

## Recursos criados

| Recurso | Tipo | Papel |
|---|---|---|
| WebSecurityGroup | AWS::EC2::SecurityGroup | Libera as portas 80 (HTTP) e 22 (SSH) |
| MinhaInstanciaEC2 | AWS::EC2::Instance | Servidor web com Apache instalado via UserData |

## Observações

- A AMI (`ami-04ea4e8270c27626c`) é específica de uma região. Se a stack for criada em outra região, é preciso trocar o ID pela AMI de Amazon Linux equivalente.
- A porta 22 está aberta para `0.0.0.0/0` por simplicidade. Em um cenário real, o ideal é restringir ao seu IP.
- Projeto criado para fins de estudo de IaC e provisionamento automatizado na AWS.