import re
import os

SERVICOS = ["MÚLTIPLO", "SCM", "SEAC", "SMP", "STFC"]
TIPOS = ["AGREGADO", "COLETADO", "PROCESSADO"]
SUBTIPOS = ["ASSINANTE", "COBERTURA", "COLETORES", "INVENTARIO", "NÃO_PROCESSADO", "RAWDATA", "WEBSPEEDTEST"]
ANOS = [str(a) for a in range(2020, 2027)]
MESES = [f"{m:02d}" for m in range(1, 13)]

EMPRESAS = [
    "abrtelecom", "algar", "anatel", "blinktelecom", "brsuper", "claro", 
    "esaq", "gbonline", "ligga", "mobtelecom", "nextel", "nio", 
    "oi", "proxxima", "sky", "tcm_telecom", "tim", "unifique", 
    "valenet", "vivo", "vtal", "wgo"
]

def parse_nome(nome, caminho=""):
    # Normalização para comparação (maiúsculo e sem acentos nos termos chave se necessário)
    n_clean = nome.upper()
    c_clean = caminho.upper()
    
    # --- Parte 1: Estrutura de Diretórios ---
    # Quebramos o caminho em partes (ignora a raiz vazia)
    # Suporta tanto barras normais quanto invertidas caso venha de sistemas diferentes
    path_parts = [p.strip().upper() for p in caminho.replace('\\', '/').split('/') if p.strip()]
    
    # 1.1 Prestadora
    empresa_lookup = {e.upper(): e for e in EMPRESAS}
    prest = None
    if path_parts:
        first_part = path_parts[0]
        prest = empresa_lookup.get(first_part)
    
    # 1.2 Servico (Remove acento para busca se necessário, mas comparamos literal)
    servico = next((s for s in SERVICOS if s.upper() in path_parts), None)
    if not servico:
        # Tenta sem acento
        servico = next((s for s in SERVICOS if s.upper().replace('Ú', 'U') in path_parts), None)
    
    # 1.3 Ano e Mes
    ano = None
    mes = None

    # Estratégia 1: Estrutura de diretórios hierárquica (.../YYYY/semestre/mes/dia/...)
    # O segmento i+1 é o semestre (dispensável); o mês real está em i+2.
    for i, part in enumerate(path_parts):
        if part in ANOS:
            ano = part
            if i + 2 < len(path_parts) and path_parts[i + 2] in MESES:
                mes = path_parts[i + 2]
            break

    # Estratégia 2: Ano genérico no caminho (fallback)
    if not ano:
        ano = next((a for a in ANOS if a in path_parts), None)

    # Estratégia 3: Mês pelo Nome do Arquivo (fallback caso não encontrado no caminho)
    # Padrão: _MMYYYY_ (ex: _022026_CLARO)
    if not mes:
        mes_match = re.search(r'_(\d{2})(20\d{2})', n_clean)
        if mes_match and mes_match.group(1) in MESES:
            mes = mes_match.group(1)
            if not ano and mes_match.group(2) in ANOS:
                ano = mes_match.group(2)

    # Padrão alternativo: _MM_ isolado no nome
    if not mes:
        mes_match = re.search(r'_(\d{2})_', n_clean)
        if mes_match and mes_match.group(1) in MESES:
            mes = mes_match.group(1)

    # Estratégia 4: Ano pelo nome do arquivo (fallback final)
    if not ano:
        ano_match = re.search(r'(20\d{2})', n_clean)
        if ano_match and ano_match.group(1) in ANOS:
            ano = ano_match.group(1)
    
    # 1.5 Tipo
    tipo = next((t for t in TIPOS if t in path_parts), None)
    
    # 1.6 Subtipo
    subtipo = next((s for s in SUBTIPOS if s.replace('_', ' ') in [p.replace('_', ' ') for p in path_parts]), None)
    if not subtipo:
        # Tenta busca simples
        subtipo = next((s for s in SUBTIPOS if s.replace('_', '') in [p.replace('_', '') for p in path_parts]), None)

    # --- Parte 2: Nome do Arquivo ---
    
    # 2.1 Base
    base = None
    if "_INDICES_" in n_clean or "_INDICES_" in c_clean:
        base = "indice"
    elif "AGREGADA" in n_clean or "AGREGADA" in c_clean:
        base = "agregada"
    elif "INDICADOR" in n_clean or "INDICADOR" in c_clean:
        base = "indicador"
    elif "PROCESSADA" in n_clean or "PROCESSADA" in c_clean:
        base = "processada"
    
    # 2.2 Granularidade
    gran = None
    if "_UF_" in n_clean or "_UF_" in c_clean or "_ESTADUAL_" in n_clean or "_ESTADUAL_" in c_clean:
        gran = "estadual"
    elif "_MUNICIPAL_" in n_clean or "_MUNICIPAL_" in c_clean or "_M_" in n_clean or "_M_" in c_clean:
        gran = "municipal"
    elif "_NACIONAL_" in n_clean or "_NACIONAL_" in c_clean:
        gran = "nacional"
    elif "_ZONA_" in n_clean or "_ZONA_" in c_clean or "_Z_" in n_clean or "_Z_" in c_clean:
        gran = "zona"
    elif "CELULA" in n_clean or "CELULA" in c_clean:
        gran = "celula"
    
    # 2.3 Janela e Indicadores
    janela = None
    inds_list = []
    
    # IND1aIND3
    if "IND1AIND3" in n_clean:
        inds_list.extend(["IND1", "IND2", "IND3"])
    
    # IND4aIND7 (com ou sem SJ)
    if "IND4AIND7" in n_clean:
        inds_list.extend(["IND4", "IND5", "IND6", "IND7"])
        if "IND4AIND7_SJ" in n_clean:
            janela = "Não"
        else:
            janela = "Sim"
    
    # Outros indicadores individuais
    rest_inds = re.findall(r'(IND8|IND9|INF2|INF8)', n_clean)
    inds_list.extend(rest_inds)
    
    # Remove duplicatas mantendo ordem
    inds_list = list(dict.fromkeys(inds_list))
    indicadores = ",".join(inds_list) if inds_list else None
    
    return servico, tipo, subtipo, prest, indicadores, ano, mes, base, gran, janela


def classify_selo(caminho):
    """Retorna uma classificação de selo baseada no nome do arquivo.
    Valores possíveis: 'SELO NACIONAL', 'SELO ESTADUAL', 'SELO MUNICIPAL', ou None.
    """
    try:
        if not caminho:
            return None
        name = os.path.basename(str(caminho)).upper()
    except Exception:
        return None

    if "SELO" in name and "NACIONAL" in name:
        return "SELO NACIONAL"
    if "SELO" in name and "ESTADUAL" in name:
        return "SELO ESTADUAL"
    if "SELO" in name and "MUNICIPAL" in name:
        return "SELO MUNICIPAL"
    return None
