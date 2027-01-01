# Gerador de Relatórios de Despesa de Viagem

Programa desktop em Python para organizar os comprovantes de uma viagem, ler valor, data, estabelecimento e categoria (OCR local ou IA) e montar o pacote de reembolso: planilha Excel RDV, PDF resumo e comprovantes separados por categoria.

A tela lembra o app Gerar_Relatorio: projeto no topo, trabalho em abas e opção de tema claro ou escuro.

Versão atual: **1.0.1**.

A versão compilada para Windows, com as notas desta release, está em:
[github.com/luisgustavoalmeida/Relatorio-de-despesa-de-viagem/releases](https://github.com/luisgustavoalmeida/Relatorio-de-despesa-de-viagem/releases)

## Telas

A janela abre maximizada e se ajusta à área útil do monitor e à escala da tela. O tamanho e a posição escolhidos ficam guardados para a próxima abertura. Os diálogos também se encaixam na área visível do monitor.

### Dados do projeto

Cabeçalho da viagem, observações e assinatura do funcionário. Os botões **Salvar dados** e **Abrir pasta de notas** ficam nesta aba.

### Notas e relatório

Lista de comprovantes à esquerda, prévia da imagem no centro e conferência à direita (zoom, recorte, rotação e correção dos campos). Os divisores das três colunas podem ser arrastados; a proporção fica guardada.

O fluxo da lista usa os botões **1. Abrir pasta**, **2. Atualizar lista** e **3. Ler dados**. O botão **Incluir consumo sem nota** lança um gasto quando não há comprovante. O botão direito na lista abre as ações da nota, inclusive girar, recortar, páginas do PDF e restaurar. A faixa de baixo mostra o que o programa está fazendo e o progresso.

### Diárias de alimentação

Informe o início e o fim, clique em **Usar este período**, cadastre cada valor de diária e marque no calendário os dias daquele valor. Cada valor tem uma cor e uma legenda. Clique no quadrado da cor para alterá-la; um valor novo recebe uma cor ainda livre. Para corrigir um dia, escolha o valor certo e clique de novo. Clicar no mesmo valor desmarca o dia.

A soma e a quantidade entram numa linha **Diária** do Excel RDV. Nota de refeição não reduz a diária.

### Prévia visual

Totais, adiantamento, saldo, diárias, pendências e composição dos gastos por categoria. Dá para filtrar por mês e ordenar a lista por valor, data ou categoria.

## O que o programa faz

- Cada viagem vira um projeto, com pasta própria para notas e relatórios
- OCR local gratuito (RapidOCR), sem internet. Se o Tesseract estiver instalado no Windows, ele entra como reserva. Se preferir, Gemini, OpenAI, Claude ou o modo Automático
- Cada PDF entra como uma nota (mesmo com várias páginas). Dá para escolher páginas, dividir o arquivo e rotacionar quando precisar
- Dá para incluir um consumo sem nota, quando o comprovante foi perdido ou o estabelecimento não emite nota. O valor entra no relatório e o pacote recebe uma declaração em PDF
- Marca nota repetida quando data, hora, valor e estabelecimento batem. Em cada linha há **Excluir esta**
- Delete tira a nota do relatório. Dá para desfazer com Ctrl+Z, pelo aviso amarelo ou restaurando na lista de excluídas
- Relatório completo com todas as notas ativas, por mês ou entre duas datas. O período da viagem na planilha RDV usa o início e o término do cabeçalho. Regenerar atualiza a pasta mesmo se ela estiver aberta no Explorador
- Diárias de alimentação marcadas no calendário, com quantidade e soma na linha Diária do Excel, no PDF resumo e na prévia
- Dá para cadastrar categorias extras nas regiões Diversas e Outros do modelo RDV
- Cabeçalho e assinatura podem ser reaproveitados entre projetos

## Pastas de um projeto

```
projetos/
  Nome_do_Projeto/
    projeto.json       # dados da viagem, notas e diárias
    notas/             # imagens e PDFs dos comprovantes
    notas/excluidas/   # notas tiradas do relatório
    notas/_separados/  # páginas de projetos antigos (não é mais gerado sozinho)
    notas/_trabalho/   # recortes de páginas de PDF
    output/            # Excel, PDF e comprovantes gerados
    meta/relatorios/   # metadados internos (não enviar)
```

Preferências, lista de projetos e cache de CNPJ ficam em `data/`:

```
data/
  user_settings.json
  projetos_registry.json
  cnpj_cache.json
  .env                 # chaves de API (não versionar)
```

Fluxo básico:

1. Arquivo → Novo projeto… (ou o botão **Novo projeto**)
2. Preencher a aba Dados do projeto
3. Abrir a pasta de notas e colocar as fotos/PDFs
4. Na aba Notas e relatório: **2. Atualizar lista** → **3. Ler dados** → conferir → **4. Gerar relatório**
5. Na aba Diárias de alimentação, marcar os dias se houver diária de refeição
6. Conferir o resumo na aba Prévia visual

O combobox no topo troca de projeto. O total da viagem aparece ao lado.

## OCR e IA

Por padrão usa RapidOCR 3 com ONNX Runtime (local e gratuito). Se o Tesseract estiver instalado no Windows, ele entra como reserva quando o OCR local falha.

Em Arquivo → Configurações… dá para mudar para Gemini, OpenAI, Claude ou Automático, gravar a chave, testar a conexão e escolher o modelo.

Formatos aceitos: JPG, PNG, WEBP, HEIC/HEIF, BMP, TIFF e PDF.

### Chave do Google Gemini

1. Entre em https://aistudio.google.com/apikey com a conta Google
2. Crie uma API key
3. No programa, abra Configurações, cole a chave, escolha Google Gemini (IA) e salve

Dá para cadastrar mais de uma chave Gemini e acelerar a extração em paralelo.  
A chave fica em `data/.env` (fora do Git). Não compartilhe esse arquivo.

Depois de ler com IA, **Ver conversa com a IA** mostra o pedido e a resposta usados naquela nota.

## Rodar em desenvolvimento

No Windows, o atalho mais simples é `executar.bat`: ele cria o ambiente `.venv` na primeira vez, instala as dependências e abre o programa.

Pelo terminal:

```bash
cd "Relatorio de despesa de viagem"
.\.venv\Scripts\Activate.ps1
python -m app
```

Dentro do programa: Ajuda → Manual e Ajuda → Sobre.

## Compilar para Windows (.exe)

O build gera uma pasta completa. O OCR precisa das bibliotecas ao lado do executável, então não adianta mandar só o `.exe`.

No Windows, `gerar-exe.bat` chama o script de compilação. Pelo terminal:

```bash
.\.venv\Scripts\Activate.ps1
python packaging\build.py
```

Saída:

- `dist/RelatorioDespesaViagem/` (pasta para usar)
- `dist/RelatorioDespesaViagem-v1.0.1-Windows.zip` (o que distribuir)

Quem receber extrai o ZIP e abre `RelatorioDespesaViagem.exe`. Envie a pasta inteira.

Conteúdo típico da pasta:

```
RelatorioDespesaViagem/
  RelatorioDespesaViagem.exe
  projetos/
  LEIA-ME.txt
  _internal/    # oculto; motor do programa (não apagar)
  data/         # oculto; preferências e chaves
  assets/       # oculto; modelo RDV, Manual, Sobre e assinaturas
```

## PDFs, consumo sem nota e categorias

Cada PDF na pasta de notas vira **uma** nota, mesmo com várias páginas (ex.: recibo Uber). Na prévia use ◀ ▶ para ver as páginas, **Páginas da nota** (menu: **Páginas desta nota…**) para tirar ou escolher folhas, **Separar notas** (menu: **Dividir PDF em várias notas…**) se o arquivo tiver comprovantes diferentes, e **Girar à esquerda** / **Girar à direita** para girar a página atual. Projetos antigos que já tinham páginas separadas continuam como estavam; use **Juntar PDF** (menu: **Reunir notas deste PDF**) para juntá-las de novo.

Quando não houver comprovante, use **Incluir consumo sem nota**. Informe o motivo (nota perdida, estabelecimento não emite nota ou outro motivo), o valor, a data, o estabelecimento e a categoria. No pacote, esse lançamento gera uma declaração em PDF e aparece na aba **Lançamentos** do Excel com as colunas Sem nota e Motivo.

As categorias padrão estão em `config.yaml`. Categorias extras: Relatório → Gerenciar categorias extras…

## Relatório gerado

Cada pacote fica em `projetos/<nome>/output/RDV_<início>_a_<fim>/` e contém:

- planilha Excel RDV (abas frente e verso, linha Diária abaixo de Refeições e aba Lançamentos)
- PDF resumo, com diárias e consumos sem nota
- PDFs dos comprovantes, separados por categoria

O relatório completo inclui o adiantamento no cálculo de reembolso. Relatórios por mês ou entre datas recortam as notas e as diárias do período; o adiantamento fica só no relatório completo, com uma observação no arquivo gerado.

## Estrutura do repositório

```
app/           # código
docs/telas/    # capturas e notas desta documentação
packaging/     # build PyInstaller e LEIA-ME.txt
assets/        # tema, modelo RDV, Manual e Sobre
data/          # estado local (gitignored)
projetos/      # uma pasta por viagem (gitignored)
config.yaml
executar.bat
gerar-exe.bat
```
