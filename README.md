# sola-audio

Áudio da Bíblia Livre e das páginas de leitura (confissões, catecismos, credos, família, obras clássicas) para o botão **Ouvir** do [Sola](https://solabiblia.com.br), gerado com o [Piper](https://github.com/OHF-Voice/piper1-gpl) (voz `pt_BR-faber-medium`, CC0) e publicado no Cloudflare Pages (`sola-audio-pages.pages.dev`, o endereço principal, sem limite de tamanho de repositório) e no GitHub Pages (reserva, até 1 GB).

- `gerar.py` sintetiza cada versículo, junta o capítulo com 300 ms entre versículos e codifica uma vez em Opus 24 kbps (`audio/<LIVRO>/<cap>.ogg`), com `audio/<LIVRO>/tempos.json` (início de cada versículo, duração e hash do texto) e `audio/indice.json` (livros e capítulos com áudio).
- **Páginas de leitura** (dez/2026): `gerar.py` lê do HTML gerado de cada página exatamente os trechos que o `ouvir.js` do site lê (título, pergunta, resposta, parágrafo…), lê "João 3:16" como "João 3, versículo 16", os números romanos e as abreviações, e grava `audio/p/<endereço>/<n>.ogg` em partes de até ~15 min, com `audio/p/<coleção>/tempos.json` (por página: início de cada trecho, duração, hash do texto e início de cada parte; a coleção é `confissoes/heidelberg`, `familia/marco`, `leituras/calvino/institutas`…) e a lista das coleções no `indice.json` (`paginas`).
- `.github/workflows/gerar.yml` (manual, *Actions › Gerar áudio › Run workflow*): o `escopo` diz o que gerar — Bíblia (`nt`, `at`, `salmos`, `tudo`, `MAT,PSA`) e/ou páginas (`confissoes`, `familia`, `leituras`, `pais`, `acervo`, ou um endereço como `confissoes/heidelberg`); `nada` só publica de novo. Divide o trabalho entre várias máquinas, gera e publica no Pages. **O áudio não é commitado**: cada execução substitui a publicação anterior, para o repositório não acumular arquivos grandes no histórico. Para nada sumir, o que não foi gerado é baixado do ar (`completar`), uma página pedida cujo texto não mudou também (marque `refazer` para sintetizar de novo, por exemplo depois de mexer no `pronuncia.json`), e a publicação é recusada (`conferir`) se o índice novo tiver menos livros, capítulos, coleções ou páginas que o publicado, ou um arquivo acima do limite do Cloudflare.
- A reserva no GitHub Pages leva a Bíblia, as confissões e a família; as leituras e os Pais ficam só no Cloudflare (a reserva tem 1 GB), e, se ele cair, essas páginas usam a voz do aparelho.
- O texto vem do repositório [logos-biblia](https://github.com/khennedysantos/logos-biblia) (`data/bibles/blivre/` e as páginas geradas). Quando o texto mudar, rode o workflow de novo com aquele escopo: o site confere o hash e, enquanto o áudio não for refeito, usa a voz do aparelho.
- Pronúncias erradas: acrescente em `pronuncia.json` (lista inicial feita pelo Muse, dez/2026) (grafia que soa certo ou `[[ fonemas do espeak ]]`).

Tamanho: ~10 MB por hora de fala; a Bíblia toda (~75 h) dá ~750 MB, abaixo do limite de 1 GB do Pages.

O Cloudflare não responde a pedidos por trecho (Range), que o Safari usa para tocar áudio: por isso o site baixa o capítulo inteiro e toca a cópia da memória (blob), o que também deixa pular de versículo sem depender do servidor. Os secrets `CLOUDFLARE_API_TOKEN` e `CLOUDFLARE_ACCOUNT_ID` ficam no repositório; sem eles, só o GitHub Pages é publicado.


## Esteira automática (dez/2026)

O workflow **Gerar áudio** roda sozinho todo dia às 04:23 de Brasília com o escopo `auto`: o `gerar.py mudancas`
compara o texto do site (a `main` do logos-biblia) com o que está publicado e gera só os livros da Bíblia com texto
diferente e as páginas de leitura novas ou mudadas (confissões, catecismos, família, leituras e Pais). Sem mudança, não
faz nada. À mão, `auto` também é o padrão do botão *Run workflow*.

## Comentários (`comentarios/`)

Comentários de outros autores para o Sola, publicados em `sola-comentarios.pages.dev` pelo workflow `comentarios.yml` (projeto do Cloudflare separado do áudio).

- `comentarios/dados/agostinho-joao.json`: os 124 sermões de Agostinho sobre João (inglês de Gibb e Innes, 1888, domínio público) e a tradução. Cada seção traz o versículo que explica (`v`). Vem do `agostinho_joao.py`, que lê o volume da CCEL.
- `comentarios/dados/spurgeon-salmos.json`: O Tesouro de Davi, de Spurgeon, Salmos 1 a 57 (só a exposição dele e a introdução de cada salmo), uma seção por versículo. Vem do `spurgeon_salmos.py`, que lê os volumes 1 e 2 do Projeto Gutenberg.
- A tradução é feita pelo Gemini no repositório `logos-biblia` (workflow `traduzir-gemini.yml`, etapa `comentarios`, branch `traducao-gemini-comentarios`). Para trazer: copie `obras/<obra>.json` de lá para `comentarios/dados/`.
- `montar.py` gera os arquivos por capítulo e o `indice.json`. Um capítulo só entra em português quando está todo traduzido. Copie o índice para `data/commentaries/autores.json` do `logos-biblia`.
