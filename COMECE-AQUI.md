# Candidatura Automática: comece aqui

Um kit para **qualquer IA agêntica** (Claude Code, Codex, Gemini CLI, Cursor, GitHub Copilot, Windsurf...) procurar vagas e se candidatar por você, no seu computador,
com os seus dados e do seu jeito. Ele busca vagas direto nos sites das empresas, preenche os formulários no seu
Chrome, escreve as cartas e respostas com fatos reais seus, monta o seu currículo em português e inglês e anota cada
candidatura enviada.

Você continua no controle: logins, CAPTCHAs, testes, vídeos e qualquer mensagem em seu nome ficam com você.

---

## 1. O que ele faz

- **Encontra vagas** nos sites das empresas e em fontes públicas: Gupy, InHire, Pandapé/InfoJobs, empregos.com.br,
  Workday, Greenhouse, Lever, Ashby, SmartRecruiters, Himalayas e Jobicy (remotas). Filtra pela sua cidade, pelas
  suas áreas e pelo seu salário mínimo, e não repete vaga em que você já se candidatou.
- **Dá uma nota de 0 a 100** para cada vaga e explica em uma linha. Vagas fracas ficam de fora; as duvidosas vêm para
  você decidir.
- **Preenche e envia** os formulários no seu Chrome: dados pessoais, formação, idiomas, pretensão salarial (CLT ou PJ,
  sempre "negociável" quando é texto), perguntas de sim/não, upload do currículo certo para o idioma da vaga.
- **Escreve** o "Apresente-se", cartas e respostas abertas só com fatos que você deu, em português simples, sem
  frases prontas de IA e sem admitir lacunas.
- **Lê os códigos de confirmação** que chegam no seu Gmail (Gupy, InHire etc.) e confirma a candidatura.
- **Monta o seu currículo** em PT e EN a partir do seu CV atual e mostra para você aprovar.
- **Registra tudo** em `data/APPLICATIONS.md`: empresa, vaga, link, o que foi respondido e o que espera por você.

## 2. O que você precisa

| Item | Para quê |
|---|---|
| Windows 10 ou 11 | o kit roda no Windows |
| Google Chrome | onde as candidaturas são feitas, com os seus logins |
| Firefox | para o agente ler os códigos de confirmação no seu Gmail |
| Uma conta Gmail | onde chegam os e-mails das candidaturas |
| Uma IA agêntica | o agente que trabalha: qualquer IA que rode comandos no seu computador. Serve a assinatura que você já tem: Claude (Claude Code), ChatGPT (Codex), Google (Gemini CLI), GitHub Copilot, Cursor, Windsurf |
| Microsoft Word (opcional) | para gerar o PDF do currículo; sem ele, você salva o PDF à mão |

O Python e o resto o próprio instalador baixa.

## 3. Passo a passo

### Passo 1: instalar (uma vez, uns 15 minutos)

1. Copie a pasta `candidatura-automatica` para um lugar fixo, por exemplo `C:\candidatura-automatica`.
2. Abra o PowerShell dentro da pasta (no Explorer: clique na barra de endereço, digite `powershell` e Enter) e rode:
   ```
   powershell -ExecutionPolicy Bypass -File .\setup.ps1
   ```
   Ele instala o Python 3.12, o controle do Chrome e os pacotes, e roda os testes. Quando terminar, feche e abra o
   PowerShell de novo.
3. **Libere o Chrome para o agente:** abra `chrome://inspect/#remote-debugging` e marque a caixa. Na primeira
   conexão o Chrome pergunta "Permitir depuração remota?": clique em **Permitir**. Ele pergunta de novo sempre que o
   Chrome reinicia.
4. **Abra o Firefox do jeito certo:** feche o Firefox, rode `tools\start_firefox.ps1` e entre no Gmail que recebe os
   e-mails das vagas.

### Passo 2: personalizar (uma vez, uns 20 minutos)

É aqui que o kit vira seu. Nada é inventado: o agente usa só o que você escreve.

1. Abra `forms\Ficha_de_Candidatura.docx`, preencha e salve na mesma pasta. A ficha pergunta:
   - **Sobre você:** nome, contato, cidade e bairro, LinkedIn.
   - **O que você procura:** áreas, cargos, nível, setores, presencial/híbrido/remoto, cidades aceitas.
   - **Condições:** salário CLT e PJ, último salário, CNPJ/MEI, quando pode começar.
   - **Experiência:** idiomas, formação, ferramentas, suas 3 principais conquistas.
   - **Como contar sua história:** o que destacar e o que nunca mencionar.
   - **Como trabalhamos:** as autorizações (candidatar em seu nome, criar contas em sites de vagas, usar códigos do
     seu e-mail, mandar candidaturas por e-mail). O que você não marcar, ele não faz.
