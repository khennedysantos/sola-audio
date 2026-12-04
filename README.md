# sola-audio

Áudio da Bíblia Livre para o botão **Ouvir** do [Sola](https://solabiblia.com.br), gerado com o [Piper](https://github.com/OHF-Voice/piper1-gpl) (voz `pt_BR-faber-medium`, CC0) e publicado pelo GitHub Pages.

- `gerar.py` sintetiza cada versículo, junta o capítulo com 300 ms entre versículos e codifica uma vez em Opus 24 kbps (`audio/<LIVRO>/<cap>.ogg`), com `audio/<LIVRO>/tempos.json` (início de cada versículo, duração e hash do texto) e `audio/indice.json` (livros e capítulos com áudio).
- `.github/workflows/gerar.yml` (manual, *Actions › Gerar áudio › Run workflow*): divide os livros entre várias máquinas, gera e publica tudo no Pages. **O áudio não é commitado**: cada execução gera de novo e substitui a publicação anterior, para o repositório não acumular arquivos grandes no histórico.
- O texto vem de `data/bibles/blivre/` do repositório [logos-biblia](https://github.com/khennedysantos/logos-biblia). Quando o texto mudar, rode o workflow de novo.
- Pronúncias erradas: acrescente em `PRONUNCIA` no `gerar.py` (grafia que soa certo ou `[[ fonemas do espeak ]]`).

Tamanho: ~10 MB por hora de fala; a Bíblia toda (~75 h) dá ~750 MB, abaixo do limite de 1 GB do Pages.
