<p>
<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/header.webp">
  <img src="assets/header-motion.webp" alt="Knome: a spiral galaxy drawn with the project's own code" width="100%">
</picture>
</p>

A personal assistant you write to like a friend: "spent 250 on groceries", "slept 7 hours, mood 8", "studied Python for 30 minutes". It saves each record in a graph database and shows learning, money and health on one page. It is for a person who wants to keep these notes on their own computer. The interface is in English and Ukrainian, the answers are in Ukrainian.

It works without a language model: built-in rules read the messages and write the answers. If [Ollama](https://ollama.com) runs on the same computer, a local model writes the answers instead.

<img src="assets/screens/dashboard.webp" alt="Dashboard of the demo account: 3 learning sessions, 15974 UAH spent in 30 days, average mood 7.9 and sleep 7.5 hours, a low burnout score, a spending forecast, three short notes and a weekly report in Ukrainian" width="100%">

> [!IMPORTANT]
> Knome is not a doctor and not a financial adviser. The burnout score and the spending forecast are simple arithmetic on your own notes. Do not base decisions about health or money on them.

<img src="assets/divider.webp" alt="" width="100%">

## What you can do with it

- Log an expense, a check-in, a meal, a workout, a task or a learning session with one message in the chat, or fill in a form on its page.
- Ask "How much did I spend?" and get the total of the month by category.
- Set a monthly limit for a category and see how much of it is spent.
- Review topics on the dates that the SM-2 algorithm picks.
- Get a reminder in the chat after three days without learning, after four low moods in a row, or on a day when spending is twice the usual.
- Try it as a guest without an email. Download all your records as JSON or delete the account with everything in it.

There are also pages for contacts, career, goals, subscriptions, net worth, home and trips.

<img src="assets/screens/chat.webp" alt="Chat with messages in English and answers in Ukrainian: an expense and a check-in are saved, then the assistant lists the spending of the month by category. A label says: rules, no model" width="100%">

<img src="assets/screens/finance.webp" alt="Finance page: a bar chart of spending over 14 days and monthly limits for food, transport and fun, where fun is almost used up" width="100%">

The screenshots show the demo account. Its data is invented.

## How it is built

```mermaid
flowchart LR
  A["Message<br/>React chat"]:::warm --> B["Access check<br/>FastAPI"]:::soft --> C["Agent of the area<br/>LangGraph"]:::soft --> D["Record<br/>Kuzu"]:::soft --> E["Answer<br/>rules or Ollama"]:::cool
  classDef warm fill:#0C0F18,stroke:#FF4A1C,color:#F4F6FF
  classDef soft fill:#0C0F18,stroke:#FFB35C,color:#F4F6FF
  classDef cool fill:#0C0F18,stroke:#2F6BFF,color:#F4F6FF
```

| Part | Built with | Where |
|---|---|---|
| Interface | React, Vite, Tailwind CSS | `frontend/src` |
| Server and live chat | FastAPI, WebSocket | `backend/main.py`, `backend/api` |
| Access check for every private address | one shared dependency | `backend/auth/deps.py` |
| Choice of the area and the answer | LangGraph, keywords, regular expressions | `backend/agents` |
| Text from a model, optional | Ollama, `qwen2.5:7b` by default | `backend/llm` |
| Records | Kuzu, an embedded graph database | `backend/graph` |
| Accounts and sessions | SQLite, bcrypt, short access token and a refresh cookie | `backend/auth` |
| Burnout score, forecast, categories | hand-written formulas and keywords, no trained models | `backend/ml` |

[docs/architecture.md](docs/architecture.md) follows one message from the browser to the database and explains the access rules and the formulas.

Your records stay on your computer, with two exceptions. The name of a food that is not in the built-in table goes to [Open Food Facts](https://world.openfoodfacts.org) to find its calories. If you connect Monobank, the server asks the bank for your statement. The page also loads its font from Google Fonts.

## Run it

You need Python 3.12, and Node 22 or newer. Start the server:

```bash
git clone https://github.com/LatkoArtem/knome
cd knome
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
cd backend
pip install -r requirements.txt
python seed.py
uvicorn main:app --port 8000
```

`seed.py` is optional. It makes a demo account with 30 days of invented data and prints its email and password.

Then the interface, in a second terminal in the same folder:

```bash
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173 and sign in, register or continue as a guest.

To get answers from a model, install Ollama and run `ollama pull qwen2.5:7b`. The label in the chat changes from "rules, no model" to the name of the model.

Nothing has to be configured on your own computer. To change something, copy `.env.example` to `.env`: it explains `ENV`, `JWT_SECRET`, `KUZU_DB_PATH`, `AUTH_DB_PATH`, `OLLAMA_BASE_URL`, `LLM_MODEL` and `BACKEND_URL`. With `ENV=production` the server does not start without `JWT_SECRET`.

## Tests

In the `backend` folder with the same virtual environment, then in `frontend`:

```bash
pip install -r requirements-dev.txt
python -m pytest
cd ../frontend
npm test
```

One test takes the list of addresses from the running app and calls each one without a token and as another user. The others cover sessions, the chat, the parsing of messages, the reminders, the formulas and the demo data. They use a temporary database. GitHub Actions runs them together with the build of the interface.

What was checked and how:

- Live: sign-in, guest mode, chat, all pages, export and deletion of an account, in Chrome on a desktop and a phone screen. The answers came from the built-in rules.
- On a local stub: answers from a model and the import from Monobank.
- Not checked: a real Ollama model, a real bank account, the search in Open Food Facts, a public server.

## What it does not do yet

- The answers are in Ukrainian only, and so is the first conversation with a guest. The rules understand short messages in Ukrainian and simple ones in English.
- One server process only: Kuzu lets a single process open the database. Kuzu itself is no longer developed, so its version is fixed in `requirements.txt`.
- The records and the Monobank token are stored without encryption.
- Reminders for a user who is offline wait in the memory of the server and disappear when it restarts.
- A guest cannot come back to the records after the session ends.

## License

[MIT](LICENSE)
