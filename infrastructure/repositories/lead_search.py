"""Read-only portfolio search; EXISTS avoids duplicates for multi-segment leads."""
from contextlib import closing
from datetime import date, timedelta
import re
from database import get_db_connection
from domain.lead_classification import TEMPERATURE_STATUSES, TEMPERATURE_LABELS
from domain.repositories.lead_repository import LeadFilters, LeadSearchPage
from infrastructure.repositories.prospect_filters import register_filter_functions, search_text, phone_digits
from application.agendamentos.alerts import business_now

ACTIVITIES = ('', 'sem_contato', '7', '15', '30')
RETURNS = ('', 'sem', 'agendados', 'atrasados', 'hoje', 'proximos')
SORTS = {
    'recentes':'l.data_criacao DESC, l.id DESC',
    'antigos':'l.data_criacao ASC, l.id ASC',
    'nome':'crm_text(l.nome_loja) ASC, l.id DESC',
    'contato_antigo':'COALESCE(l.ultimo_contato_data,l.data_criacao) ASC, l.id DESC',
    'contato_recente':'l.ultimo_contato_data DESC, l.id DESC',
    'prioridade':'''CASE WHEN l.prazo_retorno <= :agora THEN 0
                    WHEN l.prazo_retorno <= :limite THEN 1
                    WHEN l.temperatura='quente' THEN 2
                    WHEN l.temperatura='morno' THEN 3
                    WHEN l.temperatura='sem_avaliacao' THEN 4
                    WHEN l.temperatura='cliente' THEN 5 ELSE 6 END,
                    COALESCE(l.ultimo_contato_data,l.data_criacao) ASC, l.id DESC''',
}


def validate_filters(filters):
    if filters.data_tipo not in ('cadastro','ultimo_contato'):
        raise ValueError('Selecione Cadastro ou Último contato para o período.')
    for value in (filters.data_inicio,filters.data_fim):
        if value:
            try:date.fromisoformat(value)
            except (ValueError,TypeError):raise ValueError('Informe datas válidas para o período.')
    if filters.data_inicio and filters.data_fim and filters.data_inicio > filters.data_fim:
        raise ValueError('A data inicial deve ser anterior ou igual à data final.')
    if filters.temperatura and filters.temperatura not in TEMPERATURE_LABELS:
        raise ValueError('Temperatura inválida.')
    if filters.atividade not in ACTIVITIES or filters.retorno not in RETURNS:
        raise ValueError('Filtro de atividade ou retorno inválido.')
    if filters.ordenar not in SORTS or filters.por_pagina not in (25,50,100):
        raise ValueError('Ordenação ou tamanho de página inválido.')


