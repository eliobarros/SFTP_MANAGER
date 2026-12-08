# SFTP ESAQ Manager

## 🎯 Objetivo

Aplicação desktop para:

- Inventariar arquivos em servidor SFTP (recursivo)
- Classificar arquivos a partir da nomenclatura
- Permitir busca com filtros avançados
- Realizar download seletivo ou em lote
- Exportar dados para Excel

---

## 🧱 Arquitetura

O projeto é modular, dividido em:

- config.py → gerenciamento de credenciais
- sftp_client.py → conexão SFTP (paramiko)
- inventory.py → inventário multithread
- parser.py → extração de metadados do nome do arquivo
- db.py → persistência SQLite
- search.py → consultas com filtros
- download.py → download de arquivos
- gui/ → interface gráfica (Tkinter)

---

## ⚙️ Regras de Negócio

### 📌 1. Nomenclatura dos arquivos (CRÍTICO)

Os metadados são extraídos exclusivamente do nome do arquivo.

Exemplo:
BASE_PROCESSADA_SMP_IND4aIND7_122025_CLARO.csv.zip

Interpretação:
- Serviço: SMP
- Tipo: PROCESSADO
- Subtipo: BASE
- Indicadores: IND4 até IND7
- Data: 12/2025
- Prestadora: CLARO

⚠️ NÃO alterar essa lógica sem validação.

---

### 📌 2. Inventário

- Deve ser recursivo (todos subdiretórios)
- Deve ser multithread
- Cada thread usa uma conexão SFTP própria (paramiko não é thread-safe)

---

### 📌 3. Cache

- Baseado em SQLite
- Arquivos são armazenados com metadados
- Dados pós-2025 podem mudar → devem ser reprocessados

---

### 📌 4. Busca

Filtros disponíveis:

- Serviço: STFC, SMP, SCM, SeAC, Múltiplo
- Tipo: Coletado, Processado, Agregado
- Subtipo: Rawdata, Assinante, Inventário, Base
- Prestadora (multi)
- Ano (multi)
- Mês (multi)
- Indicadores (texto parcial)

### 📌 Classificação de tabelas

O inventário identifica o tipo e o nome da tabela com base no diretório SFTP e na
máscara do nome do arquivo. O catálogo em `table_catalog.json` contém as
classificações Processada, Agregada, Indicador e Indices_Selos. Os campos são
persistidos no cache, exibidos nos resultados e exportados; a atualização do
cache existente é feita automaticamente na primeira inicialização.

---

### 📌 5. Download

- Deve permitir:
  - 1 arquivo
  - múltiplos arquivos
  - todos os resultados filtrados
- A interface informa o arquivo atual e o percentual transferido.
- Downloads usam um limite configurável de 1 a 16 conexões SFTP simultâneas, exibindo velocidade agregada e conexões ativas.
- Cada arquivo pode ser dividido em até 16 seções paralelas; a configuração padrão de teste é 4 seções por arquivo.
- O botão Pausar preserva arquivos temporários `.part`; Retomar continua do byte já recebido, inclusive após fechar e abrir o aplicativo.
- A fila de downloads é persistida em `download_queue.json`; ao iniciar novamente, os lotes pendentes são retomados automaticamente.
- A aba Fila de Downloads exibe status por arquivo, tamanho, velocidade, conexões, progresso individual e progresso geral.
- A fila possui controles globais e controles por arquivo para pausar, retomar ou cancelar downloads.
- Após a transferência, cada arquivo passa por conferência de tamanho e recebe o status `Conferido`.
- Ao terminar cada arquivo, o tamanho local é comparado ao tamanho informado pelo servidor. Falhas são repetidas automaticamente até 3 tentativas.
- A união só pode combinar CSVs com os mesmos campos, na mesma ordem.
  Layouts diferentes são gravados em arquivos unificados separados.

### 📊 Painel BI lateral

A lateral da aba Busca resume os resultados atuais: quantidade e volume analisados,
modificação mais recente e distribuições por ano e serviço. O painel acompanha os
filtros da busca e usa os resultados exibidos, limitados a 50.000 registros.

---

## ⚠️ Restrições Técnicas

- NÃO usar a mesma conexão SFTP em múltiplas threads
- NÃO carregar toda a base em memória (usar SQL)
- NÃO simplificar parsing dos nomes

---

## 🚀 Execução

```bash
pip install -r requirements.txt
python main.py
```

📦 Dependências
- paramiko
- pandas
- python-dotenv
- openpyxl

🧠 Roadmap
- Cache incremental inteligente
- Agrupamento de indicadores
