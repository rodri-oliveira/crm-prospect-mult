"""Commercial temperature reflects the recorded stage, never elapsed time alone."""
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
