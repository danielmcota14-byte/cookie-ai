
# CookieScript

### More possibilities. Less code.

**CookieScript é uma linguagem de programação completa criada para simplificar o desenvolvimento de software, reduzir a quantidade de código e reunir diferentes tecnologias em um único ambiente.**

Em vez de obrigar o desenvolvedor a organizar cada tecnologia como um projeto separado, CookieScript oferece uma estrutura unificada, com módulos Native, Backend e Frontend, além de interpretação própria e tradução assistida por inteligência artificial.

## Principais diferenciais

- **Menos código:** simplificação da escrita e redução de código repetitivo.
- **Facilidade de desenvolvimento:** uma estrutura unificada para trabalhar com diferentes tecnologias.
- **Arquitetura híbrida:** combine Native, Backend e Frontend no mesmo arquivo.
- **Tradução por IA:** transforme descrições e instruções em código de outras linguagens.
- **Flexibilidade:** escolha as tecnologias utilizadas em cada módulo.
- **Execução simples:** trabalhe com arquivos `.cookiescript`.
- **IDE própria:** ambiente web integrado para editar e desenvolver.

## ⚡ Motor nativo e comando único (novo)

`python3 cookie.py run arquivo.cookie` escolhe sozinho o motor: **nativo** (compila para binário, sem Python
no programa final, memória automática e segura) ou **núcleo Python** (rota, tela, GPU, tente/pega, módulos).
Detalhes e lista completa de funções: [PRONTO.md](PRONTO.md) e [NATIVO.md](NATIVO.md).

``` 
// ola.cookie
fn fatorial(n) {
  se n <= 1 { retorna 1 }
  retorna n * fatorial(n - 1)
}
nome = entrada("seu nome? ")
mostra("Oi, ${maiusculas(nome)}! 10! = ${fatorial(10)}")
palavras = dividir("um dois tres", " ")
para p em palavras { mostra(p, tamanho(p)) }
```
`cookie compile ola.cookie -o ola` gera um programa nativo independente.

## Núcleo único (novo)

Um arquivo `.cookie` descreve **compute (GPU), backend e frontend**, compilado de forma determinística, sem IA no caminho,
com um motor de tensores que funde operações para reduzir passadas pela memória da GPU.
Veja **[NUCLEO.md](NUCLEO.md)** e `exemplos/app.cookie`. Rodar: `python cookie.py run exemplos/app.cookie` ·
medir na sua GPU: `python cookie.py bench`.


# 🍪 CookieScript IDE

IDE web para a linguagem **CookieScript**. A `cookiescript_vm.py` interpreta os
`.cookiescript` chamando módulos prontos (arquivos, rede, matemática, tempo,
strings, JSON, XML, logging, sistema/hardware, HTML, webservice, banco de
dados) e uma IA (Claude Code local, Ollama local, ou uma API como Groq/OmniRoute/Grok)
ajuda a gerar e corrigir código dentro da IDE.

## Instalador Windows (CookieScriptSetup.exe)
Um `.exe` só que instala o projeto, associa a extensão `.cookiescript` ao ícone do cookie
mordido dos dois lados (`assets/cookie.ico`) e deixa o comando `cookie` disponível em
qualquer pasta do `cmd`:
- Instala só pro seu usuário (`%LOCALAPPDATA%\CookieScript`), sem pedir admin/UAC.
- Depois de instalado, dar duplo-clique ou digitar `arquivo.cookiescript` no `cmd` já
  executa o código (chama `cookie.bat run arquivo.cookiescript` por baixo). O ícone de
  cookie mordido aparece em qualquer arquivo com essa extensão no Explorer.
- Na tela final tem a opção de já rodar o `instalar.py` (Node.js/g++/gcc/Go/rustc/libs
  Python), a mesma coisa do instalador multiplataforma acima.
- Tem desinstalador (Painel de Controle -> Programas, ou `desinstalar.exe` dentro da
  pasta instalada), que desfaz a associação de arquivo e tira do PATH.

