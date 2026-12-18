# Programa de encaixe de moldes

Programa para Windows que faz o encaixe dos moldes (fila de impressão) **sem precisar do Photoshop**.
Usa o mesmo cálculo do script `Encaixe de moldes.jsx` do repositório
[scriptsphotoshop](https://github.com/luiggids-ux/scriptsphotoshop): o resultado é o mesmo, peça por peça.

## Como instalar

1. Abra a página **Releases** deste repositório e baixe `Programa-de-encaixe-Setup.exe` (versão "ultima-versao").
2. Rode o Setup. Não precisa ser administrador; ele instala na sua pasta de usuário e cria o atalho.

O GitHub gera um Setup novo sozinho a cada mudança no programa (aba **Actions**).

## Como usar

1. **Grade do pedido:** quantidade por tamanho (16 = PP). Vazia = cada JPEG entra 1 vez.
2. **Peças (JPEG):** adicione os arquivos ou pastas. O tamanho, o lado (DIR/ESQ) e as "vezes por peça"
   são lidos no nome do arquivo, como no script. Dá para girar 180°, deitar 90° e pôr quantidade manual.
3. **Arquivo do encaixe:** largura do tecido, nome, comprimento máximo (até 825 cm) e pasta de saída.
4. **Como encaixar:** espaço entre as peças (4 mm), tolerância do branco, prioridade
   (menor comprimento ou organizado), par de mangas e vãos.

Clique em **Calcular encaixe**. Abre a **prévia** de cada encaixe com o relatório ao lado.
Se estiver bom, **Salvar TIFF e relatório** grava na pasta de saída:

- `ENCAIXE 01.tif`, `ENCAIXE 02.tif`... em 200 DPI, Adobe RGB (1998), compressão ZIP;
- o relatório `.txt` com as peças de cada encaixe e o comprimento total.

## O que é igual e o que muda em relação ao script

- Igual: tirar o branco pelas bordas (varinha mágica), ler o formato, 4 mm entre as peças, giro 180°,
  deitar 90°, par de mangas, vãos, prioridade de menor comprimento, da direita para a esquerda,
  quebra em outro arquivo ao passar do comprimento máximo.
- A saída é um TIFF pronto (uma camada só). PSD com camadas ainda não.
- Ainda não continua um encaixe que já existe (opção "Continuar no encaixe aberto" do script).
- Cor: o encaixe sai em Adobe RGB (1998). Se o Photoshop estiver instalado, o programa usa o mesmo
  arquivo de perfil dele (`AdobeRGB1998.icc`). JPEG com outro perfil é convertido (colorimétrico relativo);
  JPEG sem perfil é usado como está.

## Para desenvolver

```
pip install -r requirements.txt pytest
python "Programa de encaixe.py"
python -m pytest testes
```

- `encaixe/calculo.py`: o cálculo do encaixe (cópia fiel do script).
- `encaixe/imagem.py`: abre o JPEG, tira o branco, recorta e lê o formato.
- `encaixe/processo.py`: junta tudo, prévia, TIFF e relatório.
- `encaixe/tela.py`: a tela (tkinter).
- `instalador/instalador.iss` e `.github/workflows/instalador.yml`: o Setup.exe.
