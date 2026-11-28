# Engenharia reversa e estudo — Database Migration Auditor

## Objetivo e fluxo

Revisão estática de scripts e planos de migração SQL. sql_lexer.py separa tokens, sql_risk_engine.py aplica regras e migration_plan.py organiza a revisão dos arquivos. O processo produz achados para revisão humana.

**Tecnologias identificadas** · Python, SQL.

**Revisão de referência** · `8e9bce360f0b`.

## Mapa do código

| Caminho | Papel de leitura | Símbolos selecionados |
| --- | --- | --- |
| [advanced_audit.py](../advanced_audit.py) | Implementação | `parser`, `render`, `main` |
| [audit.py](../audit.py) | Implementação | `sarif_report`, `audit`, `main` |
| [examples/migration.sql](../examples/migration.sql) | Script de persistência ou exemplo SQL | — |
| [migration_plan.py](../migration_plan.py) | Implementação | `Migration`, `Migration.__post_init__`, `Migration.version`, `_issue`, `_tables_in_statement`, `audit_plan`, `load_migrations` |
| [sql_lexer.py](../sql_lexer.py) | Implementação | `SqlLexError`, `Token`, `Token.upper`, `Token.is_identifier`, `Token.identifier`, `Statement`, `Statement.words`, `Statement.first`, `Statement.significant` |
| [sql_risk_engine.py](../sql_risk_engine.py) | Implementação | `Finding`, `Finding.__post_init__`, `Rule`, `_words`, `_has_pair`, `_where_is_unrestricted`, `classify`, `audit_sql`, `counts` |

## Configuração e referências

Referências existentes: [docs/GUIA_DE_VALIDACAO.md](GUIA_DE_VALIDACAO.md).

## Roteiro de estudo e desenvolvimento

1. Comece pelo fluxo descrito acima e localize seus pontos de entrada no mapa. Acompanhe uma entrada válida até a transformação ou a resposta.
2. Abra um teste relacionado ao fluxo e descreva qual regra ele protege. Compare o tratamento esperado para entradas válidas, inválidas e nos limites.
3. Ao adicionar uma regra, determine qual módulo controla o dado e cubra o caso nesse nível. Em seguida, confira o efeito no comando, na API ou na interface de entrada.

**Pergunta de entrevista**

Que vantagem um analisador léxico traz ao distinguir comandos de texto ou comentários?

## Testes versionados

Arquivos para começar a leitura dos cenários de teste: [tests/test_audit.py](../tests/test_audit.py), [tests/test_cli.py](../tests/test_cli.py), [tests/test_migration_plan.py](../tests/test_migration_plan.py), [tests/test_size_limit.py](../tests/test_size_limit.py), [tests/test_sql_lexer.py](../tests/test_sql_lexer.py), [tests/test_sql_risk_engine.py](../tests/test_sql_risk_engine.py).

Os comandos e versões de runtime usados no CI ficam em [.github/workflows/ci.yml](../.github/workflows/ci.yml).

[Voltar ao README](../README.md).
