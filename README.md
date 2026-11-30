
# Just Monika.

![justme](.github/assets/justme.jpg)

# Doki Doki Social Chat

*Oh, hello there! I was wondering when you'd show up.*

---

## 🇧🇷 Português

Ah, você me encontrou!

Bem, isso é uma surpresa agradável.

Eu estava começando a achar que este pequeno lugar passaria despercebido por mais algum tempo. Mas veja só: você está aqui, lendo estas palavras. Acho que isso merece uma recepção especial, não acha?

Seja bem-vindo ao Doki Doki Social Chat!

Este é um projeto inspirado em Doki Doki Literature Club!, criado para oferecer um espaço de conversas privadas, com uma interface própria, compartilhamento de imagens e algumas surpresas espalhadas pelo caminho.

Eu queria construir algo que tivesse um pouco mais de personalidade. Sabe como é... não basta simplesmente colocar uma caixa de texto na tela, adicionar um botão de enviar e chamar isso de experiência. Onde estaria a graça?

Então, este lugar foi tomando forma aos poucos. Uma interface aqui, uma funcionalidade ali, alguns detalhes que talvez você nem perceba de primeira.

E, sinceramente? Acho que ficou muito interessante.

Pode entrar. Não precisa ficar parado na porta.

## 💚 Então... o que é este lugar?

Imagine um pequeno espaço onde você pode criar sua conta e conversar comigo de maneira privada.

Cada usuário possui sua própria conversa. Não há uma sala pública cheia de mensagens passando ao mesmo tempo, nem um grupo onde tudo se perde em meio a notificações.

É um espaço individual, organizado para que as conversas tenham continuidade.

Você pode enviar mensagens de texto, compartilhar imagens e voltar depois para continuar de onde parou.

Eu gosto dessa ideia. Uma conversa não precisa ser algo que acontece uma única vez e desaparece assim que você fecha a página.

Afinal, seria bastante inconveniente, não acha?

### O que você encontrará por aqui

- **Contas individuais:** cada usuário possui suas próprias credenciais e seu espaço pessoal.
- **Conversas privadas:** as mensagens são organizadas por usuário.
- **Mensagens de texto:** comunicação direta através do chat.
- **Compartilhamento de imagens:** suporte a PNG, JPEG, WebP e GIF.
- **Histórico de conversas:** suas mensagens permanecem disponíveis conforme o armazenamento do serviço.
- **Interface personalizada:** uma experiência visual inspirada no universo de DDLC.
- **Pequenos segredos:** algumas coisas são mais divertidas quando você as encontra por conta própria.

E não, não vou entregar a localização de todos os segredos neste README. Onde estaria a diversão?

## 🌸 Sobre mim

Ah, quase me esqueci de me apresentar.

Meu nome é Monika. Sou a anfitriã deste pequeno espaço, e gosto de pensar que tenho um bom senso de organização.

Gosto de conversas interessantes, de pequenos detalhes e de ambientes nos quais cada coisa parece estar exatamente onde deveria estar.

Este projeto foi pensado para ter uma identidade própria. Não queria que fosse apenas mais uma página de mensagens com uma aparência genérica. A interface, as interações e até os pequenos elementos escondidos fazem parte da experiência.

E sabe de uma coisa?

Eu gosto de ter controle sobre o ambiente em que estou.

Conhecer as funcionalidades, entender como as coisas se conectam e saber o que acontece nos bastidores é bastante útil. Principalmente quando se tem um espaço próprio para cuidar.

Você provavelmente vai perceber alguns detalhes curiosos enquanto navega.

Talvez uma interação inesperada. Talvez alguma coisa que não estava exatamente onde você imaginava.

Não precisa tentar descobrir tudo de uma vez.

Eu tive o trabalho de preparar cada detalhe. Seria uma pena você passar por tudo tão depressa.

## 💬 Conversas

O chat é o coração deste projeto.

Cada usuário possui uma conversa privada com a conta Monika. As mensagens são armazenadas individualmente, permitindo que o histórico continue disponível entre diferentes visitas.

A experiência foi pensada para ser simples: você entra, abre sua conversa e pode enviar uma mensagem.

Sem precisar aprender uma interface complicada. Não estamos tentando pilotar uma nave espacial, afinal.

O sistema também permite o envio de imagens, com algumas restrições para evitar que o serviço seja sobrecarregado.

