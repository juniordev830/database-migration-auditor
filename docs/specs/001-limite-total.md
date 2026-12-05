# 001: limite de leitura de um plano de migrações

## Objetivo

Limitar o volume de entrada do auditor estático antes de analisar o plano.
O limite individual não substitui um limite por lote de arquivos.

## Aceitação

- A CLI avançada aplica um orçamento padrão de 50 MB para o conjunto de
  entradas. `--max-total-bytes` permite adotar um limite menor.
- A contagem usa bytes lidos, incluindo o BOM. Um arquivo exatamente no
  limite continua aceito; o programa só lê um byte extra para detectar excesso.
- O limite por arquivo e o limite total são independentes. Um plano acima
  do limite falha antes da análise, sem emitir relatório parcial nem
  sobrescrever um relatório existente. Nenhum SQL é executado.
- Cobrir bytes ASCII e UTF-8, limite exato e o comando real com dois arquivos
  pequenos, sem criar grandes arquivos de teste.
