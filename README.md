# FilaMaker

![FilaMaker](recursos/filamaker.png)

Programa para Windows que faz o encaixe dos moldes (fila de impressão) **sem precisar do Photoshop**.
Usa o mesmo cálculo do script `Encaixe de moldes.jsx` do repositório
[scriptsphotoshop](https://github.com/luiggids-ux/scriptsphotoshop): o resultado é o mesmo, peça por peça.

## Como instalar

1. Abra a página **Releases** deste repositório e baixe `FilaMaker-Setup.exe` (versão "ultima-versao").
2. Rode o Setup. Não precisa ser administrador; ele instala na sua pasta de usuário e cria o atalho.

O GitHub gera um Setup novo sozinho a cada mudança no programa (aba **Actions**).

## Como usar

A tela é dividida em 3 partes, no estilo do Edge Print: à esquerda a grade e a lista de peças, no meio a
prévia do encaixe com réguas em cm (em cima a largura, do lado o comprimento) e à direita as configurações
(abas Arquivo, Encaixe e Relatório). Na barra de cima: adicionar peças, Calcular, + Adicionar peças, Salvar TIFF, Enviar para o RIP e Limpar encaixe.
Na prévia: ◀ ▶ troca de encaixe, − / + / Ajustar mudam o zoom (Ctrl + roda do mouse também), e a barra
de baixo mostra a posição do cursor em cm.

1. **Grade do pedido:** quantidade por tamanho (16 = PP). Vazia = cada JPEG entra 1 vez.
2. **Peças (JPEG):** adicione arquivos, pastas ou cole o caminho (vale unidade de rede e \\servidor).
   O tamanho, o lado (DIR/ESQ) e as "vezes por peça" são lidos no nome do arquivo, como no script.
   No quadro à direita: tamanho, vezes por peça, quantidade manual, girar 180° e deitar 90° das peças
   selecionadas. Clicar no "Sim"/"-" da lista troca só aquela peça.
3. **Arquivo do encaixe:** criar encaixe novo (largura e nome) ou **continuar um encaixe já salvo**
   (TIFF ou JPEG, um ou vários da mesma largura): as peças novas entram nos espaços em branco e o
   resultado é salvo como "<nome> continuado.tif". Comprimento máximo (até 825 cm).
4. **Como encaixar:** espaço entre as peças (4 mm), tolerância do branco, prioridade
   (menor comprimento ou organizado), par de mangas e vãos.

Clique em **Calcular encaixe**. Abre a **prévia** de cada encaixe com o relatório ao lado.
Faltou peça? **+ Adicionar peças**: coloque só as peças novas na lista e calcule de novo.
Elas entram nos espaços em branco do encaixe 1, depois do 2, e assim por diante, sem mexer nas peças
que já estavam; o que sobrar vai para um arquivo novo.

Se estiver bom, **Salvar TIFF** pergunta a pasta (abre na última usada) e grava nela:

- `ENCAIXE 01.tif`, `ENCAIXE 02.tif`... em 200 DPI, Adobe RGB (1998), compressão ZIP;
- o relatório `.txt` com as peças de cada encaixe e o comprimento total.

**Arrastar arquivos**: arraste JPEG ou pastas do Explorador de Arquivos direto para a lista.

**Guias da régua** (como no Photoshop): clique na régua de cima ou do lado e arraste para a prévia; a guia
mostra a distância do zero em cm. Arraste a guia para mudar de lugar, clique duplo para digitar a posição,
arraste de volta para a régua para apagar, ou use "Limpar guias". As guias não saem no TIFF.

**Separar peças soltas** (tesoura ✂ em "Ajustar as peças selecionadas", ou para todos os arquivos na aba
Encaixe): quando um JPEG tem várias peças com pelo menos a distância escolhida na aba Encaixe (padrão 1 mm, mínimo 1 mm) de branco entre elas, cada uma vira uma peça
própria e pode ir para um vão diferente. Pedaços mais próximos que isso continuam juntos. A quantidade
continua sendo a do arquivo.

**Enviar para o RIP** pergunta para qual impressora mandar e grava os TIFF direto na pasta quente dela.
As impressoras (nome + pasta quente do Edge Print, quantas precisar) ficam na aba Arquivo, em
"Impressoras do RIP" (+ Adicionar, Editar, Remover). Cada arquivo é gravado com outro nome e só vira `.tif` no final, então o
RIP nunca pega um arquivo pela metade. O relatório não vai para a pasta quente (fica na aba Relatório).
A barra de baixo mostra quantos o RIP já pegou (quando o arquivo sai da pasta).

## O que é igual e o que muda em relação ao script

- Igual: tirar o branco pelas bordas (varinha mágica), ler o formato, 4 mm entre as peças, giro 180°,
  deitar 90°, par de mangas, vãos, prioridade de menor comprimento, da direita para a esquerda,
  quebra em outro arquivo ao passar do comprimento máximo.
- A saída é um TIFF pronto (uma camada só). PSD com camadas ainda não.
- Cor: o encaixe sai em Adobe RGB (1998). Se o Photoshop estiver instalado, o programa usa o mesmo
  arquivo de perfil dele (`AdobeRGB1998.icc`). JPEG com outro perfil é convertido (colorimétrico relativo);
  JPEG sem perfil é usado como está.

## Para desenvolver

```
pip install -r requirements.txt pytest
python FilaMaker.py
python -m pytest testes
```

- `encaixe/calculo.py`: o cálculo do encaixe (cópia fiel do script).
- `encaixe/imagem.py`: abre o JPEG, tira o branco, recorta e lê o formato.
- `encaixe/existente.py`: lê um encaixe já salvo para continuar.
- `encaixe/processo.py`: junta tudo, prévia, TIFF e relatório.
- `encaixe/tela.py`: a tela (tkinter), com a prévia e as réguas.
- `recursos/`: ícone.
- `instalador/instalador.iss` e `.github/workflows/instalador.yml`: o Setup.exe.
