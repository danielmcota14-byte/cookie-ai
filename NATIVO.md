# cookiec — CookieScript nativo

`.cookie` → C → binário (gcc/clang). Sem Python no programa final.

    python3 cookiec.py run exemplos/fib.cookie [--rapido] [-- args]
    python3 cookiec.py build arq.cookie -o saida
    python3 cookiec.py c arq.cookie          # mostra o C gerado
    python3 -m pytest tests -q

Suportado: int/real/lógico/texto, vetores (de tipo simples), fn com tipos inferidos e especializados
por chamada, recursão, se/senao, enquanto, para (intervalo ou vetor), parar/continuar, `${}`, `+=`.
Builtins: mostra, tamanho, adicionar, vetor, agora, argumento, raiz, seno, cosseno, exp, log, abs,
minimo, maximo, inteiro, real, texto, div. `/` sempre dá real; use `div(a,b)` para inteiro.

Segurança: limites de vetor, estouro de inteiro e divisão por zero abortam (código 101).
Memória: automática (contagem de referências + liberação ao fim de cada instrução), sem GC e sem borrow checker.
Variáveis de texto/vetor sem valor começam vazias, nunca NULL. `--sanitizar` roda sob ASan+LeakSanitizer.
Vetores são compartilhados por referência (`a = b` aponta para o mesmo vetor).

Ainda NÃO existe: tente/pega, dicionários, structs, vetor de vetores, variáveis globais dentro de fn, GPU, e a distribuição automática (rota/tela).
