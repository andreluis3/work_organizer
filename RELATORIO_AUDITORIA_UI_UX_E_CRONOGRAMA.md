# Work Organizer — auditoria de UI/UX e cronograma de conclusão

**Data da auditoria:** 21/10/2026  
**Escopo:** inspeção estática do repositório, sem alterações de código, migrações ou operações no banco de dados.  
**Objetivo:** registrar a arquitetura visual existente, orientar uma reformulação incremental e organizar as mudanças e funcionalidades necessárias para concluir o produto.

> O relatório descreve o estado encontrado na inspeção. O worktree já continha alterações, arquivos removidos e arquivos não rastreados; esses elementos foram tratados como estado existente. Nenhum arquivo foi alterado durante a auditoria. A avaliação não incluiu execução interativa da aplicação nem testes com usuários.

## A. Resumo executivo

O repositório contém duas aplicações e duas gerações de interface:

- A aplicação PyQt6 parte de [`main_pyqt6.py`](main_pyqt6.py) e utiliza [`frontend/pyqt_ui/`](frontend/pyqt_ui/), com páginas, navegação por `QStackedWidget`, viewmodels, widgets reutilizáveis e folhas QSS.
- A aplicação anterior em CustomTkinter parte de [`main.py`](main.py) e utiliza telas em [`frontend/telas/`](frontend/telas/), com controller, sidebar e navegação próprios.

Para a evolução solicitada, o caminho PyQt6 é a referência mais coerente. Ele já tem páginas específicas e uma separação parcial entre interface, viewmodels, controllers, serviços e repositórios. Não há evidência que justifique uma reescrita completa.

O desafio visual principal não é a falta de folhas de estilo, mas a falta de uma fonte comum de decisões visuais. O loader centraliza a ordem dos QSS, porém as folhas mantêm paletas concorrentes, e cores e fontes também são definidas diretamente em widgets e viewmodels. Há uso simultâneo de azul, verde, ciano, violeta e teal. Foi identificado um título de Tasks com cor escura aplicada inline sobre o tema escuro.

O fluxo PyQt6 registra Dashboard, Tasks, Agenda, Notes e Focus. Configurações, porém, aponta para uma página-base vazia. A Agenda mantém eventos em memória. A sidebar já recolhe e expande, mas a marca exibida é “WORKFLOW”, seus ícones são PNGs e não existe uma identidade Lucide consistente.

Recomendação geral: estabelecer primeiro tokens semânticos e estados comuns, reaproveitar os QSS por área, ajustar a sidebar e componentes comuns e reformular as páginas em etapas, protegendo os contratos de dados e a lógica existente.

## B. Mapa do projeto

### Entrada, janela e navegação

| Arquivo | Responsabilidade observada |
|---|---|
| [`main_pyqt6.py`](main_pyqt6.py) | Cria `QApplication`, define Fusion e Segoe UI, carrega Settings e `AppState`, instancia `MainWindow`, registra páginas e exibe Dashboard. |
| [`frontend/pyqt_ui/main_window.py`](frontend/pyqt_ui/main_window.py) | Cria sidebar, topbar e `QStackedWidget`; `register_page()` registra widgets e `show_page()` troca a página. Define tamanho inicial 1240×760 e mínimo 1100×680. |
| [`frontend/pyqt_ui/widgets/sidebar.py`](frontend/pyqt_ui/widgets/sidebar.py) | Navegação PyQt6, item ativo, tooltips no modo recolhido e animação de largura. |
| [`main.py`](main.py), [`frontend/interface.py`](frontend/interface.py), [`frontend/app_controller.py`](frontend/app_controller.py) | Caminho alternativo CustomTkinter, com inicialização, controller e registro de telas próprios. |
| [`frontend/pyqt_ui/pages/base_page.py`](frontend/pyqt_ui/pages/base_page.py) | Estrutura de página e animação de entrada compartilhadas. |

Em `main_pyqt6.py`, Focus é inicialmente registrada como uma `BasePage` placeholder e depois registrada novamente como `FocusPage`. O índice final da chave é a página funcional, mas o placeholder permanece na pilha. Settings continua apontando para uma `BasePage` genérica.

### Camadas da interface PyQt6

| Diretório/módulo | Responsabilidade |
|---|---|
| [`frontend/pyqt_ui/pages/`](frontend/pyqt_ui/pages/) | `BasePage` e páginas Dashboard, Tasks, Agenda, Notes e Focus. |
| [`frontend/pyqt_ui/viewmodels/`](frontend/pyqt_ui/viewmodels/) | Modelos de apresentação para Dashboard, Tasks, Notes e Focus; inclui orquestração Pomodoro e notificação XP. |
| [`frontend/pyqt_ui/widgets/`](frontend/pyqt_ui/widgets/) | Sidebar, topbar, calendário, widgets de Dashboard, Focus, Notes, Tasks e toast de XP. |
| [`frontend/pyqt_ui/dialogs/`](frontend/pyqt_ui/dialogs/) | Diálogos para eventos, tarefas e cursos. |
| [`frontend/pyqt_ui/styles/`](frontend/pyqt_ui/styles/) | QSS por área e loader que concatena as folhas. |
| [`frontend/config/`](frontend/config/) | Preferências locais em JSON. |

