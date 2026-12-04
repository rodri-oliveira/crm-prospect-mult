# Carteira de leads: filtros e termômetro

A conversão continua sendo feita automaticamente por **Interessado** ou **Em negociação**, ou pelo botão de conversão manual. Converter uma loja manualmente não confirma interesse.

## Classificação comercial

| Classificação | Evidência no estágio atual |
|---|---|
| Sem avaliação | Novo lead, sem contato, apenas envio de portfólio ou outro estágio ainda sem qualificação |
| Morno | Interessado, falou com responsável, apresentação feita, solicitou portfólio ou aguardando lista de produtos |
| Quente | Em negociação, pediu preço, envio de orçamento, documentação ou dados para cadastro |
| Frio | Sem interesse, descartado ou já atendido por outro consultor |
| Cliente ativo | Status Cliente ativo e venda registrada no CRM |

O termômetro é calculado na consulta, sem regravar o histórico. Tempo sem contato não esfria automaticamente o lead. Agendar um retorno, não atender ou cair na caixa postal não apaga a etapa comercial. “Pediu preço” também passa a ser uma etapa válida de lead, alinhada ao resultado de interação já existente.

## Consulta da carteira

- O padrão mostra toda a carteira ativa, incluindo leads agendados. Encerrados podem ser consultados em **Todos, inclusive encerrados**, ou pelo status específico.
- Combine segmento, status, temperatura, cidade, UF e busca por nome, responsável, e-mail, telefone, WhatsApp ou CNPJ.
- Segmento usa correspondência completa; uma loja com vários segmentos aparece uma vez. “Sem segmento” ajuda a corrigir cadastros incompletos. Os segmentos existentes continuam disponíveis, além de acessórios de informática e lojas de carros para WATTS.
- Período permite escolher **cadastro** ou **último contato**. Datas inicial e final são inclusivas; sem datas, consulta todo o histórico.
- Atividade distingue **sem contato registrado** de **sem movimentação há 7, 15 ou 30 dias**. Para leads sem contato, a referência de inatividade é a data de cadastro.
- Retornos consideram apenas compromissos pendentes: atrasados, para hoje, próximos em até uma hora, com ou sem agendamento. Sem horário informado, o prazo é o fim do dia.
- A ordenação padrão é cadastro mais recente. **Prioridade comercial** coloca primeiro atrasados, depois próximos de vencer, quentes, mornos, sem avaliação, clientes e frios. Empates usam a movimentação mais antiga.
- Paginação de 25, 50 ou 100 lojas, com contagem calculada sobre todos os resultados filtrados.
- Filtros permanecem na URL durante a paginação e ao abrir/voltar do detalhe. Aplicar ou remover filtro retorna à primeira página. Limpar filtros restaura a carteira ativa.

## Validação

Testes com SQLite real cobrem conversão manual e automática, etapas comerciais, venda, contatos sem resposta, filtros combinados, acentos, números formatados, segmentos duplicados, períodos, retornos e 301 leads paginados. Testes Flask cobrem renderização, navegação e retorno seguro à lista. Teste opcional Chromium: `CRM_BROWSER_TESTS=1 python -m pytest tests/integration/test_browser.py`.
