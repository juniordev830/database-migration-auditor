# Codificação dos relatórios avançados

Relatórios redirecionados da CLI e relatórios gravados com `--output` devem poder ser lidos pelo mesmo consumidor, independentemente da codificação do terminal.

## Critérios de aceitação

- A CLI avançada escreve UTF-8 sem BOM em stdout e com `--output`, mesmo se a saída padrão do Python estiver configurada como ASCII.
- A mesma análise e formato produzem os mesmos bytes nos dois destinos. O CSV preserva CRLF e os demais formatos preservam os finais de linha do renderizador.
- Os campos, regras, limites e o código de saída por severidade continuam iguais. A CLI original não muda e nenhum SQL é executado.