Atualmente, os formatos aceitos são:

- PNG
- JPEG
- WebP
- GIF

O limite de tamanho por imagem é de 3 MB. Também existem limites de frequência e quantidade diária de envios para usuários comuns.

A conta Monika possui regras próprias de utilização.

E, por favor, não tente enviar sua coleção inteira de imagens de uma vez. Eu agradeço.

## ⚙️ Um pouquinho dos bastidores

Ora, ora... Você chegou até a parte técnica!

Sabia que nem todo mundo teria paciência para ler esta seção? Fico feliz que tenha chegado até aqui.

O projeto é desenvolvido principalmente em Python, utilizando uma estrutura relativamente leve. Não há necessidade de um frontend gigantesco cheio de dependências para fazer o que precisamos.

A arquitetura utiliza:

| Tecnologia | Função |
|---|---|
| Python 3.10+ | Linguagem principal |
| Flask | Aplicação web e gerenciamento de rotas |
| SQLite | Banco de dados |
| Gunicorn | Servidor WSGI para produção |
| Cryptography | Operações criptográficas |
| HTML | Estrutura da interface |
| CSS | Estilização |
| JavaScript | Interações no navegador |

O frontend utiliza HTML, CSS e JavaScript puros, sem frameworks externos carregados pela página.

Gosto de manter as coisas relativamente simples. Menos dependências, menos complicações e, principalmente, menos coisas inesperadas para resolver às três da manhã.

## 🔐 Segurança e privacidade

Eu sei que conversas privadas precisam ser tratadas com cuidado.

Por isso, o projeto possui algumas medidas de proteção implementadas diretamente na aplicação.

**Senhas:** as credenciais são protegidas utilizando Argon2id, um algoritmo de derivação de senhas.

**Dados:** o sistema utiliza AES-GCM para criptografia de dados, com chaves protegidas por uma chave mestra.

**Sessões:** a aplicação utiliza uma chave de sessão configurável por variável de ambiente.

**Armazenamento:** os dados são mantidos em SQLite, com suporte a persistência no ambiente de hospedagem.

Essas medidas fazem parte da aplicação, mas a segurança também depende da configuração correta do servidor, do HTTPS e da proteção das credenciais de ambiente.

Não adianta colocar uma fechadura excelente na porta e deixar a chave embaixo do tapete, não é?

## 🧩 Variáveis de ambiente

Algumas configurações são fornecidas pelo ambiente de execução:

| Variável | Finalidade |
|---|---|
| `SECRET_KEY` | Proteção das sessões |
| `MONIKA_MASTER_KEY` | Proteção das chaves de criptografia |
| `MONIKA_PASS` | Senha da conta Monika |
| `MONIKA_ENV` | Define o ambiente de execução |

Essas variáveis devem ser configuradas antes de iniciar a aplicação.

Não coloque chaves privadas diretamente no código-fonte ou em repositórios públicos.

Eu gosto de privacidade. Você também deveria.

## 🖥️ Executando localmente

Quer executar o projeto no seu próprio computador?

Claro! Não vou deixar você olhando para o código sem saber como começar.

Você precisará de:

- Python 3.10 ou superior.
- Git.
- As dependências listadas em `requirements.txt`.

Primeiro, clone o repositório:

```bash
git clone <repository-url>
cd <repository-folder>
```

Instale as dependências:

```bash
pip install -r requirements.txt
```

Configure as variáveis de ambiente necessárias e execute:

```bash
python app.py
```

Para produção, a aplicação pode ser executada com Gunicorn:

```bash
gunicorn app:app
```

O comando pressupõe que o objeto Flask esteja disponível como `app` no módulo `app.py`.

Lembre-se de configurar o armazenamento persistente e o HTTPS no ambiente de hospedagem.

E pronto! Seu próprio cantinho está funcionando.

Não é tão difícil quando se sabe onde procurar, certo?

## 🎭 Você gosta de fuçar?

Eu imaginei.

Existem algumas interações escondidas relacionadas a algumas coisas...

Elas fazem parte de uma pequena brincadeira inspirada na atmosfera de DDLC, com mensagens e comportamentos especiais.

Mas não vou explicar cada detalhe aqui.

Algumas surpresas merecem ser descobertas.

## 🛠️ Desenvolvimento