2. Coloque o seu currículo atual (PDF ou Word) na pasta `cv\`.
3. Abra a sua IA agêntica dentro da pasta do kit e diga:
   > Leia o SKILL.md e o AGENTS.md e siga prompts/01_ONBOARD.md.

   Ele lê a ficha e o CV, monta o seu perfil, ajusta a busca para a sua cidade e as suas áreas, e manda **uma
   única mensagem** com tudo o que faltou (data de nascimento, endereço completo, o que o último salário incluía...).
   Responda tudo de uma vez.
4. Diga:
   > Siga prompts/02_CV.md.

   Ele escreve o seu currículo em português e em inglês e mostra para você. Peça as mudanças que quiser.

### Passo 3: candidatar (sempre que quiser)

Diga:
> Leia AGENTS.md, docs/PLAYBOOK.md e docs/ATS_NOTES.md e siga prompts/03_APPLY.md. Meta: 15 candidaturas.

No fim ele entrega um resumo:
- **Enviadas:** empresa, vaga e link.
- **Esperando por você:** logins, CAPTCHAs, testes, vídeos, com os links.
- **Puladas:** com o motivo.
- **Perguntas novas:** todas numa mensagem só. Cada resposta sua fica guardada para as próximas vagas.

Duas sessões por dia bastam: vagas boas são poucas e fecham rápido.

## 4. A sua cidade

O kit vem configurado com o Rio de Janeiro como exemplo. No Passo 2 o agente troca pela cidade que você escreveu na
ficha: a lista de cidades aceitas, a busca da Gupy e do empregos.com.br e as empresas a acompanhar. Se você mudar de
ideia (outra cidade, só remoto), diga ao agente e ele ajusta `feeds/filters.json` e `feeds/companies.json`.

## 5. Privacidade e segurança

- **Os seus dados ficam guardados só no seu computador**, na pasta `config\`. Eles saem dali para os formulários das
  vagas e para a IA que você usa, que lê os dados para trabalhar, como em qualquer
  conversa com ele. O kit não manda nada para mais ninguém.
- **CPF nunca é salvo.** O agente pede só quando um formulário exige, e ele passa direto para o formulário.
- **Senhas** de sites de vagas ficam no Gerenciador de Credenciais do Windows, nunca em arquivo.
- **Nada de burlar proteção:** CAPTCHA, "não sou um robô", testes de personalidade e vídeos são sempre seus.
- **Nada é enviado sem conferência:** antes de clicar em Enviar, o agente lê o formulário inteiro de volta, e só
  conta como enviada a candidatura que o site confirmou.
- **Não compartilhe a pasta** depois de preenchida: ela tem os seus dados.

## 6. Cuidados com o LinkedIn

O LinkedIn bloqueia contas que fazem muitas buscas ou candidaturas automáticas. Por isso o kit **não** usa o seu
LinkedIn para buscar nem para o "Candidatura simplificada" em massa. Ele prefere os sites das empresas e as fontes
públicas. Se você vir uma vaga no LinkedIn, cole o link para o agente: ele lê poucas por dia.

## 7. Perguntas frequentes

**Funciona no Mac ou no Linux?** Não. O instalador e o controle dos navegadores são feitos para Windows.

**Preciso saber programar?** Não. Você preenche a ficha, roda um comando de instalação e conversa com o agente.

**Ele se candidata a qualquer coisa?** Não. Ele segue as suas áreas, cidades, salário mínimo e empresas excluídas, e
pula vagas com requisitos obrigatórios que você não tem (registro profissional, diploma específico, idioma).

**E se ele não souber responder uma pergunta do formulário?** Ele não chuta. A pergunta vem para você, e a resposta
fica guardada para as próximas vezes.

**Quantas candidaturas por dia?** Depende de quantas vagas boas existem para o seu perfil. Na prática, de 5 a 20 por
sessão.

**Quanto custa para rodar?** O kit não cobra nada por uso. Você usa a assinatura de IA que já tem (Claude, ChatGPT, Gemini, Copilot, Cursor...).

**Uma vaga pediu teste ou vídeo. E agora?** Ele prepara anotações para você e coloca o link na lista "esperando por
você". Fazer o teste é com você.

## 8. Onde fica cada coisa

| Pasta ou arquivo | O que tem |
|---|---|
| `forms\` | a ficha que você preenche |
| `cv\` | o seu currículo atual e os novos (PT e EN) em `cv\output\` |
| `config\` | o seu perfil, montado pelo agente (só no seu computador) |
| `data\APPLICATIONS.md` | o registro de todas as candidaturas |
| `drafts\` | as cartas e respostas escritas antes de colar |
| `feeds\` | a busca de vagas: fontes, filtros, empresas |
| `AGENTS.md`, `docs\`, `prompts\` | as instruções para o agente |
