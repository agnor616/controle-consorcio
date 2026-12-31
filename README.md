# Controle de Cobrança de Consórcio — Versão Web (Streamlit)

**Autor:** Ângelo Luiz da Silva <angelo.luiz.silva@hotmail.com>  
**Projeto de portfólio** — repositório público: `agnor616/controle-consorcio-web`

Sistema web para controle de cobrança de cotas de consórcio. Roda direto no **navegador** via Streamlit + Python + SQLite. Não exige RAD Studio, Delphi, Pascal compilado, nem Windows.

> O sistema apenas **sinaliza** a situação de cada cota. Não exclui cotas, não gera protocolos e não envia mensagens automaticamente. A decisão de cobrança, negociação ou encaminhamento jurídico é sempre de uma pessoa.

---

## 1. Sobre este projeto

Esta versão web é um **protótipo funcional** reimplementado do projeto original em Delphi VCL. A versão Delphi não foi compilada (não há RAD Studio/Windows disponível neste ambiente de desenvolvimento), portanto esta versão em Streamlit foi criada para permitir execução e teste direto no navegador.

Todas as regras de negócio são idênticas à versão original em Delphi.

---

## 2. Regras de negócio

| Critério | Definição |
|----------|-----------|
| Parcela em aberto | `pago_em IS NULL` (não tem data de pagamento) |
| Parcela vencida | `vencimento < hoje` (vencer hoje **não** é atraso) |
| Dias de atraso da cota | dias desde a parcela vencida em aberto mais antiga |
| Classificação | veja tabela abaixo |

Prazos vêm da tabela `config` (`limite_recente`, `limite_negociar`, padrão `30` e `60`):

| Dias de atraso | Situação | Significado |
|----------------|----------|-------------|
| 0 | `EM_DIA` | sem parcelas vencidas em aberto |
| 1 a 30 | `RECENTE` | atraso recente |
| 31 a 60 | `NEGOCIAR` | hora de negociar |
| ≥ 61 e não contemplada | `EXCLUSAO` | análise de exclusão |
| ≥ 61 e contemplada | `JURIDICO` | análise jurídica |

**Fora do escopo da v1:** boletos, juros/multa, sorteios, lances, login e envio de mensagens.

---

## 3. Funcionalidades de cada tela

### Dashboard (Tela Principal)

- 6 cards de resumo: total de cotas, em dia, atrasadas, jurídico, exclusão e total vencido
- Campo de busca por nome do cliente
- Filtro por situação (Todas / EM_DIA / RECENTE / NEGOCIAR / EXCLUSAO / JURIDICO)
- Grade de cotas com: ID, Cliente, Grupo, Cota, Contemplada, Parcelas vencidas, Dias atraso, Total vencido, Situação
- **Cores só na coluna Situação:** verde (EM_DIA), oliva (RECENTE), laranja (NEGOCIAR), vermelho (EXCLUSAO), vinho (JURIDICO)
- Ações rápidas: pagar parcela selecionada, pagar todas as vencidas da cota, salvar anotação rápida

### Ficha da Cota

- Dados do cliente: nome, documento, telefone, grupo, número da cota, contemplada, bem
- Situação da cota com cor e dias de atraso
- Lista de parcelas: número, vencimento, valor, status (Paga / Vencida / A vencer), data de pagamento
- Baixa de pagamento: pagar parcela individual ou pagar **todas as vencidas** de uma vez
- Reabertura de parcela paga (volta para em aberto)
- Histórico de cobrança: data e anotação de cada contato
- Memo para salvar nova anotação de contato/negociação

### Cadastros

CRUD completo (Criar, Ler, Atualizar, Excluir) de 4 entidades:

- **Clientes:** nome, documento (único), telefone
- **Grupos:** código (único), bem
- **Cotas:** cliente, grupo, número, contemplada
- **Parcelas:** cota, número, vencimento, valor

Cada entidade tem grade de listagem e formulários de edição/exclusão.

### Relatório Jurídico (CSV)

