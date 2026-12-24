# Candidato interno de fontes 0.1.0

Analisador local de texto SQL, sem banco, rede ou dependências de execução além
de CPython 3.10+. Não é uma licença de distribuição: os direitos autorais ainda
precisam ser definidos. O pacote não inclui o interpretador Python, dependências,
dados reais, credenciais ou relatórios.

No clone, execute:

```sh
python tools/package_candidate.py /tmp/auditor-candidato.zip
python -m unittest discover -s tests -v
python tools/benchmark.py
```

Duas gerações com os mesmos arquivos produzem os mesmos bytes; a criação usa
uma lista explícita de arquivos e exige um destino inexistente. O manifesto
registra a versão e SHA-256 de cada arquivo. Dentro do pacote extraído:

```sh
python audit.py examples/migration.sql --format counts
python advanced_audit.py examples/migration.sql --format rule-counts
```

Código 2 representa achados no limiar ou erro de entrada; confira se houve
relatório válido. Nenhuma migração é executada. Os formatos agregados omitem
caminhos e trechos de SQL; erros de processamento nesses formatos são genéricos.
Mensagens de uso do argparse e formatos detalhados não oferecem essa garantia.
Use arquivos regulares em um diretório confiável; aliases para arquivos regulares
continuam possíveis. O processo não é um sandbox de arquivos.

Para reverter, mantenha o pacote anterior e use sua versão do código. Não há
estado de banco nem esquema persistente para migrar. Preserve os relatórios que
precisa manter, pois a CLI avançada substitui atomicamente um destino explícito.
O benchmark usa apenas SQL fictício e mede leitura, análise, renderização e
validação da contagem, com mediana de cinco amostras após uma de aquecimento.
Não mede a segurança de uma migração real nem garante desempenho universal.

Em Linux com CPython 3.12.16, a mediana observada para 100, 1.000 e 5.000
instruções fictícias foi 1,43 ms, 14,00 ms e 42,07 ms, respectivamente.
A CI repete a medição sem impor um limiar de velocidade.
