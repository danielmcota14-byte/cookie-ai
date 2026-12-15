# Publicar a Cookie IA no Render

O projeto usa o Dockerfile da raiz. No Render, crie um **Web Service** conectado ao repositório e selecione **Docker** como ambiente. Não configure `apps/jertruge` nem um comando de inicialização manual: o Dockerfile já inicia `cookie_ia/cookie_ia.cookie`.

## Variáveis de ambiente

Configure no painel do Render pelo menos uma chave de provedor de IA:

- `GROQ_API_KEY` — recomendado para começar; ou
- `GROK_API_KEY`; ou
- `OMNIROUTE_API_KEY` e `OMNIROUTE_URL`.

O Render fornece `PORT` automaticamente. O servidor já escuta em `0.0.0.0` e usa essa porta. `DISABLE_LOCAL_AI=1` evita carregar modelo local pesado na hospedagem.

## Memória e arquivos gerados

Para persistir conversas e arquivos entre deploys, adicione um **Persistent Disk** no Render montado em `/app/cookie_ia/data`. Sem disco persistente, o armazenamento local pode ser perdido em reinicializações ou novos deploys.

## Navegação

A rota `/` apresenta a landing page e o botão **Começar a conversar** abre `/chat`, que serve a interface original. As rotas `/api/*` permanecem iguais.

## Arquivos principais

- `cookie_ia/cookie_ia.cookie`: backend e rotas da aplicação.
- `cookie_ia/landing.html`: nova página inicial pública (rota `/`).
- `cookie_ia/cookie_ia.html`: interface original do chat, agora publicada na rota `/chat`.
- `cookie_ia/cookie_ia_agente.py`, `cookie_ia_arquivos.py`, `cookie_ia_voz.py`, `cookie_ia_prompt.txt`: módulos de suporte enviados.
- `cookie.py`, `cookie_lang.py`, `ai_client.py`, `memory_store.py` e demais módulos na raiz: runtime e serviços necessários.

O `.env` original não foi incluído por conter segredos. Cadastre as chaves no painel do Render.
