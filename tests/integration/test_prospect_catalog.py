"""The registration, list actions, map selector and filters share actual values."""
from html.parser import HTMLParser
import json
import re
from urllib.parse import parse_qs, urlsplit

import pytest
import database
from domain.prospect_catalog import PROSPECT_SEGMENTS, PROSPECT_STATUSES
from infrastructure.repositories.sqlite_prospeccao_repository import SqliteProspeccaoRepository
from .conftest import csrf


class Controls(HTMLParser):
    def __init__(self,text):
        super().__init__();self.selected=None;self.selects={};self.inputs=[];self.feed(text)
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=='select':
            self.selected=attrs.get('id') or attrs.get('name');self.selects[self.selected]=[]
        elif tag=='option' and self.selected:self.selects[self.selected].append(attrs.get('value',''))
        elif tag=='input':self.inputs.append(attrs)
    def handle_endtag(self,tag):
        if tag=='select':self.selected=None


def test_all_controls_use_the_same_catalog(crm,browser):
    pid=SqliteProspeccaoRepository().add({'nome_loja':'Catálogo','segmento':'Lojas de carros'})[0]
    text=browser.get('/prospeccao?periodo=todos').get_data(as_text=True);controls=Controls(text)
    initial=[x for x in controls.selects['status_prospeccao'] if x]
    status_filter=[x['value'] for x in controls.inputs if 'status-checkbox' in x.get('class','')]
    card=re.search(r'data-prospect-statuses="'+str(pid)+r'"[\s\S]*?</div>',text).group()
    actions=[x['value'] for x in Controls(card).inputs if x.get('name')=='status']
    assert initial==status_filter==actions==list(PROSPECT_STATUSES)
    registered_segments=[x['value'] for x in controls.inputs if x.get('name')=='segmento']
    filtered_segments=[x for x in controls.selects['filter-segmento'] if x not in ('','__sem_segmento__')]
    map_catalog=json.loads(re.search(r'<script id="prospect-catalog"[^>]*>([\s\S]*?)</script>',text).group(1))
    assert registered_segments==filtered_segments==map_catalog['segmentos']==list(PROSPECT_SEGMENTS)
    assert 'Convertido em Lead' not in initial


@pytest.mark.parametrize('status',PROSPECT_STATUSES)
def test_initial_status_is_findable_and_list_action_keeps_same_value(crm,browser,status):
    response=browser.post('/api/prospeccao/rascunho/novo',json={
        'nome_loja':'Cadastro '+status,'segmento':'Lojas de carros','status_prospeccao':status,
        'cidade':'Vitória','estado':'ES','data_retorno':'2027-01-15' if status=='Pediu para retornar' else None,
        'hora_retorno':'10:00' if status=='Pediu para retornar' else None,
    },headers={'X-CSRF-Token':csrf(browser)})
    assert response.status_code==200,response.get_data(as_text=True)
    pid=response.get_json()['id'];repo=SqliteProspeccaoRepository()
    assert repo.get_by_id(pid)['status_prospeccao']==status
    assert not repo.get_by_id(pid)['convertido_lead_id']
    params={'status':status,'periodo':'todos','arquivados':'1','segmento':'Lojas de carros','cidade':'vitoria','estado':'ES'}
    filtered=browser.get('/prospeccao',query_string=params).get_data(as_text=True)
    assert 'Cadastro '+status+'</h4>' in filtered
    response=browser.post(f'/prospeccao/rascunho/{pid}/status',data={
        'status':status,'csrf_token':csrf(browser),
        'data_retorno':'2027-01-15' if status=='Pediu para retornar' else '',
        'hora_retorno':'10:00' if status=='Pediu para retornar' else '',
    })
    assert response.status_code==302
    assert repo.get_by_id(pid)['status_prospeccao']==status


@pytest.mark.parametrize('segment',PROSPECT_SEGMENTS)
def test_every_registered_segment_is_filterable(crm,browser,segment):
    response=browser.post('/api/prospeccao/rascunho/novo',json={'nome_loja':'Loja de teste','segmento':segment,'cidade':'Vitória','estado':'ES','telefone':'2732221234'},headers={'X-CSRF-Token':csrf(browser)})
    assert response.status_code==200
    result=SqliteProspeccaoRepository().list_by_filters(segmento=segment,estado='ES',cidade='vitoria',tipo_telefone='Fixo',status='Não contatado')
    assert len(result)==1 and result[0]['id']==response.get_json()['id']