### Regras de negócio e persistência

| Área | Arquivos relevantes e limite observado |
|---|---|
| Tasks | [`backend/controllers/task_controller.py`](backend/controllers/task_controller.py) → [`backend/services/task_service.py`](backend/services/task_service.py) → [`backend/database/tasks_db.py`](backend/database/tasks_db.py). O serviço mantém status, transições, subtarefas, cursos, histórico e XP. |
| Notes | [`backend/controllers/notes_controller.py`](backend/controllers/notes_controller.py) → [`backend/services/notes_service.py`](backend/services/notes_service.py) → [`backend/database/notes_repository.py`](backend/database/notes_repository.py). |
| Focus | [`backend/controllers/pomodoro_controller.py`](backend/controllers/pomodoro_controller.py) → [`backend/services/pomodoro_service.py`](backend/services/pomodoro_service.py) → [`backend/database/pomodoro_repository.py`](backend/database/pomodoro_repository.py). |
| Dashboard | [`backend/controllers/dashboard_controller.py`](backend/controllers/dashboard_controller.py) → [`backend/services/dashboard_service.py`](backend/services/dashboard_service.py) → [`backend/database/dashboard_repository.py`](backend/database/dashboard_repository.py). O snapshot do Dashboard já tem representação serializável por `to_dict()`. |
| XP | [`backend/services/xp_service.py`](backend/services/xp_service.py) e [`backend/database/xp_repository.py`](backend/database/xp_repository.py). Há eventos idempotentes e perfil singleton no banco local. |
| Floresta | [`backend/services/forest_service.py`](backend/services/forest_service.py). Deriva a floresta de uma contagem de sessões; não implementa catálogo ou economia. |
| Agenda | [`core/agenda_manager.py`](core/agenda_manager.py). Mantém eventos em memória, sem repositório ou persistência observados no caminho PyQt6. |
| Banco | [`backend/database/conexao.py`](backend/database/conexao.py) resolve o SQLite por variável `WORK_ORGANIZER_DB`, caminho do executável ou raiz do projeto. [`backend/database/tabelas.py`](backend/database/tabelas.py) declara tabelas legadas. |
| Preferências | [`frontend/config/settings.py`](frontend/config/settings.py) e [`frontend/config/settings.json`](frontend/config/settings.json) armazenam `theme` e `accent` localmente. Não encontrei uma tela Settings funcional no PyQt6. |

### Recursos, dependências e documentação

- [`frontend/assets/icons/`](frontend/assets/icons/) contém PNGs usados pela sidebar, sem família vetorial documentada.
- Há imagens de árvores em [`frontend/assets/focus/`](frontend/assets/focus/) e [`frontend/pyqt_ui/widgets/trees_imgs/`](frontend/pyqt_ui/widgets/trees_imgs/), mas os widgets examinados da floresta exibem emojis.
- [`assets/Logo.png`](assets/Logo.png) contém símbolo, wordmark e tagline como imagem raster. A sidebar PyQt6 não o carrega.
- [`requirements.txt`](requirements.txt), codificado em UTF-16, lista PyQt6 e PyQt6 Charts.
- [`abrir_no_pc_windowns`](abrir_no_pc_windowns) documenta execução no Windows com Python 3.13.7 e `main_pyqt6.py`.
- [`readme.md`](readme.md) está vazio. [`myarchiteture.txt`](myarchiteture.txt) apresenta uma árvore que não corresponde integralmente à estrutura atual.
- Não foi encontrado arquivo de empacotamento como `.spec` nem configuração equivalente na inspeção.

## C. Inventário das telas

