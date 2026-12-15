# CookieScript — núcleo único

Um arquivo, um parser, uma estrutura. O mesmo `.cookie` descreve **compute**, **backend** e **frontend**,
e é compilado de forma determinística (sem IA no caminho) para Python + um motor de tensores com fusão.

```
app "Brilho" porta 3000

kernel onda(x, f)   = seno(x * f) ** 2                       # COMPUTE: expressão pura, vira 1 kernel fundido
kernel brilho(x, f) = onde(onda(x, f) > 0.5, onda(x, f) * 2, raiz(x) * 0.5)

dados = fixa(lin(0, 1, 5_000_000))                           # nasce e fica no dispositivo

rota GET /api/media {                                        # BACKEND
  f = q.f ou 6.28                                            # ?f=10 na URL
  y = brilho(dados, f)
  retorna {"media": media(y), "amostra": y}                  # vetor sai como {n, amostra}, nunca inteiro
}

tela "/" {                                                   # FRONTEND
  titulo "Brilho na GPU"
  entrada f "frequência"
  botao "Calcular" -> /api/media
}
```

```
python cookie.py run exemplos/app.cookie     # sobe servidor + abre a tela
python cookie.py bench                       # mede op-a-op x fundido na SUA máquina/GPU
python cookie.py doctor                      # mostra o backend escolhido
python -m pytest tests/test_nucleo.py -v
```

## Linguagem (resumo)

| | |
|---|---|
| variáveis / funções | `x = 1`, `fn soma(a, b = 2) { retorna a + b }` (dentro de `fn`/`rota`, atribuir a um nome global já existente altera o global) |
| controle | `se / senao se / senao`, `para i em intervalo(5)`, `enquanto`, `parar`, `continuar`, `tente { } pega erro { }` |
| lógica | `e`, `ou`, `nao` (escalares, com curto-circuito) · `&`, `\|` (elementwise em vetores) · `onde(cond, a, b)` |
| texto | `"Olá ${nome}, ${x * 2}"` |
| módulos Python | `usar "requests"`, `usar "xml.etree.ElementTree" como etree` |
| compute | `kernel nome(args) = expressão` — um kernel é uma expressão pura; chamadas encadeadas se fundem |
| backend | `rota GET /api/x { ... }`, `rota POST ...`, `rota GET /item/:id { retorna q.id }` — `q` = query + corpo JSON + parâmetros do caminho |
| frontend | `tela "/" { titulo, texto, entrada nome "dica", botao "x" -> [POST] /rota, saida }` (um item por linha) |
| aliases do legado | `if else for in while function return and or not true false null` continuam valendo |

Palavras reservadas (não servem de nome de variável): `se senao para em enquanto fn retorna parar continuar tente pega usar como e ou nao verdadeiro falso nulo`.
Funções pré-definidas: `lin zeros ones sequencia aleatorio vetor seno cosseno tangente tanh raiz exp log piso teto quadrado absoluto maior menor onde soma media maximo minimo fixa tamanho amostra lista mostra texto inteiro decimal json de_json ler escrever http intervalo agora dorme erro info pi`.

## Como a carga na GPU é reduzida

Operações elementwise são limitadas pela **largura de banda de memória**, não pela conta. `seno(x*f)**2 + raiz(x)*0.5`
feita op a op lê e escreve o vetor inteiro na VRAM a cada operação. Aqui:

1. **Avaliação preguiçosa + fusão.** Expressões só montam um grafo. Quando o valor é necessário, o grafo vira **um** programa que passa uma vez pelos dados.
2. **Subexpressões repetidas são calculadas uma vez** (`onda(x, f)` chamada duas vezes em `brilho` vira uma conta só).
3. **Reaproveitamento de buffers** (inclusive in-place): memória temporária ≈ número de valores vivos ao mesmo tempo, não número de operações.
4. **Dados residentes no dispositivo**; só voltam ao host em `lista()`. Mostrar/serializar um tensor calcula **só a amostra** (`amostra(x, 8)`), não o vetor.
5. **Segundo consumo materializa.** Se o mesmo vetor é reduzido duas vezes (`media(y)`, `maximo(y)`), ele é calculado uma vez e guardado. `fixa(x)` força isso.
6. **float32 por padrão** (float64 é 1/32–1/64 da velocidade em GPU de consumo; `COOKIE_PRECISAO=64` para mudar) e **programas compilados são cacheados** pela estrutura.
7. Um pedido por vez no dispositivo (trava no servidor).

Backends (`COOKIE_BACKEND=auto|cupy|torch|numpy`; `auto` só tenta GPU se achar `nvidia-smi` ou Apple Silicon):

| backend | fusão | observação |
|---|---|---|
| `cupy` | **1 kernel CUDA** por programa (`ElementwiseKernel` gerado) | `pip install cupy-cuda12x` |
| `torch` (cuda/mps) | não: sequência de ops sem alocar temporários | já está no `requirements.txt` |
| `numpy` (CPU) | em blocos que cabem no cache | padrão sem GPU |

### O que foi e o que NÃO foi verificado
- **Verificado (CPU, 34 testes):** corretude contra numpy, fronteira de blocos, reuso de buffer, CSE, laços longos, servidor HTTP real, mapeamento de erro para linha do `.cookie`. Em CPU, 10 milhões de pontos: ~3× mais rápido e pico de memória 130 MB → 1 MB (`cookie bench`).
- **Verificado sem GPU:** o corpo CUDA gerado compila como C++ e produz os mesmos números da CPU para cada operação.
- **NÃO verificado:** execução em GPU de verdade (cupy e torch). Os caminhos existem e têm fallback (se o kernel não compilar, cai no caminho sem fusão e avisa no stderr), mas nunca rodaram em hardware. **Rode `python cookie.py bench` na sua GPU** — ele imprime o backend, os tempos, o ganho e o erro numérico entre os dois caminhos.

## Limitações atuais (honestas)
- Tensores são **vetores 1-D de float**. Não há matmul/convolução/2-D ainda (essas já são bem otimizadas em bibliotecas; o ganho aqui é em cadeias elementwise + reduções).
- Redução fundida com a conta (`ReductionKernel`) ainda não: o cupy faz kernel fundido **e depois** a soma.
- O torch usa `out=` com reuso de buffer, mas sem fusão em kernel (no Windows o `torch.compile` não tem Triton oficial).
- Funções precisam ser definidas **antes** de serem chamadas (sem hoisting).
- O `.cookiescript` antigo (VM linha a linha), o modo híbrido com IA (`front/back/nativo`) e a IDE web continuam como estavam: **ainda não foram migrados** para o núcleo. `cookie run` escolhe o núcleo novo para `.cookie` ou quando há `kernel`/`rota`/`tela`.
- Os módulos antigos (`filesystem.`, `network.`, `database.`, `xml.`, `logging.`, `system.`...) **não foram portados**; no núcleo novo use `usar "módulo"` (qualquer pacote Python), `ler/escrever/http/json`.
- Sem sandbox/autenticação: o servidor escuta só em `127.0.0.1` (mude com `COOKIE_HOST`, sabendo do risco).

## Tamanho do código
Núcleo novo: `cookie_lang.py` + `cookie_tensor.py` ≈ 1.070 linhas.
O que ele substitui (VM + 10 módulos + modo híbrido + gerador por IA): ≈ 2.810 linhas, e o modo híbrido exigia baixar um modelo de IA (torch/transformers) e dava resultado não determinístico.
Menos linhas não significa paridade de recursos: veja a lista de módulos não portados acima.