def test_segment_is_exact_with_multiple_values_and_old_values_remain_available(crm,browser):
    repo=SqliteProspeccaoRepository()
    a=repo.add({'nome_loja':'Ambos','segmento':'Informática, Pet'})[0]
    repo.add({'nome_loja':'Médio','segmento':'Informática (Médio Porte)'})
    with database.get_db_connection() as conn:
        conn.execute("INSERT INTO prospeccao_temp (nome_loja,segmento,status_prospeccao) VALUES ('Legado','Segmento antigo','Status antigo')")
    assert [r['id'] for r in repo.list_by_filters(segmento='informatica')]==[a]
    assert [r['id'] for r in repo.list_by_filters(segmento='Pet')]==[a]
    text=browser.get('/prospeccao?periodo=todos&segmento=Pet&status=Não+contatado').get_data(as_text=True)
    controls=Controls(text)
    assert 'Segmento antigo' in controls.selects['filter-segmento']
    assert any(x.get('value')=='Status antigo' and 'status-checkbox' in x.get('class','') for x in controls.inputs)


def test_contact_types_and_all_filters_combine_with_matching_counters(crm,browser):
    repo=SqliteProspeccaoRepository()
    with database.get_db_connection() as conn:
        for name,segment,status,uf,day,phone,wa in [
            ('Alvo','Pet, Informática','Pediu preço','ES','2026-12-01','2732221234','2732221234'),
            ('Outro segmento','Informática (Médio Porte)','Pediu preço','ES','2026-12-01','2732221234','2732221234'),
            ('Outro status','Pet','Não contatado','ES','2026-12-01','2732221234','2732221234'),
            ('Outra UF','Pet','Pediu preço','SP','2026-12-01','2732221234','2732221234'),
            ('Outra data','Pet','Pediu preço','ES','2026-11-01','2732221234','2732221234'),
            ('Sem WhatsApp','Pet','Pediu preço','ES','2026-12-01','2732221234',None),
        ]:
            conn.execute('''INSERT INTO prospeccao_temp(nome_loja,segmento,status_prospeccao,estado,cidade,data_prospeccao,telefone,whatsapp)
                            VALUES (?,?,?,?,'Vitória',?,?,?)''',(name,segment,status,uf,day,phone,wa))
    filters=dict(segmento='Pet',status='Pediu preço',estado='ES',cidade='vitoria',telefone='32221234',tipo_telefone='WhatsApp')
    rows=repo.list_by_filters(**filters,data_inicio='2026-12-01',data_fim='2026-12-01')
    summary=repo.get_summary('2026-12-01','2026-12-01',**filters)
    assert [r['nome_loja'] for r in rows]==['Alvo']
    assert summary.total==sum(summary.por_status.values())==1
    text=browser.get('/prospeccao',query_string={**filters,'data_inicio':'2026-12-01','data_fim':'2026-12-01'}).get_data(as_text=True)
    assert 'Alvo</h4>' in text and 'Sem WhatsApp</h4>' not in text
    assert 'WhatsApp informado' in text
    assert browser.get('/prospeccao?tipo_telefone=Inválido').status_code==400


def test_lead_only_stage_cannot_be_saved_as_prospect(crm,browser):
    repo=SqliteProspeccaoRepository();pid=repo.add({'nome_loja':'Teste'})[0]
    response=browser.post('/api/prospeccao/rascunho/novo',json={'nome_loja':'Inválido','status_prospeccao':'Novo Lead'},headers={'X-CSRF-Token':csrf(browser)})
    assert response.status_code==400
    response=browser.post(f'/prospeccao/rascunho/{pid}/status',data={'status':'Cliente ativo','csrf_token':csrf(browser)})
    assert 'erro' in parse_qs(urlsplit(response.location).query)
    assert repo.get_by_id(pid)['status_prospeccao']=='Não contatado'
