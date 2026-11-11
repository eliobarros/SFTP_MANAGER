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

---

### 📌 5. Download

- Deve permitir:
  - 1 arquivo
  - múltiplos arquivos
  - todos os resultados filtrados
- A união só pode combinar CSVs com os mesmos campos, na mesma ordem.
  Layouts diferentes são gravados em arquivos unificados separados.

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
- Painel BI lateral
- Barra de progresso de download
- Agrupamento de indicadores
