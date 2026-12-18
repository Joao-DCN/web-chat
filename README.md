# Web Chat

Aplicação de chat em tempo real full-stack construída com **Django + Django Channels** no backend e **Vue 3 + Tailwind CSS v4** no frontend. O sistema conta com autenticação JWT, cadastro de usuários, suporte persistente a múltiplos temas (**Auto / Claro / Escuro**), contatos com apelidos personalizados e controle rígido de acesso a salas particulares e em grupo.

> **Status do projeto:** Em desenvolvimento ativo (MVP funcional e seguro).

## 🚀 Funcionalidades

* **Autenticação e Cadastro (JWT):**
  * Registro de novos usuários (`/api/auth/register/`).
  * Login e renovação automática de tokens via SimpleJWT (`/api/auth/token/` e `/api/auth/token/refresh/`).
  * Interceptor no frontend para renovação transparente do `access_token`.
* **Chat em Tempo Real (WebSockets):**
  * Comunicação instantânea por sala via Django Channels (`ws://localhost:8000/ws/chat/<room_id>/?token=<jwt>`).
* **Segurança e Privacidade de Salas:**
  * A listagem de salas (`/api/chat/rooms/`) exibe **apenas** as salas em que o usuário autenticado participa.
  * Bloqueio de entrada não autorizada (`403 Forbidden`) em salas particulares (`is_direct=True`).
  * Leitura de mensagens e marcação de leitura restritas exclusivamente aos participantes da sala.
* **Contatos e Mensagens Diretas (DMs):**
  * Gerenciamento de contatos com apelidos personalizados (`alias`).
  * Criação ou reaproveitamento automático de salas diretas entre dois usuários.
* **Temas Persistentes:**
  * Alternância entre modos **Auto** (segue o sistema), **Claro** e **Escuro**, persistida em `localStorage` (`theme_mode`).

## 🛠️ Tecnologias

### Backend
* Python / Django
* Django REST Framework (DRF)
* Django Channels (WebSockets)
* SimpleJWT (`djangorestframework-simplejwt`)
* Redis (Channel Layer / WebSockets em produção ou Docker)

### Frontend
* Vue 3 (`<script setup>`)
* Vue Router
* Axios
* Tailwind CSS v4
* Vite

## 📂 Estrutura de Pastas

```text
web-chat/
├── backend/
│   ├── config/          # Configurações principais do Django, ASGI e urls.py raiz
│   ├── chat/            # App de chat (models, serializers, views, urls, consumers)
│   ├── manage.py
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── router/      # Rotas do Vue Router e guards de autenticação
│   │   ├── services/    # Configuração do Axios (api.js) e helper de WebSocket
│   │   └── views/       # Telas (LoginView.vue, ChatView.vue, etc.)
│   └── package.json
├── docker-compose.yml   # (Opcional) Orquestração de serviços
└── README.md
```

## 🐳 Executando com Docker

Caso utilize `docker-compose.yml` no repositório, os serviços normalmente envolvem:
* **`backend`**: API Django + ASGI/Channels (`http://localhost:8000`).
* **`frontend`**: Servidor Vite / Vue 3 (`http://localhost:5173`).
* **`redis`**: Broker do Django Channels para comunicação em tempo real.
* **`db`** *(opcional)*: Banco de dados relacional (ex.: PostgreSQL), caso não use SQLite.

### Variáveis de ambiente comuns

Crie um arquivo `.env` (não versionado) com as variáveis correspondentes ao seu ambiente:

```env
# Backend (exemplo)
DEBUG=True
SECRET_KEY=sua-chave-secreta
REDIS_URL=redis://redis:6379/0

# Frontend
VITE_API_URL=http://localhost:8000/api
VITE_WS_URL=ws://localhost:8000/ws
```

### Comandos principais

```bash
# Construir e subir todos os serviços
docker compose up --build

# Rodar em segundo plano (detached)
docker compose up -d --build

# Executar migrações do Django dentro do container
docker compose exec backend python manage.py migrate

# Criar um superusuário (opcional)
docker compose exec backend python manage.py createsuperuser

# Ver logs em tempo real
docker compose logs -f

# Parar os containers
docker compose down
```

*(Ajuste o nome do serviço `backend` nos comandos acima caso esteja diferente no seu `docker-compose.yml`.)*

## ⚙️ Como rodar localmente (sem Docker)

### 1. Backend (Django)

```bash
cd backend

# Crie e ative o ambiente virtual
python -m venv .venv
source .venv/bin/activate  # No Windows: .venv\Scripts\activate

# Instale as dependências
pip install -r requirements.txt

# Execute as migrações
python manage.py migrate

# Inicie o servidor
python manage.py runserver
```

### 2. Frontend (Vue 3)

```bash
cd frontend

# Instale as dependências
npm install

# Configure as variáveis de ambiente (opcional)
# VITE_API_URL=http://localhost:8000/api
# VITE_WS_URL=ws://localhost:8000/ws

# Inicie o servidor de desenvolvimento
npm run dev
```

## 📁 Estrutura de Endpoints da API

Base URL padrão: `http://localhost:8000/api`

### Autenticação

| Método | Rota | Descrição | Permissão |
| :--- | :--- | :--- | :--- |
| `POST` | `/auth/register/` | Cria uma nova conta de usuário | Pública (`AllowAny`) |
| `POST` | `/auth/token/` | Realiza login e retorna `access` e `refresh` | Pública (`AllowAny`) |
| `POST` | `/auth/token/refresh/` | Renova o `access_token` | Pública (`AllowAny`) |

### Chat e Contatos (Requer `Authorization: Bearer <token>`)

| Método | Rota | Descrição |
| :--- | :--- | :--- |
| `GET` | `/chat/me/` | Retorna os dados do usuário autenticado |
| `GET` / `POST` | `/chat/contacts/` | Lista ou adiciona contatos |
| `PATCH` / `DELETE` | `/chat/contacts/<contact_id>/` | Atualiza apelido ou remove contato |
| `GET` / `POST` | `/chat/rooms/` | Lista apenas salas que o usuário participa ou cria nova sala |
| `POST` | `/chat/rooms/direct/` | Cria ou recupera uma sala particular (DM) com `user_id` |
| `POST` | `/chat/rooms/<room_id>/join/` | Entra em uma sala pública/em grupo (bloqueado para DMs de terceiros) |
| `POST` | `/chat/rooms/<room_id>/read/` | Marca a sala como lida para o usuário |
| `GET` | `/chat/rooms/<room_id>/messages/` | Lista o histórico de mensagens da sala |

## 🔐 Notas de Segurança

* Sempre utilize `VITE_API_URL` e `VITE_WS_URL` apontando para **HTTPS / WSS** em produção.
* Não versione arquivos `.env`, bancos de dados SQLite locais ou chaves secretas (`SECRET_KEY`).