- Filtra apenas cotas com situação `JURIDICO` (atraso ≥ 61 dias e contemplada)
- Ordenado por dias de atraso decrescente
- 15 colunas: data_referencia, cota_id, cliente, documento, telefone, grupo, numero_cota, contemplada, dias_atraso, parcelas_vencidas, total_vencido_centavos, total_vencido_reais, parcelas_em_atraso, ultima_anotacao, orientacao
- Formato: UTF-8 com BOM, separador `;`, aspas mínimas, quebras CRLF
- Botão de download do CSV e pré-visualização na tela
- Orientação: `Sinalização automática - análise e decisão humanas`

### Config de Prazos

- Editar `limite_recente` (padrão 30) e `limite_negociar` (padrão 60)
- Tabela de classificação atualizada em tempo real
- Aviso: o sistema apenas sinaliza; a decisão é humana

### Backup / Restauração

- Criar backup do banco SQLite com data/hora no nome
- Listar backups disponíveis
- Restaurar backup selecionado

---

## 4. Critério de aceite (verificado)

> Quitar **todas** as parcelas vencidas de uma cota devolve ela para `EM_DIA`.

No banco de dados fictício (seed automática na primeira execução):
- **Ana Teste** → `EM_DIA`
- **Bruno Exemplo** → `NEGOCIAR` (45 dias de atraso)
- **Carla Modelo** → `JURIDICO` (90 dias de atraso, contemplada)

Se você pagar todas as parcelas vencidas de Bruno e Carla, ambas voltam para `EM_DIA`.

---

## 5. Como rodar

### Pré-requisitos

- Python 3.10+
- pip

### Passos

```bash
# 1. Clone o repositório
git clone https://github.com/agnor616/controle-consorcio-web.git
cd controle-consorcio-web

# 2. Instale as dependências
pip install -r requirements.txt

# 3. Execute o app (o arquivo está na raiz da pasta web/)
streamlit run app.py
```

Após iniciar, acesse no navegador:

- **Mesma máquina:** `http://localhost:8501`
- **Rede local:** `http://<SEU_IP>:8501`

O banco `consorcio.db` é criado automaticamente na primeira execução com a seed fictícia (Ana, Bruno, Carla).

---

## 6. Tecnologias usadas

| Item | Tecnologia |
|------|------------|
| Interface | Streamlit |
| Linguagem | Python |
| Banco de dados | SQLite (arquivo local `consorcio.db`) |
| Manipulação de dados | pandas |
| Exportação | CSV (UTF-8 com BOM, separador `;`) |
| Scripts SQL | `sql/schema.sql`, `sql/dados_ficticios.sql`, `sql/dados_demo.sql` |

---

## 7. Estrutura do repositório

```
controle-consorcio-web/
├── README.md
├── requirements.txt
├── .gitignore
├── app.py                 # Aplicação Streamlit completa
└── sql/                   # Scripts de banco de dados
    ├── schema.sql
    ├── dados_ficticios.sql
    └── dados_demo.sql
```

O banco `consorcio.db` e a pasta `backups/` são gerados automaticamente e **não** ficam no repositório (estão no `.gitignore`).

---

## 8. Para o recrutador (Streamlit Community Cloud)

Este projeto está pronto para ser publicado no **Streamlit Community Cloud** gratuitamente:

1. Faça fork ou clone este repositório no seu GitHub
2. Acesse [share.streamlit.io](https://share.streamlit.io)
3. Conecte sua conta do GitHub
4. Selecione este repositório e o arquivo `app.py`
5. Clique em "Deploy"

O recrutador poderá testar pelo link público, com dados fictícios já carregados.

---

## 9. Diferença para a versão Delphi VCL

| Item | Delphi VCL (protótipo original) | Web Streamlit (esta versão) |
|------|--------------------------------|------------------------------|
| Plataforma | Windows desktop (não compilado) | Navegador (qualquer SO) |
| Compilação | Não compilado (projeto de portfólio) | Python (sem compilação) |
| Banco | SQLite ao lado do .exe | SQLite ao lado do app.py |
| Regras de negócio | Definidas | Idênticas |
| Critério de aceite | Definido | Verificado |

---

## 10. Licença / uso

Projeto de portfólio. Livre para estudo e referência. Se utilizar em produção, revise os prazos da tabela `config` com o contrato e a orientação jurídica da empresa.