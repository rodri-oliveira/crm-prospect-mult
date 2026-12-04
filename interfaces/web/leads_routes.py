"""Rotas web de Leads."""
from __future__ import annotations

from interfaces.web.shared.navigation import local_redirect
from interfaces.web.shared.lead_filters import parse_lead_filters, lead_filter_url, lead_return_url
from domain.lead_classification import TEMPERATURE_LABELS, TEMPERATURE_REASONS
from flask import Flask, redirect, render_template, request, url_for

from application.leads.add_contato import AddLeadContatoRequest, add_lead_contato_with_repo
from application.leads.create_lead import CreateLeadRequest, create_lead_with_repo
from application.leads.list_leads import ListLeadsRequest, list_leads_with_repo
from application.leads.update_status import UpdateLeadStatusRequest, update_lead_status_with_repo
from application.shared.status import STATUS_LEADS
from application.shared.phone_utils import normalize_phone
from infrastructure.container import lead_repository, pedido_repository


def leads_list():
    filters = parse_lead_filters(request.args)
    result = list_leads_with_repo(filters, lead_repository())
    def filter_url(**changes):
        return lead_filter_url(filters, page=changes.pop('page',1), **changes)
    segments=list(dict.fromkeys(['Acessórios de informática','Lojas de carros']+result.options['segmentos']))
    statuses=list(dict.fromkeys(STATUS_LEADS+result.options['statuses']))
    states=list(dict.fromkeys(['SP','RJ','MG','ES']+result.options['estados']))
    active=[]
    labels={'busca':'Busca','segmento':'Segmento','status':'Status','temperatura':'Temperatura',
            'cidade':'Cidade','estado':'UF','atividade':'Atividade','retorno':'Retorno'}
    display={'__sem_segmento__':'Sem segmento','todos':'Todos, inclusive encerrados',
             'sem_contato':'Sem contato registrado','7':'Sem contato há 7 dias','15':'Sem contato há 15 dias',
             '30':'Sem contato há 30 dias','sem':'Sem retorno agendado','agendados':'Com retorno agendado',
             'atrasados':'Retornos atrasados','hoje':'Retornos hoje','proximos':'Retornos em até 1h',**TEMPERATURE_LABELS}
    for key,label in labels.items():
        value=getattr(filters,key)
        if value:
            shown=display.get(value,value) if key in ('segmento','status','temperatura','atividade','retorno') else value
            active.append((f'{label}: {shown}',filter_url(**{key:''})))
    if filters.data_inicio or filters.data_fim:
        title='Cadastro' if filters.data_tipo=='cadastro' else 'Último contato'
        active.append((f'{title}: {filters.data_inicio or "início"} a {filters.data_fim or "hoje e futuras"}',
                       filter_url(data_inicio='',data_fim='')))
    current_url=filter_url(page=result.page)
    return render_template('leads.html', leads=result.leads, active_page='leads', filters=filters,
        page_data=result, segments=segments, statuses=statuses, states=states,
        cities=result.options['cidades'], temperature_labels=TEMPERATURE_LABELS,
        temperature_reasons=TEMPERATURE_REASONS, filter_url=filter_url,
        active_filters=active, current_list_url=current_url,
        first_item=(result.page-1)*result.por_pagina+1 if result.total else 0,
        last_item=min(result.total,result.page*result.por_pagina))


def leads_create():
    segmentos = [s.strip() for s in request.form.getlist("segmento") if (s or "").strip()]
    create_lead_with_repo(
        CreateLeadRequest(
            nome_loja=(request.form.get("nome_loja") or "").strip(),
            cidade=(request.form.get("cidade") or "").strip() or None,
            estado=(request.form.get("estado") or "").strip() or None,
            cnpj=(request.form.get("cnpj") or "").strip() or None,
            telefone=(request.form.get("telefone") or "").strip() or None,
            whatsapp=(request.form.get("whatsapp") or "").strip() or None,
            site=(request.form.get("site") or "").strip() or None,
            email=(request.form.get("email") or "").strip() or None,
            endereco=(request.form.get("endereco") or "").strip() or None,
            responsavel=(request.form.get("responsavel") or "").strip() or None,
            segmentos=segmentos if segmentos else None,
            observacoes=(request.form.get("observacoes") or request.form.get("observacao") or "").strip() or None,
            maps_place_id=(request.form.get("maps_place_id") or "").strip() or None,
            maps_url=(request.form.get("maps_url") or "").strip() or None,
            status=(request.form.get("status") or "Novo Lead").strip() or "Novo Lead",
        ),
        lead_repository(),
    )
    next_url = request.form.get("next_url")
    if next_url:
        return redirect(local_redirect(next_url, url_for("leads_list")))
    return redirect(url_for("leads_list"))


