# Cadastro, lista e filtros de prospecção

`domain/prospect_catalog.py` é a fonte única dos segmentos e dos status editáveis de prospecção. O cadastro inicial, os botões Resultado do contato e o filtro usam os mesmos valores e a mesma ordem. O seletor de segmentos do mapa recebe o mesmo catálogo pelo JSON da página, sem manter outra lista no JavaScript.

- Agendamento é o rótulo compartilhado para o valor `Pediu para retornar`; data e hora continuam obrigatórias.
- `Pediu preço`, `Não contatado` e `Aguardando dados para cadastro` estão disponíveis tanto no cadastro quanto nas ações da lista e no filtro.
- `Convertido em Lead` é um resultado do vínculo criado pela conversão; não é uma classificação editável. Converter continua sendo uma ação explícita com escolha da etapa de lead.
- Segmentos e status antigos encontrados no banco continuam consultáveis pelos filtros, sem regravar cadastros nem oferecer status desconhecidos para novos registros.

Os filtros de campos diferentes usam **E**: segmento, cidade, UF, telefone/WhatsApp, tipo de contato e período precisam coincidir. Vários status selecionados usam **OU** entre si. Lista, contagem e cidades do resumo usam o mesmo predicado.

Segmento corresponde ao nome completo, ignorando acentos e maiúsculas; uma loja com vários segmentos separados por vírgula pode ser encontrada por qualquer um deles. Informática não encontra indevidamente Informática (Médio Porte). Cidade e nome continuam permitindo busca parcial. O filtro Sem segmento encontra cadastros sem classificação.

Tipo de contato distingue Fixo, Celular, WhatsApp informado e Sem telefone e WhatsApp. WhatsApp informado aceita também número fixo registrado nesse campo; não verifica cadastro ou funcionamento no serviço. Telefone e WhatsApp são pesquisados com ou sem máscara e prefixo +55.

Datas de contato inicial e final são inclusivas. Limpar filtros consulta todo o histórico. Ativos são o escopo padrão; arquivados precisam ser incluídos explicitamente. Retornos agendados continuam na Agenda e podem ser incluídos na busca selecionando um status. Atalhos e formulários preservam o restante dos filtros.

Os testes com SQLite/Flask comparam os controles renderizados, cadastram e filtram cada segmento e cada status, exercitam as ações da lista, os cruzamentos, dados antigos, múltiplos segmentos e a coerência dos contadores.