| Tela | Interface e registro | Dependências e estilos | Funcionalidades a preservar, problemas e riscos |
|---|---|---|---|
| Dashboard | `DashboardPage` em [`dashboard_page.py`](frontend/pyqt_ui/pages/dashboard_page.py), registrada em `main_pyqt6.py`. | `DashboardViewModel`, controller/service/repository, XP e floresta; [`dashboard.qss`](frontend/pyqt_ui/styles/dashboard.qss) e widgets em [`widgets/dashboard/`](frontend/pyqt_ui/widgets/dashboard/). | Preservar métricas, XP, atividade recente, meta, gráficos e floresta. Página rolável, com seções próprias. Mantém paleta local e gradientes. A hierarquia visual deve ser validada em execução, inclusive a relação entre topbar, `BasePage` e cabeçalhos internos. |
| Tasks | `TasksPage` em [`tasks_page.py`](frontend/pyqt_ui/pages/tasks_page.py), registrada em `main_pyqt6.py`. | `TasksViewModel`, `TaskController`, `TaskService`, `tasks_db.py`, colunas/cards/diálogos e [`tasks.qss`](frontend/pyqt_ui/styles/tasks.qss). | Preservar tarefas, subtarefas, cursos, histórico, busca, ordenação, prioridades, estados e XP. As colunas têm largura mínima e não há drag-and-drop observado. O título recebe cor inline escura (`#172033`) no tema escuro; status e prioridade também usam estilos inline. |
| Agenda | `AgendaPage` em [`agenda_page.py`](frontend/pyqt_ui/pages/agenda_page.py), registrada em `main_pyqt6.py`. | `AgendaManager`, `EventDialog`, `CalendarDayCell` e [`agenda.qss`](frontend/pyqt_ui/styles/agenda.qss). | Preservar calendário mensal, planner semanal e CRUD de eventos. Eventos ficam em memória e se perdem ao encerrar o processo. A cor de evento é aplicada inline. |
| Notes | `NotesPage` em [`notes_page.py`](frontend/pyqt_ui/pages/notes_page.py), registrada em `main_pyqt6.py`. | `NotesViewModel`, controller/service/repository, `NotesEditor`, `NotesSidebar` e [`notes.qss`](frontend/pyqt_ui/styles/notes.qss). | Preservar notas, títulos, busca por título, pin e salvamento explícito. Conteúdo é texto puro com convenções Markdown-like, não HTML. Sidebar tem largura fixa; feedback e cores usam estilos inline. |
| Focus | `FocusPage` em [`focus_page.py`](frontend/pyqt_ui/pages/focus_page.py), registrada após um placeholder. | `FocusViewModel`, `PomodoroController`, `PomodoroService`, `PomodoroRepository`, `PomodoroManager`, widgets Focus e [`focus.qss`](frontend/pyqt_ui/styles/focus.qss). | Preservar iniciar, pausar, continuar, resetar, Pomodoro, sons, métricas e registro de sessões completas. O timer atual é um anel, não split-flap. O handler de conclusão de sessão na página está vazio; não foi encontrada chamada do método de concessão XP Pomodoro no fluxo ativo. |
| Configurações | Placeholder `BasePage` criado em `_register_pages()` de [`main_pyqt6.py`](main_pyqt6.py). | `BasePage`; SettingsStore local. Não há `SettingsPage` PyQt6. | Não há UI funcional de configurações no caminho principal. O JSON armazena tema/acento, mas o tema da aplicação é carregado de forma fixa; o estado da sidebar não é salvo por esse store. |
| Telas antigas | Classes em [`frontend/telas/`](frontend/telas), montadas por [`frontend/interface.py`](frontend/interface.py). | CustomTkinter, [`frontend/sidebar.py`](frontend/sidebar.py), [`frontend/theme.py`](frontend/theme.py) e telas legadas. | Incluem Dashboard, Tasks, Agenda, Notes, Focus, Configurações e Cursos. Não são registradas pelo entrypoint PyQt6. Manter dois fluxos ativos requer decidir qual é suportado para evitar divergência visual. |

## D. Diagnóstico do Design System atual

### Elementos existentes

- [`frontend/pyqt_ui/styles/loader.py`](frontend/pyqt_ui/styles/loader.py) centraliza a enumeração e ordem de carregamento das folhas.
- Existem QSS por área e componentes reutilizáveis, como `KanbanColumn`, `MetricCard` e `TimerRingWidget`.
- A estrutura permite evoluir sem substituir todas as páginas por um QSS monolítico.

### Inconsistências observadas

- [`base.qss`](frontend/pyqt_ui/styles/base.qss) usa fundo `#111111`, superfícies azul-marinho e ação primária verde.
- [`sidebar.qss`](frontend/pyqt_ui/styles/sidebar.qss) usa azul `#0078FF`; [`notes.qss`](frontend/pyqt_ui/styles/notes.qss) mistura verde e ciano; [`focus.qss`](frontend/pyqt_ui/styles/focus.qss) usa fundos teal e ciano saturado.
- [`dashboard.qss`](frontend/pyqt_ui/styles/dashboard.qss) e [`dashboard_common.py`](frontend/pyqt_ui/widgets/dashboard/dashboard_common.py) mantêm ciano, violeta, laranja e verde, com valores duplicados em QSS e Python que precisam ser sincronizados manualmente.
- `primaryButton` aparece em folhas distintas e há seletores por `objectName` que podem colidir, como `#primaryButton` no QSS de Focus.
- `BasePage` define o título inline; Tasks o sobrescreve. Notes, Tasks e calendário também definem estilos inline.
- Navegação usa PNGs e caracteres Unicode; Notes usa estrelas; floresta usa emojis. Não há inventário de ícones vetoriais nem regras comuns de traço/tamanho.

### UX, acessibilidade e comportamento responsivo

- Há estados de hover e seleção em componentes, mas não foi encontrada uma regra global consistente para foco de teclado.
- Tooltips aparecem nos itens da sidebar recolhida, mas não são um padrão geral observado.
- O mínimo de janela (1100×680), as colunas Kanban com mínimo de 250 px e o timer com mínimo de 280 px são restrições explícitas. Isso não comprova adaptação a resoluções menores.
- A auditoria não confirma navegação integral por teclado, suporte de leitor de tela, legibilidade em diferentes escalas DPI ou adequação visual em telas pequenas. São verificações necessárias com a aplicação executando.
- Existem estados vazios em alguns widgets, mas não foi encontrado um padrão global de carregamento e erro.

## E. Proposta de identidade visual

### Paleta oficial

