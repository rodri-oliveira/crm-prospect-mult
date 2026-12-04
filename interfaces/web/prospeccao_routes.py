"""Rotas web de Prospecção."""
from __future__ import annotations

from interfaces.web.shared.navigation import local_redirect
from interfaces.web.shared.prospect_filters import filter_context, status_values
from flask import Flask, jsonify, redirect, render_template, request, url_for

from application.prospeccao.create_draft import CreateProspecctionDraftRequest, create_prospeccao_draft_with_repo
from application.prospeccao.list_view import ProspecctionListViewRequest, build_prospeccao_list_view_with_repo
from application.prospeccao.update_status import UpdateProspecctionStatusRequest, update_prospecction_status_with_repo
from application.shared.status import get_status_color
from application.shared.cnpj_utils import is_valid_cnpj, normalize_cnpj
from infrastructure.container import prospeccao_repository
from domain.prospect_catalog import PROSPECT_SEGMENTS, PROSPECT_STATUSES, STATUS_LABELS
from domain.lead_classification import CONVERSION_STATUSES, TEMPERATURE_LABELS, temperature_for_status


def _build_prospeccao_url_with_filters(**extra_kwargs):
    """Constrói URL de prospecção preservando filtros atuais."""
    filtro_status = ",".join(status_values(request.args.getlist("status"))) or request.form.get("filtro_status")
    filtro_nome = request.args.get("nome") or request.form.get("filtro_nome")
    segmento = request.args.get("segmento") or request.form.get("filtro_segmento")
    cidade = request.args.get("cidade") or request.form.get("filtro_cidade")
    estado = request.args.get("estado") or request.form.get("filtro_estado")
    telefone = request.args.get("telefone") or request.form.get("filtro_telefone")
    tipo_telefone = request.args.get("tipo_telefone") or request.form.get("filtro_tipo_telefone")
    data_inicio = request.args.get("data_inicio") or request.form.get("filtro_data_inicio")
    data_fim = request.args.get("data_fim") or request.form.get("filtro_data_fim")
    mostrar_arquivados = request.args.get("arquivados") or request.form.get("filtro_arquivados")

    kwargs = {}
    if filtro_status:
        kwargs["status"] = filtro_status
    if filtro_nome:
        kwargs["nome"] = filtro_nome
    if segmento:
        kwargs["segmento"] = segmento
    if cidade:
        kwargs["cidade"] = cidade
    if estado:
        kwargs["estado"] = estado
    if telefone:
        kwargs["telefone"] = telefone
    if tipo_telefone:
        kwargs["tipo_telefone"] = tipo_telefone
    if data_inicio:
        kwargs["data_inicio"] = data_inicio
    if data_fim:
        kwargs["data_fim"] = data_fim
    if mostrar_arquivados:
        kwargs["arquivados"] = mostrar_arquivados

    kwargs["periodo"] = "todos"
    kwargs.update(extra_kwargs)
    return url_for("prospeccao_view", **kwargs)


def prospeccao_view():
    context = filter_context(request.args)
    repo = prospeccao_repository()
    saved_options = repo.get_filter_options()
    view = build_prospeccao_list_view_with_repo(
        ProspecctionListViewRequest(
            **{key: context[key] for key in (
                'filtro_status', 'filtro_nome', 'segmento', 'cidade', 'estado',
                'telefone', 'data_inicio', 'data_fim', 'mostrar_arquivados', 'tipo_telefone')},
            default_to_today_when_no_dates=False,
        ),
        repo,
    )
    context['filter_status_options'] = list(dict.fromkeys(
        list(PROSPECT_STATUSES) + saved_options['statuses']
        + context['filtro_status_list']))
    context['filter_segment_options'] = list(dict.fromkeys(
        list(PROSPECT_SEGMENTS) + saved_options['segmentos'] + ([context['segmento']] if context['segmento'] and context['segmento']!='__sem_segmento__' else [])))
    return render_template(
        'prospeccao.html', prospeccoes=view.prospeccoes,
        resumo_prospeccao=view.resumo_prospeccao, active_page='prospeccao',
        erro=request.args.get('erro'), conversion_statuses=CONVERSION_STATUSES,
        temperature_labels=TEMPERATURE_LABELS, temperature_for_status=temperature_for_status, **context,
        prospect_segments=PROSPECT_SEGMENTS, prospect_statuses=PROSPECT_STATUSES,
        prospect_status_labels=STATUS_LABELS, prospect_catalog={'segmentos':list(PROSPECT_SEGMENTS)},
        prospect_status_color=get_status_color,
    )


