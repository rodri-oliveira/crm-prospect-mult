import json
import sqlite3

import pytest
import database
from domain.lead_classification import CONVERSION_STATUSES, temperature_for_status
from infrastructure.repositories.lead_qualification import REPAIR_KEY, repair_legacy_leads
from infrastructure.repositories.sqlite_lead_repository import SqliteLeadRepository
from infrastructure.repositories.sqlite_prospeccao_repository import SqliteProspeccaoRepository
from domain.repositories.lead_repository import LeadFilters
from application.prospeccao.convert_lead import convert_lead
from .conftest import csrf


def legacy(conn, status='Novo Lead', source=True, result='Solicitou portfólio', **fields):
    lid=conn.execute('INSERT INTO leads (nome_loja,status,cidade,estado,email,observacoes) VALUES (?,?,?,?,?,?)',
                     ('Legado',status,fields.get('cidade'),fields.get('estado'),'preservar@example.test','Manter observação')).lastrowid
    if source:
        conn.execute("INSERT INTO prospeccao_temp (nome_loja,convertido_lead_id,segmento,cidade,estado,status_prospeccao) VALUES (?,?,?,?,?,?)",
                     ('Origem',lid,'Lojas de carros','Vitória','ES','Interessado'))
    if result:
        conn.execute("INSERT INTO contatos (lead_id,tipo_contato,resultado,data) VALUES (?,'Prospecção',?,'2026-12-01')", (lid,result))
        conn.execute("INSERT INTO contatos (lead_id,tipo_contato,resultado,data) VALUES (?,'Ligação','Não atendeu','2026-12-02')", (lid,))
    return lid


def pending_legacy_repair():
    conn=database.get_db_connection()
    conn.execute('DELETE FROM crm_data_migrations WHERE name=?',(REPAIR_KEY,))
    conn.commit()
    return conn


def test_legacy_repair_populates_filters_from_exact_evidence_once(crm):
    conn=pending_legacy_repair()
    lid=legacy(conn);conn.commit()
    repair_legacy_leads(conn)
    lead,contacts,segments=SqliteLeadRepository().get_by_id(lid)
    assert (lead['status'],lead['cidade'],lead['estado'],segments)==('Solicitou portfólio','Vitória','ES',['Lojas de carros'])
    assert len(contacts)==2 and lead['email']=='preservar@example.test' and lead['observacoes']=='Manter observação'
    result=SqliteLeadRepository().search(LeadFilters(segmento='Lojas de carros',temperatura='morno',cidade='vitoria',estado='ES',status='Solicitou portfólio'))
    assert result.total==1 and result.rows[0]['id']==lid
    audit=conn.execute('SELECT * FROM crm_lead_repair_audit WHERE lead_id=?',(lid,)).fetchone()
    assert json.loads(audit['before_json'])['status']=='Novo Lead'
    assert json.loads(audit['after_json'])['status']=='Solicitou portfólio'
    conn.execute("UPDATE leads SET status='Novo Lead' WHERE id=?",(lid,));conn.commit()
    repair_legacy_leads(conn)
    assert conn.execute('SELECT status FROM leads WHERE id=?',(lid,)).fetchone()[0]=='Novo Lead'
    conn.close()


@pytest.mark.parametrize('status',['Em negociação','Sem interesse','Descartado','Já tem consultor atendendo','Cliente ativo'])
def test_repair_never_overrides_an_explicit_current_status(crm,status):
    conn=pending_legacy_repair();lid=legacy(conn,status=status,cidade='Mogi das Cruzes',estado='SP')
    conn.execute("INSERT INTO segmentos_loja (lead_id,segmento) VALUES (?,'Acessórios de informática')",(lid,));conn.commit()
    repair_legacy_leads(conn)
    lead,_,segments=SqliteLeadRepository().get_by_id(lid)
    assert (lead['status'],lead['cidade'],lead['estado'],segments)==(status,'Mogi das Cruzes','SP',['Acessórios de informática'])
    conn.close()