| Token | Cor | Uso |
|---|---|---|
| `color.background` | `#111318` | Fundo dominante da janela e áreas principais. |
| `color.surface` | `#191D25` | Superfícies agrupadas, sem transformar toda seção em cartão. |
| `color.border` | `#252B36` | Divisórias discretas; não deve ser o único sinal de foco. |
| `color.text.primary` | `#E5EAF2` | Títulos e texto principal. |
| `color.accent.primary` | `#5B8DEF` | Ações primárias e navegação selecionada. |
| `color.accent.focus` | `#39C6B4` | Foco, progresso e indicadores positivos/gamificação. |

Manter esses seis valores como definidos. Complementá-los com tokens derivados para texto secundário, hover, foco, desabilitado, erro e aviso. Vermelho fica reservado para erros e ações destrutivas; âmbar, para avisos relevantes.

### Contraste

Razões aproximadas da paleta e de algumas cores que já aparecem no código:

- Soft White sobre Graphite: **15,4:1**; sobre Slate: **14,0:1**.
- Electric Blue sobre Graphite: **5,7:1**; Mint sobre Graphite: **8,8:1**.
- Soft White sobre Electric Blue: **2,7:1**, abaixo do adequado para texto normal. Usar texto escuro adequado no botão azul ou uma variante de fundo definida e medida.
- Cinza atual `#6F819F` sobre Slate: aproximadamente **4,3:1**, ligeiramente abaixo de 4,5:1 para texto normal. Texto secundário precisa de uma variante mais clara.
- Border tem baixo contraste com Graphite por desenho. Foco e controles essenciais precisam de um indicador contrastante próprio, sem depender apenas dessa borda.

Os valores são referência para as combinações listadas; validar os tokens finais em todos os fundos e estados usados.

### Estrutura recomendada

1. Criar tokens semânticos para cores, tipografia, espaçamento, raios, alturas de controle e dimensões de ícones.
2. Preservar QSS por área e resolver os tokens no loader, em vez de criar uma folha gigante.
3. Padronizar apenas componentes recorrentes: botões, campos, painéis, tooltips, diálogos, métricas, progresso, estados vazios e scrollbars.
4. Usar escalas iniciais de avaliação — não regras finais ainda: espaçamentos de 4/8/12/16/24/32 px; raios de 6/8/12 px; controles de 32/36/40 px; ícones de 16/18/20/24 px.
5. Evitar regras genéricas por nome de objeto quando puderem afetar telas não relacionadas.

### Tipografia

Inter é uma candidata para a família principal, mas não foram encontrados arquivos de fonte `.ttf` ou `.otf` no inventário. A interface PyQt6 usa Segoe UI; Notes usa JetBrains Mono e o timer usa Consolas. Essas fontes não estão distribuídas pelo projeto.

Se Inter for aprovada, incluir a fonte licenciada no pacote, carregá-la pela API de fontes do Qt e definir fallback por sistema. Reservar fonte monoespaçada para conteúdo de código ou elementos que precisem dela. Validar pesos, escala, legibilidade e DPI.

### Ícones e recursos

Não foram encontrados SVGs nem uma versão de Lucide selecionada. Antes de usar nomes de ícones, fixar a versão/coleção, inventariar os ícones necessários e validar os aliases existentes. Carregar SVGs com tamanhos e espessura de traço consistentes; aplicar cores conforme o estado do componente. Evitar mistura de emoji, PNG e várias famílias no mesmo contexto.

## F. Proposta para a sidebar e o logo

A sidebar PyQt6 em [`frontend/pyqt_ui/widgets/sidebar.py`](frontend/pyqt_ui/widgets/sidebar.py) já tem largura expandida de 235 px, recolhida de 74 px, ícones de 18 px, tooltips no estado recolhido e animação de 220 ms. Recomenda-se evoluir esse componente existente.

- **Topo:** símbolo da marca; na versão expandida, símbolo e wordmark, separados do primeiro item de navegação.
- **Navegação:** alinhamento uniforme, azul para seleção, hover e foco de teclado distintos e perceptíveis.
- **Recolhida:** símbolo isolado e ícones acompanhados de tooltips; estados ativo e foco continuam compreensíveis.
- **Hierarquia:** navegação principal acima; configurações na parte inferior com separação visual. Perfil/avatar somente quando existir identidade real de conta.
- **Redimensionamento:** testar animação, interação durante transição, foco e largura mínima. Para web/mobile, adaptar o conceito para drawer ou navegação própria, não copiar dimensões de desktop.
- **Candidatos Lucide:** Dashboard `layout-dashboard`, Tasks `list-checks`, Agenda `calendar-days`, Notes `notebook-pen`, Focus `timer` e Settings `settings`. A disponibilidade precisa ser confirmada contra a coleção/versionamento escolhidos.
- **Logo:** [`assets/Logo.png`](assets/Logo.png) é um recurso raster com brilho, símbolo, wordmark e tagline; não é uma decisão definitiva e não é carregado na sidebar PyQt6. Para a marca aprovada, preparar símbolo legível em tamanho pequeno e lockup com wordmark. Favicon e ícone mobile devem ser exportações próprias do mesmo sistema. Não definir novo logo nem mudar o nome nesta fase.

## G. Plano visual das futuras reformulações

### Notes — editor de conhecimento

