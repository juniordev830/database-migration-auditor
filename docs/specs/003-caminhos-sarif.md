# Caminhos de arquivo nos relatórios SARIF

As duas CLIs devem apontar para o arquivo correto mesmo se o nome tiver
espaços, acentos, porcentagem ou cerquilha.

- Um caminho relativo permanece uma referência relativa e seus caracteres
  especiais são escapados sem perder a estrutura de pastas.
- Um caminho absoluto é representado como URI local `file:`.
- Somente o campo SARIF `artifactLocation.uri` muda. Linha, coluna,
  severidade, limites, códigos de saída e outros formatos ficam iguais.
- A conversão é offline: não abre URI, não conecta a banco e não roda SQL.
