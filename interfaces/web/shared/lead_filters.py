"""GET state is explicit, bookmarkable and preserved through list/detail navigation."""
from dataclasses import asdict
from urllib.parse import urlsplit
from flask import url_for
from domain.repositories.lead_repository import LeadFilters


def parse_lead_filters(args):
    values={key:args.get(key,default).strip() for key,default in (
        ('busca',''),('segmento',''),('status',''),('temperatura',''),('cidade',''),('estado',''),
        ('data_tipo','cadastro'),('data_inicio',''),('data_fim',''),('atividade',''),('retorno',''),('ordenar','recentes'))}
    try:
        values['page']=max(1,int(args.get('page','1')))
        values['por_pagina']=int(args.get('por_pagina','25'))
    except (ValueError,TypeError):
        raise ValueError('Página e quantidade por página devem ser números válidos.')
    values['estado']=values['estado'].upper()
    return LeadFilters(**values)


def lead_filter_url(filters, **changes):
    values={**asdict(filters),**changes}
    defaults=asdict(LeadFilters())
    return url_for('leads_list',**{key:value for key,value in values.items()
                                 if value and value!=defaults.get(key)})


def lead_return_url(value):
    try:
        parts=urlsplit(value or '')
        if not parts.scheme and not parts.netloc and parts.path=='/leads':return value
    except ValueError:pass
    return url_for('leads_list')