A tabela `notes` guarda `titulo` e `conteudo`. [`NotesRepository`](backend/database/notes_repository.py) lê e grava o conteúdo como texto. [`NotesEditor`](frontend/pyqt_ui/widgets/notes/notes_editor.py) usa `QTextEdit` sem rich text, aplica destaque limitado a convenções Markdown e salva `toPlainText()`. O formato atual é **texto simples com marcação Markdown-like**, não HTML ou JSON estruturado.

Recomendação: manter o texto existente como fonte canônica inicial; definir parsing/renderização reversível e testar em cópias de dados antes de qualquer migração. Não converter notas para HTML automaticamente. Busca por conteúdo, tags persistentes, imagens, links, painéis redimensionáveis e preferências de layout são funcionalidades futuras, não capacidades já implementadas. Tags atuais são sugestões calculadas, não metadados persistidos.

O repositório acrescenta `pinned` de forma idempotente, comportamento existente que deve ser preservado. Critério de aceitação essencial: abrir, editar, salvar e reabrir conteúdo sem perda, incluindo Markdown, Unicode, código e linhas em branco.

### Focus — timer split-flap

O timer usa `QTimer` de 1 segundo na [`FocusViewModel`](frontend/pyqt_ui/viewmodels/focus_viewmodel.py), com estado no `PomodoroService` e persistência ao concluir sessão. A animação futura deve ser representação visual do estado, nunca a fonte da contagem. Precisa permanecer não bloqueante e tolerar atrasos do event loop.

O widget atual desenha um anel circular com `QPainter`. A página contém painel de configuração com largura fixa; `stop_timer()` existe, mas a janela não aparenta chamá-lo durante navegação. O handler de conclusão está vazio. O método de XP Pomodoro existe em `XPService`, mas não foi localizada chamada no fluxo ativo.

Há também duas fontes de progresso diferentes: Focus deriva nível de número de sessões; Dashboard usa o serviço de XP. Não tratar essas métricas como equivalentes sem uma decisão de produto. Antes do redesenho, validar registro de sessão, feedback de erros, navegação durante timer e regra de concessão de XP.

### Tasks — organização Kanban

Estados ativos: `pendente`, `pausada` e `concluida`; serviço define fluxo cíclico e mapeia status legados. Conclusão por checkbox também passa pela regra de negócio e pode conceder XP. Qualquer drag-and-drop futuro deve chamar o mesmo caminho de transição, sem alterar o banco diretamente no widget.

A tela atual já inclui três colunas, busca, ordenação, prioridades, subtarefas, cursos e histórico. Ao recarregar, a viewmodel chama limpeza de tarefas concluídas há mais de 48 horas e move itens para histórico. Esse comportamento precisa ser preservado e coberto por testes antes de alterar filtros, colunas ou carregamento.

### Dashboard

O `DashboardService` entrega um snapshot serializável, apresentado por widgets separados. Há métricas, gráficos, XP, metas e floresta. Recomenda-se priorizar as informações úteis, reduzir molduras redundantes, limitar as cores de acento e evitar títulos duplicados entre topbar, `BasePage` e cabeçalhos internos.

### Floresta e gamificação

`ForestService` deriva árvores de contagem de sessões; não há loja, moedas, inventário nem catálogo de itens no fluxo examinado. Dashboard usa sessões totais; Focus usa sessões do mês. Definir a fonte de verdade e o modelo de coleção antes de transformar a floresta em sistema de recompensas. Não alterar recompensa, banco ou XP dentro da reformulação visual sem aprovação específica.

## H. Preparação multiplataforma

### Decisões que ajudam desde já

- Manter regras de negócio fora dos widgets e persistência fora das páginas.
- Tratar serviços/controllers como contratos de ações e dados para a interface.
- Preferir DTOs simples, serializáveis e independentes de Qt.
- Documentar identidade visual por tokens semânticos, componentes conceituais, estados e hierarquia; não documentar apenas QSS.
- Distinguir preferências locais do dispositivo de futuras preferências de conta.

### Limites e riscos encontrados

- Agenda é estado em memória e não tem repository.
- SQLite é local e tabelas não têm escopo por usuário; XP usa perfil singleton.
- Settings salva tema/acento localmente, sem distinção de conta/dispositivo.
- `PomodoroService` define `DEFAULT_TAREFA_ID = 1`; sessão não está associada a uma tarefa escolhida.
- Dashboard obtém o nome do usuário do sistema local, não de uma conta.
- Dashboard tem um contrato de snapshot explícito; as demais áreas não apresentam ainda contratos API equivalentes.

Autenticação, permissões, sincronização, conflitos offline, banco online e endpoints devem ficar para uma etapa posterior. Tokens e conceitos de produto podem ser compartilhados; navegação, componentes e tecnologia de cada plataforma devem ser adaptados.

## I. Matriz de mudanças por arquivo

