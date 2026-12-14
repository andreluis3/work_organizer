# SQLite e dependências legadas

`preparar_banco()` é o ponto central de inicialização. As migrações ficam em
`bootstrap.py`, usam `PRAGMA user_version` e executam dentro de uma transação.
Ao adicionar uma migração, registre a próxima versão no dicionário `MIGRACOES`.

## Dívida técnica: `tasks` e `tarefas`

O módulo atual de Tasks armazena tarefas em `tasks`. A tabela legada `tarefas`
permanece separada e é referenciada por `pomodoro.tarefa_id`. Não copie nem
unifique registros entre elas sem uma decisão arquitetural e um plano de
migração de dados. Esta sprint preserva ambas as tabelas e a chave estrangeira
existente.

As tabelas legadas `progresso_usuario`, `metas`, `pomodoro` e `history` também
são mantidas. A aplicação ainda tem consumidores históricos desses schemas;
mapear e retirar essas dependências fica para uma decisão futura.
