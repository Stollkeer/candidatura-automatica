# Pare de preencher formulário de vaga: deixe a IA se candidatar por você 🤖📄

**Gupy, InHire, InfoJobs, empregos.com.br, Workday, Greenhouse, Lever e vagas remotas.**
Um kit para **qualquer IA agêntica** (Claude Code, Codex, Gemini CLI, Cursor, GitHub Copilot, Windsurf...) procurar vagas, preencher os formulários no seu Chrome, escrever as respostas
com fatos reais seus e anotar cada candidatura. Você só faz o que ninguém deveria fazer por você: logins, CAPTCHAs,
testes e vídeos.

👉 **Guia completo, passo a passo: [COMECE-AQUI.md](COMECE-AQUI.md)**

---

## O que ele faz

- 🔎 **Encontra vagas** direto nos sites das empresas e em fontes públicas, filtradas pela sua cidade, suas áreas e
  seu salário mínimo
- 🎯 **Dá nota de 0 a 100** para cada vaga e pula as que não fazem sentido para você
- ✍️ **Preenche e envia** os formulários: dados, formação, idiomas, pretensão CLT ou PJ, o currículo no idioma da vaga
- 💬 **Escreve** o "Apresente-se" e as respostas abertas só com fatos seus, sem cara de texto de IA
- 📧 **Lê os códigos de confirmação** no seu Gmail e confirma a candidatura
- 📄 **Monta o seu currículo** em português e inglês
- 📋 **Registra tudo**: o que foi enviado, o que foi pulado e por quê, e o que está esperando por você

## Funciona com a IA que você já assina

Qualquer IA agêntica que rode comandos no seu computador serve: **Claude Code** (assinatura Claude), **Codex**
(ChatGPT), **Gemini CLI** (Google), **GitHub Copilot** em modo agente, **Cursor**, **Windsurf** e outras. As instruções
estão em `AGENTS.md`, o padrão que essas ferramentas leem; `CLAUDE.md` e `GEMINI.md` apontam para ele.

## Personalizado para cada pessoa

Você preenche uma **Ficha de Candidatura** (Word, em `forms/`) e coloca o seu CV na pasta `cv/`. O agente monta o seu
perfil, ajusta a busca para a sua cidade e as suas áreas, e pergunta **uma única vez** o que faltou. Ele nunca inventa
nada: diploma, ferramenta, número ou salário só entram se vieram de você.

## Em 3 comandos

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1     # instala tudo (uns 15 minutos)
```
Depois, na sua IA agêntica, aberta dentro da pasta:
1. `Leia o SKILL.md e o AGENTS.md e siga prompts/01_ONBOARD.md` (personaliza)
2. `Siga prompts/02_CV.md` (currículo PT e EN)
3. `Siga prompts/03_APPLY.md. Meta: 15 candidaturas` (candidata)

## Precisa de

Windows 10 ou 11 · Google Chrome · Firefox · uma conta Gmail · qualquer assinatura de IA agêntica (Claude, ChatGPT, Gemini, Copilot, Cursor...) ·
Microsoft Word opcional.

## Seguro

- 🔒 CPF nunca é salvo em arquivo; senhas ficam no Gerenciador de Credenciais do Windows
- 🚫 Nunca resolve CAPTCHA, não faz testes nem grava vídeos por você
- ✅ Lê o formulário inteiro antes de enviar e só conta a candidatura que o site confirmou
- 🛡️ Não usa o seu LinkedIn para buscas em massa (contas são bloqueadas por isso)

Os seus dados ficam na pasta `config/` do seu computador, e o `.gitignore` deixa essa pasta, os rascunhos e os seus currículos fora do Git. Não publique a sua cópia depois de preenchida.

---

*English: an auto-apply kit for job seekers in Brazil, run by any agentic AI (Claude Code, Codex, Gemini CLI, Cursor, Copilot...) on Windows. Start with
[COMECE-AQUI.md](COMECE-AQUI.md) (Portuguese) or [SKILL.md](SKILL.md) (agent instructions, English).*

## Licença

Uso pessoal: use e adapte para a sua própria busca de emprego. Não é permitido redistribuir nem revender. Veja [LICENSE](LICENSE).
