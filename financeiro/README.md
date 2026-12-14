# Amora Financeiro

Aplicativo Streamlit para controle gerencial das finanças da Amora e da família, com separação entre receitas, despesas e transferências.

## O que esta primeira versão faz

- Registra receitas e despesas da **Amora** e da **Família**.
- Registra transferências entre as duas unidades sem contabilizá-las como receita ou despesa operacional.
- Identifica quando uma despesa da família foi paga por uma conta cujo titular é a Amora.
- Anexa comprovantes em PDF, JPG, PNG ou WEBP.
- Permite consultar, corrigir e excluir logicamente lançamentos.
- Mostra indicadores separados e gráficos por categoria.
- Exporta relatórios para Excel.

> Esta versão não faz OCR nem importa automaticamente mensagens do WhatsApp. Você registra os dados manualmente e anexa o comprovante original. A leitura automática pode ser adicionada em uma etapa posterior.

## Estrutura

- \`financeiro/app.py\`: aplicativo Streamlit.
- \`financeiro/schema.sql\`: estrutura do banco e bucket privado do Supabase.
- \`requirements.txt\`: dependências para o Streamlit Community Cloud.

## 1. Criar o banco gratuito no Supabase

1. Crie um projeto no Supabase.
2. Abra **SQL Editor**.
3. Cole e execute todo o conteúdo de \`financeiro/schema.sql\`.
4. Em **Project Settings → API**, copie:
   - Project URL
   - Secret API key (começa com `sb_secret_`). Se a tela mostrar apenas a chave antiga, use `service_role`.

A chave \`service_role\` dá acesso administrativo ao banco e ao armazenamento. Ela deve ficar somente nos Secrets do Streamlit. Nunca a publique no GitHub, em prints ou no código.

O bucket \`comprovantes\` é privado. O aplicativo acessa os arquivos pelo servidor e não cria links públicos.

## 2. Publicar no Streamlit Community Cloud

1. Entre no Streamlit Community Cloud.
2. Escolha **New app**.
3. Selecione o repositório \`caixaamora\` e a branch \`main\`.
4. Em **Main file path**, informe \`financeiro/app.py\`.
5. Antes de abrir o app, entre em **App settings → Secrets** e adicione:

\`\`\`toml
SUPABASE_URL = "https://SEU-PROJETO.supabase.co"
SUPABASE_SECRET_KEY = "SUA_CHAVE_SB_SECRET"
APP_PASSWORD = "CRIE_UMA_SENHA_FORTE"
SUPABASE_BUCKET = "comprovantes"
\`\`\`

6. Salve os Secrets e reinicie o aplicativo.

## 3. Uso

- Em **Nova movimentação**, selecione Receita, Despesa ou Transferência.
- Para receitas e despesas, informe se pertence à Amora ou à Família.
- Informe o titular da conta efetivamente utilizada. Exemplo: uma compra de supermercado pode ser uma despesa da Família paga pela conta da Amora.
- Para uma transferência entre unidades, registre a origem e o destino. Transferências não entram no resultado operacional.
- Anexe o comprovante quando houver.
- Use **Lançamentos** para consultar, corrigir ou excluir logicamente.
- Use **Relatórios / Excel** para exportar o período.

## Cuidados importantes

- O resultado da Amora é um indicador gerencial simplificado, não substitui a contabilidade nem apura lucro contábil ou tributável.
- Uma transferência não deve ser registrada novamente como receita ou despesa. Registre a movimentação real uma única vez.
- Para despesas da família pagas diretamente pela conta da Amora, classifique a unidade como **Família** e o titular da conta como **Amora**.
- O Streamlit Community Cloud não deve ser tratado como backup. Faça exportações periódicas e mantenha cópias seguras dos comprovantes e relatórios.
- O plano gratuito do Supabase tem limites e pode pausar projetos inativos. Consulte os limites vigentes antes de depender do sistema para o histórico definitivo.
- Não use dados bancários de acesso, senhas de banco ou informações completas de cartão nos campos de observação.

## Desenvolvimento local

Instale as dependências:

\`\`\`bash
pip install -r requirements.txt
\`\`\`

Crie \`.streamlit/secrets.toml\` com as mesmas quatro chaves indicadas na etapa de publicação e execute:

\`\`\`bash
streamlit run financeiro/app.py
\`\`\`
