# CookieScript — pronto

Um comando só: `python3 cookie.py run arquivo.cookie`

O `cookie` escolhe o motor sozinho:
- **Nativo** (compila para binário, sem Python no programa final, ~20x mais rápido que Python,
  memória automática e segura): quando o programa cabe nele.
- **Núcleo Python**: quando usa `rota`, `tela`, `kernel`/GPU, `tente/pega` ou os módulos antigos
  (`filesystem.`, `network.`, `database.`...). Avisa no stderr qual motor usou.

Forçar: `--motor nativo` ou `--motor python`. Binário solto: `python3 cookie.py compile arq.cookie -o prog`.

## Nativo hoje (cookiec.py, detalhes em NATIVO.md)
Tipos inferidos, fn (recursão, especializada por tipo), se/senao, enquanto, para, vetores, texto com `${}`.
Módulos portados: texto (maiusculas, minusculas, aparar, contem, comeca_com, termina_com, posicao, fatia,
repetir, substituir, dividir, juntar), arquivo (ler_arquivo, escrever_arquivo, existe_arquivo),
tempo (agora, agora_unix, dormir), matemática (raiz, seno, cosseno, exp, log, abs, minimo, maximo, piso,
teto, arredondar, potencia, pi), conversão (inteiro, real, texto), entrada(), argumento().

## Ainda só no núcleo Python (portar para o nativo é o roteiro)
rota/tela (servidor e página), GPU/tensores, tente/pega, struct/dicionário, módulos network, crypto,
database, json, xml, logging, system, html, webservice, encoding. O compilador em si ainda é escrito
em Python e precisa de gcc/clang.

## Testes
python3 -m pytest tests -q