def search_leads(filters: LeadFilters, db_path, now=None):
    validate_filters(filters)
    now=now or business_now()
    params={'agora':now.strftime('%Y-%m-%d %H:%M:%S'),
            'limite':(now+timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S')}
    def bind(value):
        name=f'p{len(params)}';params[name]=value;return ':'+name
    heat=["WHEN crm_text(b.status) = 'cliente ativo' AND b.venda_registrada THEN 'cliente'"]
    for temperature,statuses in TEMPERATURE_STATUSES.items():
        keys=','.join(bind(search_text(s)) for s in statuses)
        heat.append(f"WHEN crm_text(b.status) IN ({keys}) THEN '{temperature}'")
    cte='''WITH base AS (
        SELECT l.*, c.tipo_contato AS ultimo_tipo_contato, c.resultado AS ultimo_resultado,
               c.observacao AS ultimo_observacao, c.data AS ultimo_contato_data,
               r.data_retorno, r.hora_retorno,
               CASE WHEN r.data_retorno IS NOT NULL THEN
                   datetime(r.data_retorno || ' ' || COALESCE(NULLIF(trim(r.hora_retorno),''),'23:59:59')) END AS prazo_retorno,
               EXISTS(SELECT 1 FROM pedidos p WHERE p.lead_id=l.id) AS venda_registrada,
               (SELECT group_concat(segmento,' · ') FROM (
                   SELECT DISTINCT trim(s.segmento) AS segmento FROM segmentos_loja s
                   WHERE s.lead_id=l.id AND trim(COALESCE(s.segmento,''))<>'' ORDER BY segmento
               )) AS segmentos
        FROM leads l
        LEFT JOIN contatos c ON c.id=(SELECT id FROM contatos WHERE lead_id=l.id ORDER BY datetime(data) DESC,id DESC LIMIT 1)
        LEFT JOIN contatos r ON r.id=(SELECT id FROM contatos WHERE lead_id=l.id
               AND NULLIF(trim(data_retorno),'') IS NOT NULL AND COALESCE(retorno_encerrado,0)=0
               ORDER BY id DESC LIMIT 1)
               AND COALESCE(l.status,'') NOT IN ('Sem interesse','Descartado','Já tem consultor atendendo')
    ), classified AS (SELECT b.*, CASE '''+' '.join(heat)+" ELSE 'sem_avaliacao' END AS temperatura FROM base b) "
    where=[]
    if filters.status and filters.status != 'todos':
        where.append('l.status='+bind(filters.status))
    elif filters.status != 'todos':
        where.append("COALESCE(l.status,'') NOT IN ('Sem interesse','Descartado','Já tem consultor atendendo')")
    if filters.segmento=='__sem_segmento__':
        where.append("NOT EXISTS(SELECT 1 FROM segmentos_loja s WHERE s.lead_id=l.id AND trim(COALESCE(s.segmento,''))<>'')")
    elif filters.segmento:
        where.append('EXISTS(SELECT 1 FROM segmentos_loja s WHERE s.lead_id=l.id AND crm_text(trim(s.segmento))='+bind(search_text(filters.segmento))+')')
    if filters.temperatura:where.append('l.temperatura='+bind(filters.temperatura))
    if filters.cidade:where.append('instr(crm_text(l.cidade),'+bind(search_text(filters.cidade))+')>0')
    if filters.estado:where.append('upper(trim(l.estado))='+bind(filters.estado.upper()))
    query=filters.busca.strip()
    if query:
        if re.fullmatch(r'[\d\s()+.\-/]+',query):
            digits=phone_digits(query)
            # CNPJ uses the original digits (55 can be part of its prefix).
            cnpj_digits=re.sub(r'\D','',query)
            if digits:
                where.append('(instr(crm_phone(l.telefone),'+bind(digits)+')>0 OR instr(crm_phone(l.whatsapp),'+bind(digits)+')>0 OR instr(replace(replace(replace(COALESCE(l.cnpj,\'\'),\'.\',\'\'),\'/\',\'\'),\'-\',\'\'),'+bind(cnpj_digits)+')>0)')
            else:
                where.append('0=1')
        else:
            for token in search_text(query).split():
                where.append("instr(crm_text(COALESCE(l.nome_loja,'') || ' ' || COALESCE(l.responsavel,'') || ' ' || COALESCE(l.email,'')),"+bind(token)+')>0')
    date_column='l.data_criacao' if filters.data_tipo=='cadastro' else 'l.ultimo_contato_data'
    if filters.data_inicio:where.append(f'date({date_column})>='+bind(filters.data_inicio))
    if filters.data_fim:where.append(f'date({date_column})<='+bind(filters.data_fim))
    if filters.atividade=='sem_contato':where.append('l.ultimo_contato_data IS NULL')
    elif filters.atividade:
        cutoff=(now.date()-timedelta(days=int(filters.atividade))).isoformat()
        where.append('date(COALESCE(l.ultimo_contato_data,l.data_criacao))<='+bind(cutoff))
    if filters.retorno=='sem':where.append('l.data_retorno IS NULL')
    elif filters.retorno=='agendados':where.append('l.data_retorno IS NOT NULL')
    elif filters.retorno=='atrasados':where.append('l.prazo_retorno<=:agora')
    elif filters.retorno=='hoje':where.append('date(l.data_retorno)='+bind(now.date().isoformat()))
    elif filters.retorno=='proximos':where.append('l.prazo_retorno>:agora AND l.prazo_retorno<=:limite')
    clause=' AND '.join(where) or '1=1'
    with closing(get_db_connection(db_path)) as conn:
        register_filter_functions(conn)
        conn.execute('BEGIN')
        total=conn.execute(cte+'SELECT COUNT(*) FROM classified l WHERE '+clause,params).fetchone()[0]
        pages=max(1,(total+filters.por_pagina-1)//filters.por_pagina)
        page=min(max(1,filters.page),pages)
        params.update(limit=filters.por_pagina,offset=(page-1)*filters.por_pagina)
        rows=[dict(row) for row in conn.execute(cte+'SELECT l.* FROM classified l WHERE '+clause+' ORDER BY '+SORTS[filters.ordenar]+' LIMIT :limit OFFSET :offset',params)]
        options={
            'segmentos':[r[0] for r in conn.execute("SELECT DISTINCT trim(segmento) FROM segmentos_loja WHERE trim(COALESCE(segmento,''))<>'' ORDER BY 1")],
            'statuses':[r[0] for r in conn.execute("SELECT DISTINCT status FROM leads WHERE trim(COALESCE(status,''))<>'' ORDER BY 1")],
            'estados':[r[0] for r in conn.execute("SELECT DISTINCT upper(trim(estado)) FROM leads WHERE trim(COALESCE(estado,''))<>'' ORDER BY 1")],
            'cidades':[r[0] for r in conn.execute("SELECT DISTINCT trim(cidade) FROM leads WHERE trim(COALESCE(cidade,''))<>'' ORDER BY 1")],
        }
    return LeadSearchPage(rows,total,page,pages,filters.por_pagina,options)