def rascunho_novo():
    segmentos = [s.strip() for s in request.form.getlist("segmento") if (s or "").strip()]
    segmento_str = ", ".join(segmentos) if segmentos else None

    cnpj_raw = (request.form.get("cnpj") or "").strip()
    cnpj_norm = normalize_cnpj(cnpj_raw) if cnpj_raw else None
    cnpj_valid = cnpj_norm if (cnpj_norm and is_valid_cnpj(cnpj_norm)) else None

    status_prospeccao = (request.form.get("status_prospeccao") or "").strip()

    if not status_prospeccao:
        return redirect(url_for("prospeccao_view"))

    repo = prospeccao_repository()

    result = create_prospeccao_draft_with_repo(
        CreateProspecctionDraftRequest(
            nome_loja=(request.form.get("nome_loja") or "").strip(),
            cnpj=cnpj_valid,
            telefone=(request.form.get("telefone") or "").strip() or None,
            whatsapp=(request.form.get("whatsapp") or "").strip() or None,
            endereco=(request.form.get("endereco") or "").strip() or None,
            cidade=(request.form.get("cidade") or "").strip() or None,
            estado=(request.form.get("estado") or "").strip() or None,
            segmento=segmento_str,
            maps_place_id=(request.form.get("maps_place_id") or "").strip() or None,
            maps_url=(request.form.get("maps_url") or "").strip() or None,
            site=(request.form.get("site") or "").strip() or None,
            observacoes=(request.form.get("observacoes") or "").strip() or None,
            status_prospeccao=status_prospeccao,
            data_retorno=(request.form.get("data_retorno") or "").strip() or None,
            hora_retorno=(request.form.get("hora_retorno") or "").strip() or None,
            responsavel=(request.form.get("responsavel") or "").strip() or None,
        ),
        repo,
    )

    if result.lead_id:
        return redirect(url_for('leads_list'))

    # Redirecionar para agendamentos se status for "Pediu para retornar"
    if status_prospeccao == "Pediu para retornar":
        return redirect(url_for("agendamentos_view"))

    next_url = request.form.get("next") or request.form.get("next_url")
    return redirect(local_redirect(next_url, url_for("prospeccao_view")))


def rascunho_status(prospeccao_id: int):
    novo_status = (request.form.get("status") or "").strip()
    observacao = (request.form.get("observacao") or "").strip() or None
    data_retorno = (request.form.get("data_retorno") or "").strip() or None
    hora_retorno = (request.form.get("hora_retorno") or "").strip() or None
    next_url = request.form.get("next")

    if not novo_status:
        return redirect(local_redirect(next_url, _build_prospeccao_url_with_filters()))

    repo = prospeccao_repository()

    result = update_prospecction_status_with_repo(
        UpdateProspecctionStatusRequest(
            prospeccao_id=prospeccao_id,
            novo_status=novo_status,
            observacao=observacao,
            data_retorno=data_retorno,
            hora_retorno=hora_retorno,
        ),
        repo,
    )

    if next_url and result.ok and not result.redirect_kwargs:
        return redirect(local_redirect(next_url, url_for("prospeccao_view")))
    if result.redirect_to == "prospeccao_view":
        return redirect(_build_prospeccao_url_with_filters(**result.redirect_kwargs))
    return redirect(url_for(result.redirect_to, **result.redirect_kwargs))


def rascunho_converter(prospeccao_id: int):
    from application.prospeccao.convert_lead import convert_lead
    try:
        lead_id = convert_lead(prospeccao_id, request.form.get('etapa_lead'), prospeccao_repository())
    except ValueError as error:
        return redirect(_build_prospeccao_url_with_filters(erro=str(error)))
    return redirect(url_for('lead_detail', lead_id=lead_id))


def rascunho_excluir(prospeccao_id: int):
    prospeccao_repository().arquivar(prospeccao_id)
    return redirect(_build_prospeccao_url_with_filters())


def rascunho_observacao(prospeccao_id: int):
    observacao = (request.form.get("observacao") or "").strip() or None
    telefone = (request.form.get("telefone") or "").strip() or None
    whatsapp = (request.form.get("whatsapp") or "").strip() or None
    responsavel = (request.form.get("responsavel") or "").strip() or None
    email = (request.form.get("email") or "").strip() or None

    repo = prospeccao_repository()
    repo.update_draft(
        prospeccao_id=prospeccao_id,
        observacao=observacao,
        telefone=telefone,
        whatsapp=whatsapp,
        responsavel=responsavel,
        email=email
    )
    return redirect(_build_prospeccao_url_with_filters())


def rascunho_historico(prospeccao_id: int):
    repo = prospeccao_repository()
    eventos = repo.get_eventos(prospeccao_id)
    return jsonify({"ok": True, "eventos": eventos})


def register_prospeccao_routes(app: Flask) -> None:
    app.add_url_rule("/prospeccao", endpoint="prospeccao_view", view_func=prospeccao_view)
    app.add_url_rule(
        "/prospeccao/rascunho/novo",
        endpoint="rascunho_novo",
        view_func=rascunho_novo,
        methods=["POST"],
    )
    app.add_url_rule(
        "/prospeccao/rascunho/<int:prospeccao_id>/status",
        endpoint="rascunho_status",
        view_func=rascunho_status,
        methods=["POST"],
    )
    app.add_url_rule(
        "/prospeccao/rascunho/<int:prospeccao_id>/converter",
        endpoint="rascunho_converter",
        view_func=rascunho_converter,
        methods=["POST"],
    )
    app.add_url_rule(
        "/prospeccao/rascunho/<int:prospeccao_id>/excluir",
        endpoint="rascunho_excluir",
        view_func=rascunho_excluir,
        methods=["POST"],
    )
    app.add_url_rule(
        "/prospeccao/rascunho/<int:prospeccao_id>/observacao",
        endpoint="rascunho_observacao",
        view_func=rascunho_observacao,
        methods=["POST"],
    )
    app.add_url_rule(
        "/prospeccao/rascunho/<int:prospeccao_id>/historico",
        endpoint="rascunho_historico",
        view_func=rascunho_historico,
        methods=["GET"],
    )