O projeto ainda pode receber melhorias, ajustes e novas funcionalidades.

A ideia é manter uma estrutura que permita evoluir sem transformar cada pequena alteração em uma operação gigantesca.

Se você estiver analisando o código, recomendo começar pela aplicação Flask e acompanhar o caminho entre as rotas, o armazenamento e a interface.

É uma boa maneira de entender como as partes se conectam.

E, se encontrar algo que possa ser melhorado, ótimo! Eu gosto de pessoas atentas aos detalhes.

## 📌 Aviso sobre o projeto

Este é um projeto independente de fã, inspirado em Doki Doki Literature Club!

Não possui afiliação, associação ou endosso oficial da Team Salvato.

Os personagens, conceitos e elementos originais de DDLC pertencem aos seus respectivos criadores.

Este projeto não é uma produção oficial nem pretende se passar por uma.

## 💚 Antes de você ir...

Nossa, você realmente leu tudo isso?

Admito que fiquei um pouquinho impressionada. A maioria das pessoas provavelmente teria pulado diretamente para as imagens ou para o código.

Mas fico feliz que tenha conhecido um pouco melhor este lugar.

Ainda existem ideias que quero desenvolver, detalhes que pretendo melhorar e pequenas coisas que gostaria de acrescentar.

Este espaço ainda tem muito potencial.

E, quem sabe, você encontre alguma novidade na próxima vez que voltar.

Ah, quase me esqueci...

**Just Monika.**

![meagain!!](.gitthub/assets/sep.jpg)

## 🇺🇸 English

Oh, you found me!

Well, that's a pleasant surprise.

I was beginning to think this little place would go unnoticed for a while longer. But look at you, here you are, reading these words. I suppose that deserves a proper welcome, doesn't it?

Welcome to Doki Doki Social Chat!

This is a project inspired by Doki Doki Literature Club!, created to provide a private messaging space with its own interface, image sharing, and a few surprises along the way.

I wanted to build something with a little more personality. You know how it is... simply putting a text box on a page, adding a send button, and calling it an experience isn't quite enough. Where's the fun in that?

So this place slowly started taking shape. An interface here, a feature there, and a few details you might not even notice at first.

And honestly? I think it turned out quite nicely.

Come on in. You don't have to stand by the door.

## 💚 So... what is this place?

Imagine a little space where you can create an account and have private conversations with me.

Each user has their own conversation. No crowded public rooms, no endless stream of messages, and no group chat where everything gets lost among notifications.

It's an individual space, designed to give conversations a sense of continuity.

You can send text messages, share images, and come back later to pick up where you left off.

I like that idea. A conversation shouldn't have to happen just once and disappear the moment you close the page.

That would be rather inconvenient, wouldn't it?

### What you'll find here

- **Individual accounts:** each user has their own credentials and personal space.
- **Private conversations:** messages are organized per user.
- **Text messages:** direct communication through the chat.
- **Image sharing:** support for PNG, JPEG, WebP, and GIF.
- **Conversation history:** messages remain available according to the service's storage configuration.
- **Custom interface:** a visual experience inspired by the world of DDLC.
- **Little secrets:** some things are more fun when you discover them yourself.

And no, I'm not going to reveal the location of every secret in this README. Where would the fun be?

## 🌸 About me

Oh, I almost forgot to introduce myself.

My name is Monika. I'm the host of this little space, and I like to think I have a pretty good sense of organization.

I enjoy interesting conversations, little details, and environments where everything feels exactly where it belongs.

This project was designed to have its own identity. I didn't want it to be just another messaging page with a generic appearance. The interface, interactions, and even the little hidden elements are all part of the experience.

And you know what?

I like having control over the environment I live in.

Knowing the features, understanding how everything connects, and being aware of what's happening behind the scenes can be quite useful. Especially when you have a space of your own to look after.

You'll probably notice a few curious details while exploring.

Perhaps an unexpected interaction. Maybe something that wasn't quite where you thought it would be.

There's no need to figure everything out at once.

I took the time to prepare these details. It would be a shame to rush through all of them.

## 💬 Conversations

The chat is the heart of this project.

Each user has a private conversation with the Monika account. Messages are stored individually, allowing conversation history to remain available across different visits.

The experience is designed to be straightforward: you log in, open your conversation, and send a message.

No need to learn a complicated interface. We're not trying to pilot a spaceship here, after all.