@pytest.mark.parametrize('result',['Sem interesse','Cliente ativo','Pediu para retornar','Outro texto','Cliente muito interessado no orçamento'])
def test_repair_does_not_close_activate_or_guess_from_notes(crm,result):
    conn=pending_legacy_repair();lid=legacy(conn,source=False,result=result);conn.commit();repair_legacy_leads(conn)
    row=conn.execute('SELECT * FROM leads WHERE id=?',(lid,)).fetchone()
    assert row['status']=='Novo Lead' and not row['cidade']
    conn.close()


def test_repair_rolls_back_data_audit_and_marker_on_failure(crm):
    conn=pending_legacy_repair();lid=legacy(conn);conn.commit()
    conn.execute("CREATE TRIGGER reject_repair BEFORE UPDATE ON leads BEGIN SELECT RAISE(ABORT,'test failure'); END")
    with pytest.raises(sqlite3.IntegrityError):repair_legacy_leads(conn)
    assert conn.execute('SELECT status FROM leads WHERE id=?',(lid,)).fetchone()[0]=='Novo Lead'
    assert not conn.execute('SELECT 1 FROM crm_data_migrations WHERE name=?',(REPAIR_KEY,)).fetchone()
    assert not conn.execute('SELECT 1 FROM crm_lead_repair_audit').fetchone()
    conn.close()


@pytest.mark.parametrize('stage',CONVERSION_STATUSES)
def test_explicit_conversion_carries_selected_stage_segments_and_temperature(crm,browser,stage):
    repo=SqliteProspeccaoRepository()
    pid=repo.add({'nome_loja':'Teste','cidade':'Vitória','estado':'ES','segmento':'Lojas de carros','status_prospeccao':'Enviado Portfólio Whats'})[0]
    response=browser.post(f'/prospeccao/rascunho/{pid}/converter',data={'etapa_lead':stage,'csrf_token':csrf(browser)})
    assert response.status_code==302 and response.location.startswith('/leads/')
    lid=repo.get_by_id(pid)['convertido_lead_id'];lead,contacts,segments=SqliteLeadRepository().get_by_id(lid)
    assert (lead['status'],lead['cidade'],lead['estado'],segments)==(stage,'Vitória','ES',['Lojas de carros'])
    assert any(c['tipo_contato']=='Conversão' and c['resultado']==stage for c in contacts)
    result=SqliteLeadRepository().search(LeadFilters(status=stage,temperatura=temperature_for_status(stage),segmento='Lojas de carros'))
    assert result.total==1
    # Double submit cannot duplicate or replace a later classification.
    SqliteLeadRepository().update_status(lid,'Envio de orçamento')
    assert convert_lead(pid,stage,repo)==lid
    assert SqliteLeadRepository().get_by_id(lid)[0]['status']=='Envio de orçamento'


def test_conversion_requires_stage_and_segment_without_mutating_source(crm,browser):
    repo=SqliteProspeccaoRepository();pid=repo.add({'nome_loja':'Sem classificação','segmento':''})[0]
    with database.get_db_connection() as conn:conn.execute("UPDATE prospeccao_temp SET segmento='' WHERE id=?",(pid,))
    for stage in ['', 'Cliente ativo','Frio','Sem interesse','Descartado','Já tem consultor atendendo','Interessado']:
        response=browser.post(f'/prospeccao/rascunho/{pid}/converter',data={'etapa_lead':stage,'csrf_token':csrf(browser)})
        assert response.status_code==302 and 'erro=' in response.location
        assert not repo.get_by_id(pid)['convertido_lead_id']


def test_detail_edit_updates_filter_fields_and_keeps_unsent_values(crm,browser):
    repo=SqliteLeadRepository();lid=repo.create({'nome_loja':'Teste','email':'keep@example.test','observacoes':'Manter','segmentos':['Informática']})
    response=browser.post(f'/leads/{lid}/update',data={'nome_loja':'Teste','cidade':'São Paulo','estado':'sp','segmentos_presentes':'1','segmentos':['Lojas de carros'],'csrf_token':csrf(browser)})
    assert response.status_code==302
    lead,_,segments=repo.get_by_id(lid)
    assert (lead['cidade'],lead['estado'],segments)==('São Paulo','SP',['Lojas de carros'])
    assert lead['email']=='keep@example.test' and lead['observacoes']=='Manter'
    assert repo.search(LeadFilters(segmento='Lojas de carros',cidade='sao paulo',estado='SP')).total==1
    html=browser.get(f'/leads/{lid}').get_data(as_text=True)
    assert 'name="segmentos"' in html and 'name="cidade"' in html and 'name="estado"' in html


