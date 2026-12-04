# sola-audio

Áudio da Bíblia Livre para o botão **Ouvir** do [Sola](https://solabiblia.com.br), gerado com o [Piper](https://github.com/OHF-Voice/piper1-gpl) (voz `pt_BR-faber-medium`, CC0) e publicado no Cloudflare Pages (`sola-audio-pages.pages.dev`, o endereço principal, sem limite de tamanho de repositório) e no GitHub Pages (reserva, até 1 GB).

- `gerar.py` sintetiza cada versículo, junta o capítulo com 300 ms entre versículos e codifica uma vez em Opus 24 kbps (`audio/<LIVRO>/<cap>.ogg`), com `audio/<LIVRO>/tempos.json` (início de cada versículo, duração e hash do texto) e `audio/indice.json` (livros e capítulos com áudio).
- `.github/workflows/gerar.yml` (manual, *Actions › Gerar áudio › Run workflow*): divide os livros entre várias máquinas, gera e publica tudo no Pages. **O áudio não é commitado**: cada execução gera de novo e substitui a publicação anterior, para o repositório não acumular arquivos grandes no histórico.
- O texto vem de `data/bibles/blivre/` do repositório [logos-biblia](https://github.com/khennedysantos/logos-biblia). Quando o texto mudar, rode o workflow de novo.
- Pronúncias erradas: acrescente em `pronuncia.json` (lista inicial feita pelo Muse, dez/2026) (grafia que soa certo ou `[[ fonemas do espeak ]]`).

Tamanho: ~10 MB por hora de fala; a Bíblia toda (~75 h) dá ~750 MB, abaixo do limite de 1 GB do Pages.

O Cloudflare não responde a pedidos por trecho (Range), que o Safari usa para tocar áudio: por isso o site baixa o capítulo inteiro e toca a cópia da memória (blob), o que também deixa pular de versículo sem depender do servidor. Os secrets `CLOUDFLARE_API_TOKEN` e `CLOUDFLARE_ACCOUNT_ID` ficam no repositório; sem eles, só o GitHub Pages é publicado.
