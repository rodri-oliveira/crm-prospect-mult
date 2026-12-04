"""Portfolio rules tested against real SQLite and Flask routes, with synthetic data."""
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import urlsplit, parse_qs

import pytest
import database
from domain.repositories.lead_repository import LeadFilters
from domain.lead_classification import TEMPERATURE_STATUSES
from infrastructure.repositories.lead_search import search_leads
from infrastructure.repositories.sqlite_lead_repository import SqliteLeadRepository
from infrastructure.repositories.sqlite_prospeccao_repository import SqliteProspeccaoRepository
from application.leads.add_contato import AddLeadContatoRequest, add_lead_contato_with_repo
from application.prospeccao.update_status import UpdateProspecctionStatusRequest, update_prospecction_status_with_repo
from .conftest import csrf

NOW = datetime(2026, 12, 4, 14, 0)


def lead(**values):
    data = {'nome_loja':'Loja sintética', 'status':'Novo Lead', 'data_criacao':'2026-11-01 10:00:00', **values}
    with database.get_db_connection() as conn:
        keys=','.join(data)
        return conn.execute(f"INSERT INTO leads ({keys}) VALUES ({','.join('?' for _ in data)})",list(data.values())).lastrowid


def contact(lid, **values):
    data={'lead_id':lid,'tipo_contato':'Ligação','resultado':'Não atendeu','data':'2026-12-04 10:00:00',**values}
    with database.get_db_connection() as conn:
        return conn.execute(f"INSERT INTO contatos ({','.join(data)}) VALUES ({','.join('?' for _ in data)})",list(data.values())).lastrowid


def search(crm, **values):
    return search_leads(LeadFilters(**values),crm[1],now=NOW)


def ids(result):
    return [row['id'] for row in result.rows]


@pytest.mark.parametrize('temperature,status',[(t,s) for t,ss in TEMPERATURE_STATUSES.items() for s in ss])
def test_temperature_follows_commercial_stage(crm, temperature, status):
    lid=lead(status=status)
    # Unanswered attempts and age alone do not change the current commercial stage.
    contact(lid)
    assert search(crm,status='todos').rows[0]['temperatura']==temperature
    assert ids(search(crm,status='todos',temperatura=temperature))==[lid]


@pytest.mark.parametrize('status',['Novo Lead','Sem contato','Enviado Portfólio Whats','Enviado Portfólio por E-mail','Não analisou ainda o material','Cliente ativo'])
def test_no_assumed_interest_or_customer_without_sale(crm,status):
    lead(status=status)
    assert search(crm).rows[0]['temperatura']=='sem_avaliacao'


def test_active_customer_requires_current_stage_and_sale(crm):
    lid=lead(status='Cliente ativo')
    with database.get_db_connection() as conn:
        conn.execute("INSERT INTO pedidos (lead_id,data_pedido,valor_total) VALUES (?,?,?)",(lid,'2026-12-01',100))
    assert ids(search(crm,temperatura='cliente'))==[lid]
    with database.get_db_connection() as conn:conn.execute("UPDATE leads SET status='Em negociação' WHERE id=?",(lid,))
    assert search(crm).rows[0]['temperatura']=='quente'


def test_manual_conversion_interest_and_negotiation_are_distinct(crm):
    repo=SqliteProspeccaoRepository()
    for stage,heat,cnpj in [('Não contatado','sem_avaliacao',None),('Interessado','morno','11222333000181'),('Em negociação','quente','11444777000161')]:
        pid=repo.add({'nome_loja':stage,'cnpj':cnpj,'segmento':'Lojas de carros'})[0]
        if stage=='Não contatado':lid=repo.converter_para_lead(pid)
        else:
            assert update_prospecction_status_with_repo(UpdateProspecctionStatusRequest(pid,stage,None,None,None),repo).ok
            assert not repo.get_by_id(pid)['convertido_lead_id']
            lid=repo.converter_para_lead(pid,stage)
        assert search(crm,busca=stage).rows[0]['temperatura']==heat
        assert lid