| Arquivo real | Responsabilidade atual | Mudança recomendada | Motivo | Risco | Prioridade |
|---|---|---|---|---|---|
| [`main_pyqt6.py`](main_pyqt6.py) | Inicialização e registro das páginas | Consolidar registro; remover duplicação do placeholder Focus quando for seguro; ligar fonte/tokens após aprovação | Reduzir ambiguidade de navegação | Médio | Alta |
| [`frontend/pyqt_ui/main_window.py`](frontend/pyqt_ui/main_window.py) | Janela, pilha, topbar e sidebar | Aplicar tokens e definir ciclo de vida do Focus na navegação/fechamento | Ponto central da UI | Alto | Alta |
| [`frontend/pyqt_ui/styles/loader.py`](frontend/pyqt_ui/styles/loader.py) | Concatenação de QSS | Resolver tokens semânticos e validar folhas carregadas | Centralizar valores sem abandonar QSS por área | Médio | Alta |
| **Novo arquivo proposto:** `frontend/pyqt_ui/theme_tokens.py` | Não existe | Definir tokens desktop semânticos e estados de cor | Evitar repetição de hexes e possibilitar documentação multiplataforma | Médio | Alta |
| [`base.qss`](frontend/pyqt_ui/styles/base.qss), [`sidebar.qss`](frontend/pyqt_ui/styles/sidebar.qss), [`topbar.qss`](frontend/pyqt_ui/styles/topbar.qss), [`dashboard.qss`](frontend/pyqt_ui/styles/dashboard.qss), [`tasks.qss`](frontend/pyqt_ui/styles/tasks.qss), [`agenda.qss`](frontend/pyqt_ui/styles/agenda.qss), [`dialogs.qss`](frontend/pyqt_ui/styles/dialogs.qss), [`notes.qss`](frontend/pyqt_ui/styles/notes.qss), [`focus.qss`](frontend/pyqt_ui/styles/focus.qss) | Estilos globais e por área | Migrar para tokens; normalizar estados e revisar colisões/especificidade | Identidade atual está fragmentada | Alto | Alta |
| [`base_page.py`](frontend/pyqt_ui/pages/base_page.py) | Estrutura compartilhada e animação de entrada | Remover estilo inline do título e decidir relação visual com topbar | Evitar fontes de estilo concorrentes e repetição de hierarquia | Médio | Alta |
| [`sidebar.py`](frontend/pyqt_ui/widgets/sidebar.py) | Navegação colapsável | Atualizar marca, ícones e estados após decisões de identidade e Lucide | Prioridade de navegação | Médio | Alta |
| [`tasks_page.py`](frontend/pyqt_ui/pages/tasks_page.py), [`task_card.py`](frontend/pyqt_ui/widgets/tasks/task_card.py) | Página e cards de tarefas | Remover cores inline e corrigir título para os tokens; preservar interações | Corrigir incoerência sem mudar regra de negócio | Alto | Alta |
| [`notes_page.py`](frontend/pyqt_ui/pages/notes_page.py), [`notes_editor.py`](frontend/pyqt_ui/widgets/notes/notes_editor.py), [`notes_sidebar.py`](frontend/pyqt_ui/widgets/notes/notes_sidebar.py) | Lista, edição e ações Notes | Evoluir layout/editor depois de definir formato e testes de round-trip | Prevenir perda de conteúdo | Alto | Média |
| [`focus_page.py`](frontend/pyqt_ui/pages/focus_page.py), [`timer_ring_widget.py`](frontend/pyqt_ui/widgets/focus/timer_ring_widget.py), [`focus_viewmodel.py`](frontend/pyqt_ui/viewmodels/focus_viewmodel.py) | Tela, desenho do timer e orquestração | Separar animação da contagem; validar ciclo de vida, persistência e feedback | Manter precisão e integridade da sessão | Alto | Média |
| [`dashboard_page.py`](frontend/pyqt_ui/pages/dashboard_page.py), [`dashboard_common.py`](frontend/pyqt_ui/widgets/dashboard/dashboard_common.py), [`dashboard.qss`](frontend/pyqt_ui/styles/dashboard.qss) | Dashboard e paleta local | Alinhar tokens, revisar duplicação de títulos e preservar métricas | Consistência do produto | Médio | Média |
| [`agenda_page.py`](frontend/pyqt_ui/pages/agenda_page.py), [`calendar_day_cell.py`](frontend/pyqt_ui/widgets/calendar_day_cell.py) | Calendário e planner | Alinhar estilos e cores; tratar persistência como escopo funcional separado | Redesign não resolve perda de dados ao fechar | Alto | Média |
| [`settings.py`](frontend/config/settings.py), [`settings.json`](frontend/config/settings.json), `frontend/pyqt_ui/pages/` | Preferências e páginas | Definir tela Settings funcional e quais preferências persistem | Navegação atual aponta para placeholder | Médio | Média |
| [`frontend/theme.py`](frontend/theme.py), [`frontend/telas/`](frontend/telas/) | Tema e telas CustomTkinter antigas | Decidir formalmente se o fluxo legado segue suportado | Evitar manutenção visual duplicada | Médio | Média |
| [`task_service.py`](backend/services/task_service.py), [`tasks_db.py`](backend/database/tasks_db.py), [`tasks_viewmodel.py`](frontend/pyqt_ui/viewmodels/tasks_viewmodel.py) | Regras, persistência e apresentação de Tasks | Preservar como contrato; não redesenhar regras na mesma etapa visual | Evitar regressões de estados e XP | Alto | Pré-requisito de Tasks |
| [`notes_service.py`](backend/services/notes_service.py), [`notes_repository.py`](backend/database/notes_repository.py), [`notes_viewmodel.py`](frontend/pyqt_ui/viewmodels/notes_viewmodel.py) | CRUD e apresentação de Notes | Preservar conteúdo textual e testar compatibilidade antes de formato novo | Proteger dados existentes | Alto | Pré-requisito de Notes |
| [`pomodoro_service.py`](backend/services/pomodoro_service.py), [`pomodoro_repository.py`](backend/database/pomodoro_repository.py), [`xp_service.py`](backend/services/xp_service.py) | Timer, sessões e XP | Definir fonte de progresso e feedback de falha antes da animação | Preservar dados e consistência de Focus | Alto | Pré-requisito de Focus |
| [`core/agenda_manager.py`](core/agenda_manager.py) | Eventos em memória | Manter fora do redesign até aprovar persistência | UI não corrige a perda de dados | Alto | Posterior |
| [`dashboard_service.py`](backend/services/dashboard_service.py), [`dashboard_repository.py`](backend/database/dashboard_repository.py) | Agregação e consultas do Dashboard | Preservar snapshot; não mover apresentação para o serviço | Base de contrato futuro | Médio | Pré-requisito do Dashboard |
| [`assets/Logo.png`](assets/Logo.png), [`frontend/assets/icons/`](frontend/assets/icons/) | Recursos gráficos atuais | Inventariar; adicionar SVGs apenas após aprovar biblioteca e nomes | Recursos atuais são raster e de famílias não verificadas | Baixo | Média |
| [`requirements.txt`](requirements.txt), [`readme.md`](readme.md), [`abrir_no_pc_windowns`](abrir_no_pc_windowns) | Dependências e documentação de execução | Documentar entrypoint, fontes e recursos após decisão de distribuição | Tornar ambiente reproduzível | Médio | Média |