def lead_detail(lead_id: int):
    result = lead_repository().get_by_id(lead_id)
    if not result:
        return redirect(url_for("leads_list"))
    lead, contatos, segmentos = result

    # Adicionar histórico de faturamento
    vendas_repo = pedido_repository()
    pedidos = vendas_repo.list_by_lead(lead_id)
    faturamento_total = vendas_repo.get_faturamento_total(lead_id)

    return render_template(
        "lead_detalhe.html",
        lead=lead,
        lead_statuses=STATUS_LEADS,
        contatos=contatos,
        segmentos=segmentos,
        segment_options=list(dict.fromkeys(['Acessórios de informática','Lojas de carros']+segmentos)),
        pedidos=pedidos,
        faturamento_total=faturamento_total,
        active_page="leads",
        leads_return_url=lead_return_url(request.args.get('voltar')),
        lead_detail_next=url_for('lead_detail',lead_id=lead_id,voltar=lead_return_url(request.args.get('voltar'))),
    )


def lead_update_status(lead_id: int):
    novo_status = request.form.get("status")
    if novo_status:
        update_lead_status_with_repo(
            UpdateLeadStatusRequest(lead_id=lead_id, novo_status=novo_status),
            lead_repository(),
        )
        if novo_status == "Sem interesse":
            return redirect(url_for("prospeccao_view"))
    return redirect(local_redirect(request.form.get("next"), url_for("leads_list")))


def add_lead_contato(lead_id: int):
    result = add_lead_contato_with_repo(
        AddLeadContatoRequest(
            lead_id=lead_id,
            tipo_contato=(request.form.get("tipo_contato") or "").strip(),
            resultado=(request.form.get("resultado") or "").strip(),
            observacao=(request.form.get("observacao") or "").strip() or None,
            data_retorno=(request.form.get("data_retorno") or "").strip() or None,
            hora_retorno=(request.form.get("hora_retorno") or "").strip() or None,
        ),
        lead_repository(),
    )

    if not result.ok:
        kwargs = dict(result.redirect_kwargs)
        if result.redirect_to == 'lead_detail' and request.form.get('voltar'):
            kwargs['voltar'] = lead_return_url(request.form.get('voltar'))
        return redirect(url_for(result.redirect_to, **kwargs))

    # Se o serviço sugeriu um redirecionamento específico (ex: voltar para a lista após descarte)
    if result.redirect_to:
        if result.redirect_to == 'leads_list' and request.form.get('voltar'):
            return redirect(lead_return_url(request.form.get('voltar')))
        return redirect(url_for(result.redirect_to, **result.redirect_kwargs))

    return redirect(local_redirect(request.form.get("next"), url_for("leads_list")))


def lead_update_info(lead_id: int):
    # Campos que podem ser atualizados
    data = {
        'nome_loja': request.form.get('nome_loja'),
        'cnpj': request.form.get('cnpj'),
        'telefone': normalize_phone(request.form.get('telefone')),
        'whatsapp': normalize_phone(request.form.get('whatsapp')),
        'email': request.form.get('email'),
        'cidade': request.form.get('cidade'),
        'estado': request.form.get('estado'),
        'responsavel': request.form.get('responsavel'),
        'site': request.form.get('site'),
        'observacoes': request.form.get('observacoes')
    }
    data = {key: value for key, value in data.items() if key in request.form}
    if 'estado' in data and data['estado']:
        data['estado'] = data['estado'].strip().upper()
    if request.form.get('segmentos_presentes') == '1':
        data['segmentos'] = list(dict.fromkeys(s.strip() for s in request.form.getlist('segmentos') if s.strip()))

    lead_repository().update(lead_id, data)
    return redirect(url_for('lead_detail', lead_id=lead_id, voltar=lead_return_url(request.form.get('voltar'))))


def register_leads_routes(app: Flask) -> None:
    app.add_url_rule("/leads", endpoint="leads_list", view_func=leads_list, methods=["GET"])
    app.add_url_rule(
        "/leads/novo",
        endpoint="leads_create",
        view_func=leads_create,
        methods=["POST"],
    )
    app.add_url_rule("/leads/<int:lead_id>", endpoint="lead_detail", view_func=lead_detail)
    app.add_url_rule(
        "/leads/<int:lead_id>/status",
        endpoint="lead_update_status",
        view_func=lead_update_status,
        methods=["POST"],
    )
    app.add_url_rule(
        "/leads/<int:lead_id>/update",
        endpoint="lead_update_info",
        view_func=lead_update_info,
        methods=["POST"],
    )
    app.add_url_rule(
        "/leads/<int:lead_id>/contato",
        endpoint="add_lead_contato",
        view_func=add_lead_contato,
        methods=["POST"],
    )