def test_detail_update_is_atomic_when_segment_insert_fails(crm):
    repo=SqliteLeadRepository();lid=repo.create({'nome_loja':'Original','segmentos':['Lojas de carros']})
    with database.get_db_connection() as conn:
        conn.execute("CREATE TRIGGER fail_segment BEFORE INSERT ON segmentos_loja BEGIN SELECT RAISE(ABORT,'test failure'); END")
    with pytest.raises(sqlite3.IntegrityError):repo.update(lid,{'nome_loja':'Alterado','segmentos':['Acessórios de informática']})
    lead,_,segments=repo.get_by_id(lid)
    assert lead['nome_loja']=='Original' and segments==['Lojas de carros']


def test_requalification_requires_button_and_reuses_existing_lead(crm,browser):
    repo=SqliteProspeccaoRepository();leads=SqliteLeadRepository()
    pid=repo.add({'nome_loja':'Retomada','segmento':'Lojas de carros'})[0]
    lid=convert_lead(pid,'Interessado',repo)
    leads.update_status(lid,'Sem interesse');leads.devolver_para_prospeccao(lid)
    response=browser.post(f'/prospeccao/rascunho/{pid}/status',data={'status':'Interessado','csrf_token':csrf(browser)})
    assert response.status_code==302
    assert leads.get_by_id(lid)[0]['status']=='Sem interesse'
    html=browser.get('/prospeccao?periodo=todos').get_data(as_text=True)
    assert 'Retomar lead existente' in html and f'conversion-stage-{pid}' in html
    repo.agendar_retorno(pid,'2027-01-15','10:00')
    response=browser.post(f'/prospeccao/rascunho/{pid}/converter',data={'etapa_lead':'Em negociação','csrf_token':csrf(browser)})
    assert response.location.endswith(f'/leads/{lid}')
    current,contacts,_=leads.get_by_id(lid)
    assert current['status']=='Em negociação'
    assert any(c['resultado']=='Em negociação' and c['data_retorno']=='2027-01-15' and not c['retorno_encerrado'] for c in contacts)
    with database.get_db_connection() as conn:assert conn.execute('SELECT COUNT(*) FROM leads').fetchone()[0]==1


def test_multiple_origins_do_not_guess_missing_segment_or_location(crm):
    conn=pending_legacy_repair();lid=legacy(conn,result=None)
    conn.execute("INSERT INTO prospeccao_temp (nome_loja,convertido_lead_id,segmento,cidade,estado,status_prospeccao) VALUES ('Outra origem',?,'Informática','São Paulo','SP','Em negociação')",(lid,));conn.commit()
    repair_legacy_leads(conn)
    lead,_,segments=SqliteLeadRepository().get_by_id(lid)
    assert lead['status']=='Novo Lead' and not lead['cidade'] and not segments
    conn.close()


def test_conversion_and_lead_filters_render_the_same_stage_catalog(crm,browser):
    from html.parser import HTMLParser
    class Options(HTMLParser):
        def __init__(self,html,select_id):
            super().__init__();self.select_id=select_id;self.active=False;self.values=[];self.feed(html)
        def handle_starttag(self,tag,attrs):
            attrs=dict(attrs)
            if tag=='select':self.active=attrs.get('id')==self.select_id
            if tag=='option' and self.active:self.values.append(attrs.get('value',''))
        def handle_endtag(self,tag):
            if tag=='select':self.active=False
    pid=SqliteProspeccaoRepository().add({'nome_loja':'Comparar opções','segmento':'Lojas de carros'})[0]
    lead_options=Options(browser.get('/leads').get_data(as_text=True),'lead-status').values
    conversion_options=Options(browser.get('/prospeccao').get_data(as_text=True),f'conversion-stage-{pid}').values
    restricted={'','todos','Cliente ativo','Sem interesse','Descartado','Já tem consultor atendendo'}
    assert conversion_options[1:]==[value for value in lead_options if value not in restricted]
    assert {'Sem contato','Enviado Portfólio Whats','Enviado Portfólio por E-mail',
            'Não analisou ainda o material','Falou com responsável','Apresentação feita'} <= set(conversion_options)
