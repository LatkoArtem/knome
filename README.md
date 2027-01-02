<p>
<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/header.webp">
  <img src="assets/header-motion.webp" alt="Knome: a spiral galaxy drawn with the project's own code" width="100%">
</picture>
</p>

A personal assistant you write to like a friend: "spent 250 on groceries", "slept 7 hours, mood 8", "studied SQL for 40 min". It saves each line as a record, and the cards with your numbers change at once. It is for a person who wants to keep notes about money, health, learning and tasks on their own computer. The interface and the answers are in English and Ukrainian.

**[Open the live demo](https://latkoartem.github.io/knome/)**: press "Try the demo", then one of the examples under the field. The records in it are invented.

<img src="assets/screens/today.webp" alt="The main screen: the message spent 250 on groceries is saved, the money card is lit and shows 21,551 UAH with a mark plus 250. Next to it are sleep, mood, study, workouts and tasks, and a list of the latest records" width="100%">

It works without a language model: built-in rules read the messages and write the answers. If [Ollama](https://ollama.com) runs on the same computer, a local model writes the answers about learning, money, health and general questions. This mode is tested only against a stub so far.

> [!IMPORTANT]
> Knome is not a doctor and not a financial adviser. The tiredness score and the spending forecast are simple arithmetic on your own notes. Do not base decisions about health or money on them.

<img src="assets/divider.webp" alt="" width="100%">

## What you can do with it

- Save an expense, a night, a meal, a workout, a task or a learning session with one message, or fill in a form on its page. "Spent 250 on groceries, slept 7 hours, task: call the bank" makes three records.
- Correct a record: a tap on an expense, a night, a meal, a workout or a learning session opens its form. Every record can be deleted, and the deletion can be undone.
- See a day, a week or a month of money, sleep, mood, food, study, workouts and tasks on one chart, with sentences under it that are counted only from your records: "Most of it went on food: 2,141 UAH, 96%."
- Ask "How much did I spend?" and get the total of the month by category. Each currency has its own total.
- Set a monthly limit for a category and see how much of it is spent.
- See the next 30 days of spending. Monthly payments are found by their name and stand on their dates, the rest is the average of the same weekday. The page also shows how wrong the method was on your own past months.
- Review topics on the dates picked by SM-2, a spaced repetition algorithm.
- Get a reminder after three days without learning, after four low moods in a row, or on a day when spending is twice the usual.
- Download all your records as JSON, or delete the account with everything in it.

There are also pages for a journal, goals, contacts, career, subscriptions, net worth, home and trips. The interface follows the light or dark theme of the device.

<img src="assets/screens/money.webp" alt="The money page: 2,228 UAH in a week as a chart by day, three sentences about the week, spending by category and the limits of the month with the sum that is left in each" width="100%">

<img src="assets/screens/phone.webp" alt="Three phone screens: the start page with the demo button, the main screen after a saved expense, and the money page" width="100%">

## How it is built

```mermaid
flowchart LR
  A["Message<br/>React"]:::warm --> B["Access check<br/>FastAPI"]:::soft --> C["Agent<br/>LangGraph"]:::soft --> D["Record<br/>Kuzu"]:::soft --> E["Answer<br/>rules or Ollama"]:::cool
  E ~~~ F[" "]:::gap ~~~ G[" "]:::gap
  classDef warm fill:#0C0F18,stroke:#FF4A1C,color:#F4F6FF
  classDef soft fill:#0C0F18,stroke:#FFB35C,color:#F4F6FF
  classDef cool fill:#0C0F18,stroke:#2F6BFF,color:#F4F6FF
  classDef gap fill:none,stroke:none
```

| Part | Built with | Where |
|---|---|---|
| Interface | React, Vite, Tailwind CSS | `frontend/src` |
| Cards, charts and sentences | plain functions over the records, own SVG chart | `frontend/src/stats.js`, `frontend/src/components/Chart.jsx` |
| Server and live chat | FastAPI, WebSocket | `backend/main.py`, `backend/api` |
| Access check for every private route | one shared dependency; the chat socket checks its token itself | `backend/auth/deps.py`, `backend/api/chat.py` |
| Reading a message and writing the answer | LangGraph, keywords, regular expressions | `backend/agents` |
| Text from a model, optional | Ollama, `qwen2.5:7b` by default | `backend/llm` |
| Records | Kuzu, an embedded graph database | `backend/graph` |
| Accounts and sessions | SQLite, bcrypt, short access token and a refresh cookie | `backend/auth` |
| Tiredness score, forecast, categories | formulas and keywords, no trained models | `backend/ml` |
| Demo without a server | the same FastAPI app in Pyodide, Kuzu in WebAssembly | `frontend/src/browser` |

[docs/architecture.md](docs/architecture.md) follows one message from the browser to the database and explains the access rules and the formulas.

**The live demo** runs the whole server inside the browser tab, so nothing you write leaves it, and closing or reloading the tab deletes the records. Four things are different there: there is no language model, no scheduled reminders, no request limit and no search in Open Food Facts. `frontend/src/browser/bridge.py` lists every replaced part.

**On your computer** the records stay with you, with two exceptions. When you log a food that is not in the built-in table, its name goes to [Open Food Facts](https://world.openfoodfacts.org) to find the calories: at most three words, and nothing else from the message. If you connect Monobank, the server asks the bank for your statement.

## Run it

You need Python 3.12, and Node 22 or newer. Start the server:

```bash
git clone https://github.com/LatkoArtem/knome
cd knome
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
cd backend
pip install -r requirements.txt
uvicorn main:app --port 8000
```

Then the interface, in a second terminal, in the `knome` folder:

```bash
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173. "Try the demo" makes an account with four months of invented records and needs no password. You can also register, or continue without an account.

To get answers from a model, install Ollama and run `ollama pull qwen2.5:7b`. The line at the end of the conversation then names the model.

Nothing has to be configured on your own computer. On a public server set `ENV=production` and `JWT_SECRET`: without the secret the server does not start. `.env.example` explains these and the optional `KUZU_DB_PATH`, `AUTH_DB_PATH`, `OLLAMA_BASE_URL`, `LLM_MODEL` and `BACKEND_URL`.

## Tests

In the `backend` folder with the same virtual environment, then in `frontend`:

```bash
pip install -r requirements-dev.txt
python -m pytest
cd ../frontend
npm test
```

There are 525 backend tests and 28 frontend tests. One backend test takes the list of routes from the running app and calls every private one without a token and as another user. Another starts the server the way the live demo does. The rest cover sessions, the chat in both languages, the reading of messages, the forecast, the reminders and the formulas. The frontend tests check the numbers and sentences on the cards, the words after numbers, the texts of both languages and the session in the browser. The tests use a temporary database and do not go to the internet. GitHub Actions runs them and publishes the demo.

- Checked live: the demo and the local app, all pages, in Chrome on a desktop and a phone screen, in both languages. The answers came from the built-in rules.
- Checked on a local stub: answers from a model and the import from Monobank.
- Not checked: a real Ollama model, a real bank account, a public server.

The forecast is only a little better than a plain daily average: on invented records of 90 days and more it is wrong by 7.6%, the average by 8.3%. With 60 days or less there is no difference. `python -m ml.try_forecast` in the `backend` folder repeats this check.

## What it does not do yet

- The rules look at words, not at the meaning. A plan, a wish, a denial or a question, like "I want to buy a laptop for $1000", is not saved as an expense, but an unusual phrase can still be read wrong. The answer always shows what was saved.
- Goals, tasks, contacts, achievements and journal entries are found by keywords alone, so a question with such a word can be saved too: "What is my life goal?" becomes a goal.
- One message saves one expense. "spent 100 on coffee and 200 on a taxi" saves the coffee, and the answer says so. The chat knows "yesterday" and "the day before yesterday", but no other dates.
- A number without a currency is hryvnias, and "$30" is saved in dollars. There is no setting for another main currency. Money is never converted: the limits, the charts and the forecast count only the currency you use most.
- Calories are a rough estimate for cooked food: "2 eggs" are counted by the weight of one egg, and without grams or a number a portion is usually 200 g. A food that Knome does not know stays without calories and does not count.
- Tasks, goals, contacts and the other records of the inner pages can be deleted, but not corrected.
- One server process only: Kuzu lets a single process open the database. Kuzu itself is no longer developed, so its version is fixed in `requirements.txt`.
- The records and the Monobank token are stored without encryption.
- Reminders for a user who is offline wait in the memory of the server and disappear when it restarts.
- A guest cannot come back to the records after the session ends.

## License

[MIT](LICENSE). The font Inter comes from the package `@fontsource-variable/inter` under its own licence, [OFL](https://github.com/rsms/inter/blob/master/LICENSE.txt).
