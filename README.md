# Database Migration Auditor

**Navegação** · [Estado](#estado) · [Como executar](#como-executar) · [Testes](#testes) · [Código e estudo](docs/ENGENHARIA_REVERSA.md)

Revisor estático de scripts SQL para identificar comandos destrutivos e atribuir níveis de risco. **Não se conecta ao banco nem executa migrações.** Saída JSON e código de saída 2 quando há operações de alto risco.

<!-- mapa-arquitetura: referencia-2026-12-17 -->
## Mapa da arquitetura

As duas interfaces analisam texto SQL localmente. Nenhuma delas abre conexão com um banco nem executa a migração.

```mermaid
flowchart TD
  subgraph MAPA["Fluxo do projeto"]
    A("CLI de arquivo único<br/>audit.py")
    B("CLI de planos de migração<br/>advanced_audit.py")
    C("Carregamento e ordem do plano<br/>migration_plan.py")
    D("Motor de regras avançado<br/>sql_risk_engine.py")
    E("Tokens, literais e cláusulas externas<br/>sql_lexer.py")
    G("Leitura limitada de arquivos regulares<br/>input_files.py")
    F("Relatório de revisão<br/>audit.py e advanced_audit.py")
    A -->|"lê arquivo"| G
    C -->|"lê arquivos"| G
    A -->|"separa comandos e trata literais"| E
    A -->|"emite relatório simples"| F
    B -->|"carrega e verifica plano"| C
    C -->|"analisa cada migração"| D
    D -->|"interpreta comandos com"| E
    B -->|"formata e publica achados"| F
  end
  classDef componente fill:#f1f3ff,stroke:#8b80ad,color:#222440;
  classDef resultado fill:#e6f4ea,stroke:#82a993,color:#20362b;
  class A,B,C,D,E,G componente;
  class F resultado;
  style MAPA fill:#e4e8fb,stroke:#9b8cba,color:#232642;
```

Código e referência: [`audit.py`](audit.py) · [`advanced_audit.py`](advanced_audit.py) · [`migration_plan.py`](migration_plan.py) · [`sql_risk_engine.py`](sql_risk_engine.py) · [`sql_lexer.py`](sql_lexer.py).

## Estado

**MVP funcional / projeto inicial de portfólio.** Implementa o núcleo descrito abaixo, mas não é produto pronto para produção.

## Como executar

```bash
python audit.py examples/migration.sql
python audit.py examples/migration.sql --format summary --fail-on medium
```

Por padrão, a CLI retorna JSON e encerra com código 2 quando encontra risco alto. `--fail-on` aceita `high`, `medium`, `low` ou `none` para definir o limiar do código de saída. `--format summary` apresenta contagens e achados em texto para leitura no terminal.

Use `--format counts` para compartilhar só o total e as contagens por
severidade em JSON, sem caminhos nem trechos de SQL. O limiar de falha segue
o mesmo `--fail-on`, independentemente do formato.

`--report-min-severity medium` omite achados de baixa severidade em
qualquer formato e ajusta os totais exibidos. A saída do processo ainda
considera todos os achados. Por exemplo, `--fail-on low --report-min-severity
medium` retorna 2 mesmo se a única ocorrência estiver oculta no relatório.

## Testes

```bash
python -m unittest discover -s tests -v
```

O GitHub Actions executa a suíte em [tests/](tests/) automaticamente em pushes e pull requests. As duas CLIs aceitam arquivos UTF-8 com ou sem BOM; o limite considera o tamanho em bytes do arquivo antes da leitura do SQL. A CLI avançada identifica o arquivo com codificação inválida e indica que ele precisa estar em UTF-8; nesse caso, nenhum relatório anterior é sobrescrito.

## Segurança e limitações

As duas CLIs usam um [analisador léxico](sql_lexer.py) que separa comandos por ponto e vírgula apenas fora de literais, identificadores e comentários. Na detecção de `UPDATE` e `DELETE FROM` sem filtro, apenas um `WHERE` no nível externo da instrução conta como cláusula de filtro: um `WHERE` dentro de uma subconsulta entre parênteses não impede o alerta alto. A CLI avançada também verifica tautologias simples na cláusula externa. Isso não demonstra que um filtro existente é seletivo. A análise é estática: não interpreta SQL dinâmico, não simula o estado real do banco e não cobre toda a gramática dos dialetos SQL. Ausência de alertas não comprova que uma migração é segura; faça revisão humana antes de aplicá-la.

## Evolução planejada

Avaliar um parser baseado em AST e ampliar a cobertura por dialeto. A CLI avançada já exporta SARIF; a simulação em banco isolado não é oferecida.

---
Projeto de Engenharia de Software mantido na conta [juniordev830](https://github.com/juniordev830).


## Motor avançado de auditoria (API adicional)

A CLI original `audit.py` continua disponível para um arquivo por vez. A nova
`advanced_audit.py` analisa múltiplos arquivos, com separação lexical que
reconhece comentários, literais SQL, identificadores entre aspas/colchetes,
strings PostgreSQL com delimitadores dollar-quote e blocos de comentários
aninhados. O analisador **nunca executa SQL**.

```bash
python advanced_audit.py examples/migration.sql --format json
python advanced_audit.py examples/migration.sql --format sarif --fail-on medium
python advanced_audit.py examples/migration.sql --format markdown
python advanced_audit.py examples/migration.sql --format csv --output report.csv
python advanced_audit.py migrations/V1__users.sql migrations/V2__orders.sql
python -m unittest discover -s tests -v
```

### Novas verificações

| Categoria | Exemplos | Nível típico |
| --- | --- | --- |
| Destrutiva | DROP TABLE, TRUNCATE, DROP COLUMN, VACUUM FULL | Alto |
| Mutação sem filtro | DELETE/UPDATE sem WHERE ou WHERE TRUE / 1=1 | Alto |
| Integridade | NOT NULL sem DEFAULT, MERGE sem ON | Alto |
| Permissões | GRANT ALL, REVOKE | Alto / médio |
| Bloqueios | CREATE INDEX sem CONCURRENTLY, LOCK TABLE | Médio |
| Alterações | ALTER TABLE, RENAME, DROP INDEX, CREATE EXTENSION | Médio |
| Criação | CREATE TABLE, CREATE SCHEMA, CREATE INDEX CONCURRENTLY | Baixo |
| Plano | Versões repetidas, ordem incorreta, CREATE TABLE duplicado | Alto / médio |

O analisador usa o local real do início de cada instrução nas saídas JSON e
SARIF. Os literais de string reconhecidos pelo lexer são ocultados nos trechos de SQL dos relatórios para reduzir
a exposição de dados sensíveis. Identificadores e números podem aparecer; use os formatos agregados `counts` ou `rule-counts` para evitar trechos e caminhos no relatório, e não compartilhe mensagens de erro sem revisão. Os formatos agregados também emitem diagnósticos genéricos em falhas de processamento, sem caminho de arquivo ou conteúdo SQL. CSV protege células iniciadas por caracteres
de fórmula de planilha. A API Python oferece `split_statements`,
`audit_sql`, `audit_plan`, `to_sarif`, `to_json`, `to_csv` e
`to_markdown`.

A CLI aceita `--fail-on high|medium|low|none`, `--no-order-check`,
`--max-file-bytes` e `--output`. O padrão limita cada arquivo a 2 MB e
retorna código 2 se encontrar risco alto; erros de entrada também retornam 2.
Para compartilhar só números, use `--format counts`: JSON com a versão, o total e
as contagens por severidade, sem nomes de arquivos ou trechos de SQL. O
limiar de saída `--fail-on` continua funcionando normalmente. Para também ver
quantas vezes aparece cada regra, use `--format rule-counts`. Esse formato
acrescenta o mapa `rules`, ordenado pelo identificador da regra, sem incluir
nomes de arquivos, linhas ou trechos SQL.

Para destacar os riscos prioritários, use `--report-min-severity medium` ou
`high`. O relatório e suas contagens mostram apenas ocorrências nesse nível
ou acima. O código de saída continua verificando **todos** os resultados
com `--fail-on`, inclusive os omitidos da visualização.

Na CLI avançada, stdout e `--output` geram os mesmos bytes UTF-8 sem BOM,
independentemente da codificação do terminal. O CSV preserva CRLF.
Ao gravar em arquivo, a CLI prepara o relatório no mesmo diretório e só
substitui a versão anterior depois de concluir a escrita. Se a publicação
falhar, o relatório anterior permanece. O novo arquivo usa as permissões
restritas do arquivo temporário nas plataformas que as suportam.
Veja a [especificação da saída](docs/specs/002-saida-utf8.md).

Nos dois relatórios SARIF, nomes locais com espaços, acentos ou cerquilha são
escapados na referência do arquivo. Caminhos relativos permanecem relativos;
caminhos absolutos usam URI `file:`. Os demais formatos não mudam.

O relatório SARIF pode ser armazenado como artefato de CI ou integrado a
uma etapa de análise de código.

### Limites e precauções

- Trata-se de um **analisador lexical e heurístico**, não de parser completo
  para PostgreSQL, MySQL, SQL Server ou outros dialetos.
- Não interpreta SQL dinâmico, branches de procedimentos, dependências de
  tabelas, estatísticas do banco, planos de execução ou locks reais.
- A análise de plano verifica padrões de nomes de migração (Flyway ou prefixo
  numérico), versões duplicadas e recriações de tabelas entre arquivos. Na CLI
  avançada, informar o mesmo arquivo por caminhos equivalentes conta como
  duplicidade; arquivos distintos não são confundidos por terem conteúdo igual.
  Isso não substitui um catálogo real nem o histórico do banco.
- Um resultado de risco baixo **não autoriza execução em produção**.
  Faça backup, revisão humana, ensaios em staging e plano de rollback.
- Scripts com aspas ou comentários malformados geram achado alto, em vez de
  tentar executar ou corrigir o SQL automaticamente.
- Não carregue migrações de origem não confiável sem isolamento apropriado;
  embora não execute SQL, o processo lê arquivos locais.

## Guia para contribuir

Veja o [roteiro de testes e manutenção](docs/GUIA_DE_VALIDACAO.md) para validar mudanças com comandos e cenários específicos deste projeto.

`load_migrations()` aplica o limite configurado aos bytes reais lidos, antes da decodificação UTF-8, e lê no máximo `limite + 1` bytes mesmo se o arquivo crescer. Limites nulos, booleanos ou fracionários são rejeitados. Isso evita análises de tamanho ilimitado em integrações com a biblioteca.

## Código e roteiro de estudo

Que vantagem um analisador léxico traz ao distinguir comandos de texto ou comentários? O [guia de engenharia reversa](docs/ENGENHARIA_REVERSA.md) reúne o mapa dos módulos e uma pergunta técnica baseada no projeto.


### Limite do plano na CLI avançada

`advanced_audit.py` lê até 50 MB de SQL no total, além do limite
individual de cada arquivo. Use `--max-total-bytes` para reduzir o
orçamento e `--max-file-bytes` para controlar o limite por arquivo.
A conta usa bytes de entrada, inclusive o BOM UTF-8. Se o limite for
excedido, não há relatório parcial e o relatório anterior é preservado.

```bash
python advanced_audit.py examples/migration.sql --max-total-bytes 50000
```

Veja a [especificação](docs/specs/001-limite-total.md). O orçamento de
entrada não representa o consumo exato de memória do analisador.

## Candidato interno e medição

Consulte o [guia do candidato de fontes 0.1.0](docs/CANDIDATO.md). Ambas as CLIs recusam arquivos não regulares, limitam os bytes lidos e preservam aliases de arquivos regulares. O pacote reproduzível é para validação interna; não há licença autoral declarada nem publicação comercial.