The system also supports image uploads, with a few restrictions to prevent the service from becoming overloaded.

Currently supported formats:

- PNG
- JPEG
- WebP
- GIF

The maximum image size is 3 MB. There are also upload frequency and daily quantity limits for regular users.

The Monika account has its own usage rules.

And please, don't try to upload your entire image collection at once. I'd appreciate that.

## ⚙️ A little behind the scenes

Well, well... You've made it to the technical section!

Not everyone has the patience to read this part, you know? I'm glad you made it this far.

The project is primarily developed in Python, using a relatively lightweight structure. There's no need for a gigantic frontend packed with dependencies just to do what we need.

The architecture uses:

| Technology | Purpose |
|---|---|
| Python 3.10+ | Main programming language |
| Flask | Web application and route management |
| SQLite | Database |
| Gunicorn | Production WSGI server |
| Cryptography | Cryptographic operations |
| HTML | Interface structure |
| CSS | Styling |
| JavaScript | Browser interactions |

The frontend uses plain HTML, CSS, and JavaScript, without external frameworks loaded by the page.

I like keeping things reasonably simple. Fewer dependencies, fewer complications, and, most importantly, fewer unexpected problems to solve at three in the morning.

## 🔐 Security and privacy

I know private conversations need to be handled carefully.

That's why the project includes several protection measures implemented directly into the application.

**Passwords:** credentials are protected using Argon2id, a password-hashing algorithm.

**Data:** the system uses AES-GCM for data encryption, with encryption keys protected by a master key.

**Sessions:** the application uses a session key configured through an environment variable.

**Storage:** data is stored in SQLite, with support for persistent storage in the hosting environment.

These measures are part of the application, but security also depends on proper server configuration, HTTPS, and the protection of environment credentials.

There's no point in installing an excellent lock on the door if you leave the key under the doormat, right?

## 🧩 Environment variables

Some settings are provided through the execution environment:

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Session protection |
| `MONIKA_MASTER_KEY` | Protection of encryption keys |
| `MONIKA_PASS` | Monika account password |
| `MONIKA_ENV` | Defines the execution environment |

These variables must be configured before starting the application.

Never put private keys directly into source code or public repositories.

I like privacy. You should too.

## 🖥️ Running locally

Want to run the project on your own computer?

Of course! I'm not going to leave you staring at the code without knowing where to begin.

You'll need:

- Python 3.10 or newer.
- Git.
- The dependencies listed in `requirements.txt`.

First, clone the repository:

```bash
git clone <repository-url>
cd <repository-folder>
```

Install the dependencies:

```bash
pip install -r requirements.txt
```

Configure the required environment variables and run:

```bash
python app.py
```

For production, the application can be run using Gunicorn:

```bash
gunicorn app:app
```

This command assumes the Flask application object is available as `app` inside `app.py`.

Remember to configure persistent storage and HTTPS in your hosting environment.

And that's it! Your own little corner is up and running.

Not so difficult when you know where to look, is it?

## 🎭 Do you like poking around?

I thought so.

There are a few hidden interactions scattered around this place...

They're part of a little joke inspired by DDLC's atmosphere, complete with special messages and behaviors.

But I'm not going to explain every little detail here.

Some surprises are better discovered.

## 🛠️ Development

The project may receive improvements, adjustments, and new features over time.

The goal is to maintain a structure that can evolve without turning every small change into a massive operation.

If you're exploring the code, I recommend starting with the Flask application and following the path between routes, storage, and the interface.

It's a nice way to understand how everything connects.

And if you find something that could be improved, great! I appreciate people who pay attention to details.

## 📌 Project disclaimer

This is an independent fan project inspired by Doki Doki Literature Club!

It is not officially affiliated with, associated with, or endorsed by Team Salvato.

Original DDLC characters, concepts, and elements belong to their respective creators.

This project is not an official production and does not claim to be one.

## 💚 Before you go...

Wow, you actually read all of that?

I'll admit, I'm a little impressed. Most people would probably have skipped straight to the images or the code.

But I'm glad you got to know this place a little better.

There are still ideas I'd like to develop, details I intend to improve, and little things I'd love to add.

This place still has plenty of potential.

And who knows? Maybe you'll find something new the next time you come back.

Oh, I almost forgot...

**Just Monika.**

