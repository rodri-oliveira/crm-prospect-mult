"""Commercial temperature reflects the recorded stage, never elapsed time alone."""
LEAD_STATUSES = (
    "Novo Lead",
    "Sem contato",
    "Enviado Portfólio Whats",
    "Enviado Portfólio por E-mail",
    "Aguard. Lista Prod.",
    "Não analisou ainda o material",
    "Envio de documentação",
    "Em análise de documentação",
    "Envio de orçamento",
    "Pediu preço",
    "Falou com responsável",
    "Apresentação feita",
    "Solicitou portfólio",
    "Interessado",
    "Em negociação",
    "Já tem consultor atendendo",
    "Aguardando dados para cadastro",
    "Cliente ativo",
    "Sem interesse",
    "Descartado",
)

TEMPERATURE_STATUSES = {
    'frio': ('Sem interesse', 'Descartado', 'Já tem consultor atendendo'),
    'quente': ('Em negociação', 'Envio de orçamento', 'Pediu preço', 'Envio de documentação',
               'Em análise de documentação', 'Aguardando dados para cadastro'),
    'morno': ('Interessado', 'Falou com responsável', 'Apresentação feita', 'Solicitou portfólio',
              'Aguard. Lista Prod.'),
}
TEMPERATURE_LABELS = {'sem_avaliacao':'Sem avaliação', 'frio':'Frio', 'morno':'Morno',
                      'quente':'Quente', 'cliente':'Cliente ativo'}
TEMPERATURE_REASONS = {
    'sem_avaliacao':'Novo, apenas abordado ou sem evidência suficiente no status atual. Conversão manual não confirma interesse.',
    'frio':'Status encerrado: sem interesse, descartado ou atendido por outro consultor.',
    'morno':'Interesse, conversa ou solicitação de material registrada no estágio atual.',
    'quente':'Negociação, orçamento, documentação ou cadastro em andamento.',
    'cliente':'Status Cliente ativo com venda registrada no CRM.',
}


def temperature_for_status(status, has_sale=False):
    if status == 'Cliente ativo' and has_sale:
        return 'cliente'
    return next((heat for heat, statuses in TEMPERATURE_STATUSES.items() if status in statuses), 'sem_avaliacao')


# Conversion uses the same catalog and order as lead screens.
# Closed stages and customer activation are reached later in the lifecycle.
CONVERSION_STATUSES = tuple(
    status for status in LEAD_STATUSES
    if status not in (*TEMPERATURE_STATUSES['frio'], 'Cliente ativo')
)