Pra gerar o `.exe` você mesmo (precisa do [NSIS](https://nsis.sourceforge.io/) instalado,
`makensis` no PATH): de dentro da pasta do projeto, rode `makensis instalador_windows.nsi`
- o `CookieScriptSetup.exe` sai um nível acima.

**Importante, honestidade:** eu compilei este instalador e conferi, byte a byte, que os
arquivos embutidos nele (incluindo `cookie.py`, `cookie_hybrid.py` e o `.ico`) batem
exatamente com os originais - isso eu testei de verdade. O que eu **não** tenho como testar
aqui (este ambiente só tem Linux): rodar o `.exe` de fato num Windows e confirmar que o
ícone aparece no Explorer, que o `cookie` funciona no `cmd` depois, e que o desinstalador
limpa tudo direito. Se alguma dessas partes não se comportar como descrito aí, me fala o
que apareceu na tela que eu ajusto o script.

## Instalação
Um instalador só, que resolve tudo de uma vez (libs Python + Node.js + g++/gcc + Go + rustc,
o que o modo híbrido usa) e no final mostra o `cookie doctor` com o resultado:
- Windows: dê dois cliques em `instalar.bat` (usa `winget`, que já vem no Windows 10/11 atualizado)
- Linux/Mac: `chmod +x instalar.sh && ./instalar.sh` (usa apt/dnf/pacman no Linux, Homebrew no Mac;
  pede sua senha de `sudo` quando precisar instalar pacote do sistema)

Ele pula o que você já tiver instalado, então rodar de novo depois é seguro. Se faltar algo
que ele não conseguiu instalar sozinho (gerenciador de pacotes não reconhecido, sem
permissão, etc.), ele te fala exatamente o que instalar na mão.

Quer só as libs Python, sem mexer em Node/Go/Rust/g++? `python3 instalar.py --so-deps-python`

## Como rodar
```bash
python cookie_ide_app.py
```
Acesse http://localhost:8080

## IA local — Claude Code (recomendado)
Usa o **Claude Code CLI** já instalado/autenticado no seu computador, 100% local.
- Windows: `instalar_claude_code.bat`
- Linux/Mac: `chmod +x instalar_claude_code.sh && ./instalar_claude_code.sh`
- Manual: instale Node.js, depois `npm install -g @anthropic-ai/claude-code`, depois `claude` (login 1x).

O backend chama `claude --print --output-format json "..."` via subprocess, local na máquina.

## IA local — Ollama (sem login, offline)
- Windows: `instalar_ollama.bat`  |  Linux/Mac: `./instalar_ollama.sh`
- Depois: `ollama pull phi3` (4GB RAM), `llama3.2` (8GB) ou `llama3.1:8b` (16GB+)

## Estrutura
```
cookiescript/
├── cookie_ide_app.py      # servidor da IDE
├── cookiescript_vm.py     # máquina virtual / interpretador do CookieScript
├── cookiescript4-13.py    # módulos: banco de dados, math, time, string/json/
│                          # encoding, xml, logging, sistema(hardware), html, webservice
├── ai_client.py           # cliente multi-provedor (Groq/OmniRoute/Grok/etc.)
├── claude_code_ai.py      # integração com o Claude Code CLI local
├── cookie_ai.py           # fallback local/templates
├── memory_store.py        # memória local em SQLite (sem nuvem)
├── file_analyzer.py       # leitura de PDF/planilha/imagem anexados
├── index.html, cookie_ide.js/css   # IDE
└── *.cookiescript         # exemplos
```

## Variáveis de ambiente
Copie `.env.example` para `.env`.

| Variável | Descrição | Padrão |
|---|---|---|
| `PORT` | Porta do servidor | `8080` |
| `CLAUDE_CODE_BIN` | Binário do Claude Code | `claude` |
| `CLAUDE_CODE_TIMEOUT` | Timeout por chamada (s) | `120` |
| `DISABLE_CLAUDE_CODE` | Desativa o Claude Code | `0` |
| `OLLAMA_URL` | URL do Ollama | `http://localhost:11434` |
| `OLLAMA_MODEL` | Modelo padrão do Ollama | `phi3` |
| `GROQ_API_KEY`, `GROK_API_KEY`, `OMNIROUTE_URL`/`OMNIROUTE_API_KEY` | APIs de IA opcionais (fallback) | — |
| `COOKIE_DATA_DIR` | Pasta da memória SQLite local | `data` |

Nunca cole uma chave de API direto no código-fonte — sempre pelo `.env` ou pela própria interface.

## O que foi tirado desta cópia
Esse projeto tinha peças de um produto de terceiros ("Jertruge": fila de espera
para site público, Firebase/Firestore, Google Drive, anúncios, deploy em
Render/Fly/Netlify) sem relação com a linguagem em si — removidas.

Também havia 4 funções que, juntas, formam a estrutura de um malware (captura de
senha do navegador, detecção de debugger/VM/sandbox para se esconder de análise,
processo oculto, persistência no registro do Windows). Foram removidas do
`cookiescript_vm.py`; nenhuma delas é necessária para ler arquivo, rede ou
hardware de verdade — isso já está nos módulos `filesystem`, `network` e `system`.

## Modo híbrido (front/back/nativo)
Além do `.cookiescript` interpretado de sempre (`cookie_ide_app.py` / `cookiescript_vm.py`),
dá pra escrever um arquivo com blocos que viram programas de verdade em outras linguagens,
traduzidos pela IA que já existe no projeto (`CookieAIGenerator`, DeepSeek local em `cookie_ai.py`):

```
app "Meu App"
porta 3000

nativo "soma" { imprima a soma de 1 a 100 }     // vira C++ (ou "usando asm" / "usando rust")
back "api"    { rota GET /api/soma ... }        // vira Python (ou "usando js" / "usando go")
front "tela"  { botão que chama /api/soma }     // vira React (ou "usando html")
```
Rodar: `python cookie_hybrid.py meuapp.cookiescript`. Abre sozinho em `http://localhost:3000`.

Linguagens hoje: `front` = React ou HTML · `back` = Python, JS/Node ou **Go** · `nativo` =
C++, Assembly ou **Rust**. Go precisa do `go` instalado (`go build`); Rust precisa do `rustc`.
`cookie doctor` avisa se algum deles falta.

**Primeiro bloco `back` em Go é lento, e isso é esperado:** com o cache do Go vazio (primeira
vez na máquina, ou depois de apagar `.cookie_hybrid/`), `go build` compila a biblioteca padrão
inteira (`net/http` e dependências) do zero - na prática, uns 15-20s. Da segunda vez em diante
(cache em `.cookie_hybrid/gocache/`) cai pra menos de 1s. Rust e C++/Assembly não têm essa
demora na primeira vez.

Também aceita blocos **sem IA** (código já pronto, roda como está): `python {}`, `js {}`,
`cpp {}`, `asm {}`, `html {}`, `react {}`, `go {}`, `rust {}`.

O DeepSeek local já vem ligado por padrão (torch/transformers já estão no `requirements.txt`,
o `instalar.py`/`instalar.bat`/`instalar.sh` já cuidam disso). Só desliga se você mesmo puser
`DISABLE_LOCAL_AI=1` no `.env` (por exemplo, pra rodar num servidor sem RAM pra IA local).
O modelo padrão já é `deepseek-coder-1.3b-instruct`. Para blocos mais complexos, dá pra trocar
no `.env` por um modelo maior:
```
DEEPSEEK_MODEL=deepseek-ai/deepseek-coder-6.7b-instruct
```

## Comando único: `cookie`
Um ponto de entrada só, do jeito que uma linguagem precisa ter:
```
cookie doctor                        # confere Python/Node/g++/gcc/go/rustc/IA local
cookie init ola.cookiescript          # cria exemplo clássico
cookie init app.cookiescript --hibrido  # cria exemplo com front/back/nativo
cookie run ola.cookiescript           # roda (detecta sozinho clássico ou híbrido)
cookie ide                            # abre a IDE web com chat, localhost:8080
```
`cookie run` olha o arquivo: se tem bloco `front`/`back`/`nativo` (ou `python{}`/`js{}`/`cpp{}`/
`asm{}`/`html{}`/`react{}`/`go{}`/`rust{}`), executa no modo híbrido (`cookie_hybrid.py`); senão, interpreta
linha a linha na `CookieScriptVM` de sempre. Windows: `cookie.bat run arquivo` (ou só `cookie run`
se adicionar a pasta ao PATH); Linux/Mac: `./cookie.sh run arquivo`.

## Testes automatizados
```
pip install -r requirements-dev.txt
python3 -m pytest tests/ -v
```
Cobre: a VM clássica (execução, erro com número de linha, trava de regressão pros módulos
removidos), o parser de blocos híbridos, compilação de verdade (g++/node/py_compile, pula
sozinho se faltar algum), e o roteamento de múltiplos backends.

A tradução por IA de verdade fica de fora por padrão (baixa modelo, demora). Pra confirmar
na sua máquina que o DeepSeek gera código que compila:
```
RUN_AI_TESTS=1 python3 -m pytest tests/test_ai_integration.py -v -s
```

## Sandbox dos binários nativos
Bloco `nativo` (C++/Assembly/Rust) roda com limite de CPU (`COOKIE_LIMITE_CPU`, padrão 30s) e de
processos filhos (`COOKIE_LIMITE_PROCESSOS`, padrão 32), via `resource.setrlimit` - só em
Linux/Mac (não existe equivalente simples no Windows). Backends (`back`, servidores que
rodam pra sempre) **não** entram nesse limite de CPU, só os nativos (que rodam uma vez e
terminam). Isso não é isolamento completo - não impede ler/escrever arquivo ou acessar rede;
pra isso precisaria rodar dentro de um container (Docker), o que não está feito ainda.

## Vários backends no mesmo app
Com 1 bloco `back`, o front chama `/api/...` normal. Com 2+, chame `/api/<nome_do_back>/...`
(o `<nome_do_back>` é o nome que você deu ao bloco). Se um back cair, as chamadas pra ele
devolvem 502 claro, em vez de ir parar sozinhas em outro backend.
