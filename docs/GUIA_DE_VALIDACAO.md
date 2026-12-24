# Guia de validação — Database Migration Auditor

## Estado e abrangência

Ferramenta Python de análise estática de SQL que não executa scripts no banco.

## Fontes para revisão

`audit.py`, `advanced_audit.py`, `sql_lexer.py`, `sql_risk_engine.py`, `migration_plan.py` e testes.

## Comandos de verificação

`python -m unittest discover -s tests -v`; `python audit.py examples/migration.sql --format summary --fail-on medium`.

Os testes automatizados devem ser revisados junto do código. Caso não tenham sido executados, registrar essa limitação no PR.

## Matriz de regressão

Testar comentários e strings contendo palavras SQL destrutivas, quoting, instruções multiline, falso positivo e código de saída para high/medium.

A regressão de filtros verifica os dois comandos CLI com arquivos inteiramente
fictícios, sem banco:

- `UPDATE documents SET code=(SELECT code FROM records WHERE active=1);`:
  risco alto, porque a subconsulta não filtra as linhas de `documents`.
- `DELETE FROM documents USING (SELECT code FROM records WHERE active=1) AS r;`:
  risco alto pelo mesmo motivo.
- Se houver um `WHERE` externo (por exemplo, `WHERE documents.id=r.id`),
  o risco normalmente passa a médio, sujeito à revisão.
- A CLI avançada também identifica `WHERE TRUE` externo mesmo quando há
  uma subconsulta anterior. As duas CLIs retornam código 2 por padrão
  para os casos altos, inclusive em JSON, SARIF e contagens.

A suíte `tests/test_nested_filters.py` valida a mesma análise nos dois
motores e na CLI, preservando o SHA-256 dos arquivos SQL e ocultando o
literal fictício no relatório. Não prova que um WHERE externo é seguro
ou que SQL de todos os dialetos é compreendido.

## Próximo incremento fundamentado

Não tratar análise textual como aprovação de migração produtiva. Adicionar casos reais anonimizados por dialeto sem conexão com banco.

## Critérios de contribuição

- [ ] Alteração atende comportamento verificável.
- [ ] Foi criada evidência de teste ou procedimento reproduzível.
- [ ] Nenhuma credencial ou dado pessoal foi versionado.
- [ ] O PR identifica claramente o que mudou e o que ainda falta.