## J. Cronograma de alterações e features

### Premissas

- Estimativa orientativa para **uma pessoa trabalhando em tempo integral**, com revisão e testes a cada etapa. Não é prazo garantido; ajustar à disponibilidade e às decisões de escopo.
- O cronograma prioriza concluir uma versão desktop utilizável antes de iniciar backend online, web e mobile.
- Features como drag-and-drop, editor rico avançado, persistência da Agenda, loja virtual e sincronização não devem ser presumidas como já implementadas.
- Reserva sugerida: **1–2 semanas de folga** para bugs, ajustes de usabilidade e regressões.

### Fases e estimativas

| Período estimado | Etapa | Objetivo e entregas | Critérios de conclusão / testes |
|---|---|---|---|
| Semana 1 | **1. Identidade visual e Design System global** | Aprovar tokens Graphite & Cyan, variantes de estado, tipografia e escalas; consolidar loader/QSS sem trocar arquitetura de páginas. | Contraste verificado; telas existentes carregam; estados padrão/hover/foco/desabilitado definidos; nenhum estilo semântico essencial depende de cores duplicadas. |
| Semana 2 | **2. Sidebar, marca provisória e componentes compartilhados** | Tratar marca temporária, navegação selecionada, foco, tooltips, ícones e componentes comuns; decidir como corrigir o destino Settings no PyQt6. | Navegar por todas as páginas; testar sidebar expandida/recolhida, foco de teclado, tooltips e janela mínima; confirmar ícones da biblioteca escolhida. |
| Semanas 3–4 | **3. Notes e evolução do editor** | Melhorar lista, busca e metadados; definir comportamento do editor e especificação de formatação; implementar recursos ricos apenas depois de provar preservação do formato atual. | Abrir, editar, salvar e reabrir notas existentes sem alteração indesejada; testar Markdown, código, Unicode, linhas vazias, busca e pin em banco temporário. |
| Semana 5 | **4. Focus e timer split-flap** | Desenhar o componente digital com animações leves; separar animação da contagem; definir feedback de conclusão e relação do Focus com XP. | Testar start/pause/resume/reset/Pomodoro, atraso do event loop, troca de página, persistência, erro de registro e concessão de XP sem duplicação. |
| Semanas 6–7 | **5. Tasks e Kanban** | Refinar colunas, densidade e cards; melhorar busca e ações; avaliar drag-and-drop como feature opcional, sem alterar as regras. | Validar estados, prioridade, subtarefas, cursos, filtros, ordenação, histórico de 48 h e XP idempotente. Conferir layout em tamanhos distintos. |
| Semana 8 | **6. Dashboard, Agenda e Configurações** | Aplicar hierarquia comum ao Dashboard; alinhar calendário/planner; tornar Settings coerente no PyQt6; decidir se persistência da Agenda faz parte do escopo desktop. | Conferir métricas, gráficos e estados vazios; testar navegação de calendário, CRUD de eventos e persistência conforme escopo aprovado; testar salvar/recarregar Settings. |
| Semana 9 | **7. Floresta e gamificação** | Definir fonte de verdade das métricas e especificação visual da coleção; preparar evolução sem criar economia não aprovada. | XP, níveis, sessões e árvores têm significados consistentes; confirmar idempotência e contagens históricas; revisar estados vazios e progresso. |
| Semanas 10–12 | **Estabilização e conclusão desktop** | Regressão integrada, acessibilidade, DPI, documentação de instalação, revisão do entrypoint e preparação de release. | Testes focados e suite disponível aprovados; fluxo principal funciona sem perda de dados; erros reportados corretamente; checklist de lançamento concluído. |
| Após a versão desktop | **8. API, banco online, web e mobile** | Planejar contratos, usuários, permissões, autenticação, sincronização e clientes; começar por especificação e protótipo técnico separado. | Contratos serializáveis e versionados; isolamento por usuário e autorização definidos; política de conflito/offline desenhada; planejamento de segurança e migração aprovado. |