def test_price_request_sets_stage_and_survives_unanswered_attempt(crm):
    lid=lead();repo=SqliteLeadRepository()
    for result in ['Pediu preço','Não atendeu','Caixa postal']:
        assert add_lead_contato_with_repo(AddLeadContatoRequest(lid,'Ligação',result,None,None,None),repo).ok
        assert repo.get_by_id(lid)[0]['status']=='Pediu preço'
        assert search(crm).rows[0]['temperatura']=='quente'


def test_combined_segment_location_temperature_and_contact_search(crm):
    wanted=lead(nome_loja='São José Veículos',cidade='Vitória',estado='ES',status='Interessado',responsavel='João',email='joao@example.test',telefone='(27) 3333-4567',whatsapp='+55 (27) 99999-1234',cnpj='55.222.333/0001-81')
    other=lead(nome_loja='São José Veículos',cidade='Vitória',estado='ES',status='Interessado')
    with database.get_db_connection() as conn:
        conn.executemany('INSERT INTO segmentos_loja (lead_id,segmento) VALUES (?,?)',[(wanted,'Lojas de carros'),(wanted,'Lojas de carros'),(wanted,'Acessórios de informática'),(other,'Acessórios de informática')])
    query=dict(segmento='lojas de carros',cidade='vitoria',estado='es',temperatura='morno')
    result=search(crm,**query)
    assert ids(result)==[wanted] and result.total==1
    assert result.rows[0]['segmentos'].count('Lojas de carros')==1
    for term in ['sao jose','joao','joao@example.test','+55 (27) 99999-1234','27 3333-4567','55.222.333/0001-81']:
        assert ids(search(crm,**query,busca=term))==[wanted]
    assert ids(search(crm,segmento='__sem_segmento__'))==[]
    blank=lead()
    assert ids(search(crm,segmento='__sem_segmento__'))==[blank]
    for term in ['---',"' OR 1=1 --",'%']:
        assert search(crm,busca=term).total==0


def test_period_is_inclusive_and_last_contact_is_deterministic(crm):
    lid=lead(data_criacao='2026-11-01 23:59:59')
    contact(lid,data='2026-12-01 12:00:00',observacao='older')
    contact(lid,data='2026-12-04 13:00:00',observacao='first')
    contact(lid,data='2026-12-04 13:00:00',observacao='latest tie')
    assert ids(search(crm,data_inicio='2026-11-01',data_fim='2026-11-01'))==[lid]
    assert not ids(search(crm,data_inicio='2026-12-04'))
    result=search(crm,data_tipo='ultimo_contato',data_inicio='2026-12-04',data_fim='2026-12-04')
    assert ids(result)==[lid] and result.rows[0]['ultimo_observacao']=='latest tie'
    assert not ids(search(crm,data_tipo='ultimo_contato',data_fim='2026-12-01'))


def test_inactivity_uses_latest_contact_or_creation_without_cooling(crm):
    old=lead(status='Interessado');recent=lead(data_criacao='2026-12-03');contacted=lead(status='Em negociação')
    contact(contacted,data='2026-12-03 10:00:00')
    assert set(ids(search(crm,atividade='sem_contato')))=={old,recent}
    for days in ['7','15','30']:
        assert ids(search(crm,atividade=days))==[old]
    assert search(crm,atividade='30').rows[0]['temperatura']=='morno'


