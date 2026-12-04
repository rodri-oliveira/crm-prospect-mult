"""Only the explicit conversion action creates a lead."""
from domain.lead_classification import CONVERSION_STATUSES
from application.shared.cnpj_utils import is_valid_cnpj


def convert_lead(prospect_id, stage, repo):
    if stage not in CONVERSION_STATUSES:
        raise ValueError('Escolha a etapa comercial do lead antes de converter.')
    source = repo.get_by_id(prospect_id)
    if not source:
        raise ValueError('Prospecção não encontrada.')
    if not (source.get('segmento') or '').strip():
        raise ValueError('Informe o segmento na prospecção antes de converter.')
    if source.get('cnpj') and not is_valid_cnpj(source['cnpj']):
        raise ValueError('Confira o CNPJ informado antes de converter.')
    return repo.converter_para_lead(prospect_id, stage)
