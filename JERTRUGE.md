# Jertruge — projeto unificado

A página inicial e o chat estão no mesmo arquivo `apps/jertruge/jertruge.html`.
O backend, as rotas da API, a memória e a integração com os provedores ficam no
arquivo `apps/jertruge/jertruge.cookie` e nos módulos do CookieScript.

## Executar localmente

1. Instale Python 3.11 ou superior.
2. Instale as dependências de hospedagem:
   `pip install -r requirements-hosting.txt`
3. Copie `.env.example` para `.env` e preencha pelo menos uma chave de provedor
   compatível (OmniRoute ou Groq).
4. Execute:
   `python cookie.py run apps/jertruge/jertruge.cookie`
5. Abra `http://localhost:3000`.

## Render / hospedagem com Docker

O projeto inclui `Dockerfile`. Selecione Docker como ambiente de deploy.
Configure as variáveis de ambiente no painel da hospedagem; o servidor usa `PORT` e `COOKIE_HOST=0.0.0.0`. Não envie `.env`
para o Git. Defina `COOKIE_DATA_DIR` para um disco persistente se quiser
preservar memória e histórico entre reinicializações.

## Anúncios

O slot Adsterra é exibido abaixo de cada resposta da IA e também ao abrir
respostas antigas. O navegador precisa permitir o carregamento do domínio
`bauval.org`. A receita depende da aprovação e das regras da conta Adsterra.

## Arquivos que devem permanecer

`ai_client.py` é o cliente que conecta os provedores de IA; não o remova.
`apps/jertruge/jertruge.cookie` é o ponto de entrada do backend; também é
necessário. O HTML da página inicial e do chat foi unificado em `jertruge.html`.

O `.env` original não foi incluído no pacote para não expor chaves ou tokens.