### Dependências e gates do cronograma

1. **Gate visual:** não iniciar o redesenho em escala antes de aprovar tokens, fonte e estados.
2. **Gate de dados de Notes:** não migrar formato nem ativar escrita rica até comprovar round-trip com notas existentes em banco de teste.
3. **Gate de Focus:** não adicionar animação de timer até definir ciclo de vida, registro confiável da sessão e regra de XP.
4. **Gate de Tasks:** drag-and-drop só entra se a transição puder usar o mesmo serviço e passar pelos testes de XP/status.
5. **Gate da Agenda:** definir claramente se evento é temporário ou persistente antes de apresentar a Agenda como agenda de longo prazo.
6. **Gate multiplataforma:** API, autenticação e sincronização ficam fora da entrega visual desktop e precisam de escopo, segurança e testes próprios.

### Priorização de features para concluir o produto

| Prioridade | Feature | Situação observada | Dependência / definição necessária |
|---|---|---|---|
| P0 — necessário para desktop confiável | Identidade visual consistente, navegação funcional, Settings coerente, correção de cores inline, testes de regressão e documentação de execução | Parcial; Settings PyQt6 é placeholder e há estilos divergentes | Tokens aprovados e definição do entrypoint suportado |
| P0 — integridade do produto | Preservação de Notes, estados e histórico de Tasks, registro de Focus e feedback explícito de falhas | Regras existem, mas há lacunas de ciclo de vida e feedback identificadas | Testes de regressão em banco temporário; não modificar banco real |
| P1 — melhoria de produtividade | Busca de conteúdo e tags persistentes em Notes; editor rico reversível; layouts mais adaptáveis; Focus visual split-flap | Parcial ou não implementado | Formato de notas e contratos de UX aprovados |
| P1 — melhoria de navegação | Ações comuns, mensagens/estados vazios consistentes, foco de teclado, tooltips e testes de DPI | Parcial | Design System e testes com usuário |
| P1 — consistência funcional | Revisar associação de Focus a tarefa e coerência entre XP de Focus e Dashboard | Identificador default fixo e sistemas de progresso diferentes | Decisão de produto sobre tarefa ativa e XP |
| P2 — expansão desktop | Persistência de Agenda, drag-and-drop em Tasks, coleção de plantas e recompensas | Não implementados no fluxo examinado | Definir escopo, modelo de dados e regras antes de alterar banco |
| P3 — multiplataforma | API, contas, autenticação, banco online, sincronização, web e mobile | Visão futura; não implementados | Arquitetura, contratos, permissões, segurança e estratégia offline |

### Marcos de entrega sugeridos

- **M1 — identidade aprovada:** tokens, fonte, ícones e estados definidos.
- **M2 — desktop visualmente consistente:** sidebar, controles e telas centrais aplicam o sistema comum.
- **M3 — dados preservados:** Notes, Tasks e Focus aprovados em testes de regressão.
- **M4 — versão desktop candidata a release:** Dashboard, Agenda, Settings, acessibilidade, DPI e instruções revisados.
- **M5 — expansão multiplataforma planejada:** contratos e estratégia de conta/sincronização aprovados antes da implementação.

## K. Próxima ação recomendada

Após a aprovação do relatório, iniciar pela camada visual comum, com:

1. [`frontend/pyqt_ui/styles/loader.py`](frontend/pyqt_ui/styles/loader.py)
2. [`frontend/pyqt_ui/styles/base.qss`](frontend/pyqt_ui/styles/base.qss)
3. [`frontend/pyqt_ui/styles/sidebar.qss`](frontend/pyqt_ui/styles/sidebar.qss)
4. [`frontend/pyqt_ui/styles/topbar.qss`](frontend/pyqt_ui/styles/topbar.qss)
5. **Novo arquivo proposto:** `frontend/pyqt_ui/theme_tokens.py`

Esse conjunto mínimo estabelece a identidade e os estados comuns antes de reformular telas. Em seguida, tratar sidebar, registro das páginas e o destino Settings. A primeira implementação deve manter as funcionalidades e regras de negócio; a evolução de Notes, Focus, Tasks e demais telas segue o cronograma e os gates acima.

## Limitações da auditoria

- A análise foi estática; não foi feita inspeção visual interativa, teste em múltiplos monitores/DPI nem avaliação com usuários.
- A disponibilidade de nomes Lucide não pôde ser confirmada porque a biblioteca e sua versão não estão selecionadas no repositório.
- Não foram realizadas migrações, operações no banco, testes automatizados ou alterações de código como parte desta auditoria.