def test_pending_returns_remain_visible_and_priority_matches_deadlines(crm):
    cold=lead(status='Sem interesse');overdue=lead();soon=lead();nohour=lead();closed=lead();hot=lead(status='Em negociação')
    for lid,day,hour,done in [(cold,'2026-12-03','10:00',0),(overdue,'2026-12-04','13:59',0),(soon,'2026-12-04','14:16',0),(nohour,'2026-12-04',None,0),(closed,'2026-12-03','10:00',1)]:
        contact(lid,data_retorno=day,hora_retorno=hour,retorno_encerrado=done)
    assert set(ids(search(crm)))=={overdue,soon,nohour,closed,hot}
    assert ids(search(crm,retorno='atrasados'))==[overdue]
    assert ids(search(crm,retorno='proximos'))==[soon]
    assert set(ids(search(crm,retorno='hoje')))=={overdue,soon,nohour}
    assert set(ids(search(crm,retorno='sem')))=={closed,hot}
    assert ids(search(crm,ordenar='prioridade'))[:3]==[overdue,soon,hot]
    assert set(ids(search(crm,status='todos')))=={cold,overdue,soon,nohour,closed,hot}
    assert ids(search(crm,status='todos',temperatura='frio'))==[cold]


class Links(HTMLParser):
    def __init__(self,html):
        super().__init__();self.links=[];self.ids=[];self.feed(html)
    def handle_starttag(self,tag,attrs):
        attr=dict(attrs)
        if tag=='a':self.links.append(attr)
        if tag=='li' and 'data-lead-id' in attr:self.ids.append(int(attr['data-lead-id']))


def test_300_leads_paginate_without_duplicates_and_preserve_filters(crm,browser):
    with database.get_db_connection() as conn:
        conn.executemany("INSERT INTO leads (nome_loja,status,data_criacao) VALUES (?,'Interessado','2026-12-01')",[(f'Veículos {n}',) for n in range(301)])
        conn.execute("INSERT INTO segmentos_loja (lead_id,segmento) SELECT id,'Lojas de carros' FROM leads")
    first=search(crm);second=search(crm,page=2)
    assert (first.total,first.pages,len(first.rows))==(301,13,25)
    assert ids(first)==list(range(301,276,-1))
    assert not set(ids(first)) & set(ids(second))
    assert search(crm,page=999).page==13
    assert len(search(crm,por_pagina=100).rows)==100
    url='/leads?segmento=Lojas+de+carros&temperatura=morno&estado=&page=2'
    response=browser.get(url);assert response.status_code==200
    html=response.get_data(as_text=True);links=Links(html)
    assert len(links.ids)==25 and links.ids==ids(second)
    next_url=next(a['href'] for a in links.links if a.get('rel')=='next')
    params=parse_qs(urlsplit(next_url).query)
    assert params['page']==['3'] and params['temperatura']==['morno'] and params['segmento']==['Lojas de carros']
    detail_url=next(a['href'] for a in links.links if a['href'].startswith('/leads/') and 'voltar=' in a['href'])
    return_url=parse_qs(urlsplit(detail_url).query)['voltar'][0]
    detail=browser.get(detail_url).get_data(as_text=True)
    assert return_url in [a['href'] for a in Links(detail).links]
    lid=links.ids[0]
    response=browser.post(f'/leads/{lid}/update',data={'csrf_token':csrf(browser),'nome_loja':'Editada','voltar':return_url})
    assert parse_qs(urlsplit(response.location).query)['voltar']==[return_url]
    response=browser.get('/leads?busca=NENHUMA&page=99')
    assert response.status_code==200 and 'Nenhum lead corresponde' in response.get_data(as_text=True)
    assert not Links(response.get_data(as_text=True)).ids


@pytest.mark.parametrize('query',['data_inicio=2026-12-10&data_fim=2026-12-01','data_inicio=invalida','temperatura=xx','ordenar=drop','por_pagina=500','page=abc','retorno=xx'])
def test_invalid_filters_are_rejected_without_server_error(crm,browser,query):
    assert browser.get('/leads?'+query).status_code==400


def test_return_url_cannot_redirect_off_site(crm,browser):
    lid=lead()
    response=browser.get(f'/leads/{lid}?voltar=https://example.test/leads')
    assert response.status_code==200
    assert not any(a.get('href','').startswith('https://example.test') for a in Links(response.get_data(as_text=True)).links)
