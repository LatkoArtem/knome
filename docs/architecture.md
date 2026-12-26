# Architecture

How Knome works inside, what to know before changing it, and what the first plan promised but the code does not have.

## From a message to a record

1. The browser opens `/ws/chat/{user_id}` and sends `{"auth": "<access token>"}` as the first message. A browser cannot add headers to a WebSocket, and a token in the address would end up in the server log. A wrong or expired token closes the socket with code 4401, and the client takes a new token and connects again.
2. The server answers `{"ready": true}` and accepts messages like `{"text": "..."}`.
3. A new user goes through the onboarding graph in `backend/agents/onboarding.py`: name, areas of interest, one question for each area.
4. Everyone else goes through `backend/agents/orchestrator.py`. An amount of money next to a word like "spent" goes straight to the finance agent. For any other message it counts keywords for each area, picks the area with the most hits and calls its agent. Without any hits a general agent answers. A message that starts with "задача:" or "add task" is always a task. A message longer than 4000 characters is refused.
5. The agent reads the numbers out of the text with regular expressions, saves the record and builds an answer from a template. If Ollama has the model, the model gets the facts and writes the text of the answer. The records never depend on the model, except the spending category when keywords do not decide it.
6. The answer goes back word by word as `{"token": "..."}` and ends with `{"done": true}`. Messages that Knome sends first look like `{"text": "...", "trigger_type": "..."}`.

## Data

| Store | What is inside | Where |
|---|---|---|
| Kuzu, an embedded graph database | the user and every record: a node linked to the user by an edge | `backend/graph/schema.py`, `backend/graph/queries.py` |
| SQLite | email, password hash, hashes of refresh tokens, bank token | `backend/auth/db.py` |
| Memory of the server | the queue of messages for absent users, unfinished onboarding | `backend/triggers/store.py`, `backend/api/chat.py` |
| Browser | the last 100 chat messages, name, email, language | `frontend/src/store/index.js` |

## Access

- `authorize` in `backend/auth/deps.py` is attached to every private router in `backend/main.py`. `{user_id}` in a path must be the caller. Any other `{..._id}` must be a record linked to the caller.
- `backend/tests/test_access.py` reads the list of routes from the running app and calls each one without a token and as another user. A new router without the check fails the test.
- The access token lives 15 minutes and stays in the memory of the page. The refresh token is an httpOnly cookie, lives 30 days and is replaced at every use. Only its hash is stored.
- If an old refresh token comes back more than 30 seconds after its use, somebody has copied it, and the whole session ends. The 30 seconds are for two tabs that refresh at the same moment.
- A guest gets the same tokens as a registered user, without an email and a password. When the session ends, nobody can open the guest's records again.

## Food and the network

`backend/agents/health.py` takes the words after "ate" up to the end of the phrase as the name of a food. `backend/integrations/food.py` looks it up in the built-in table. Only if the table has nothing, `_outgoing` cuts the name to the first food and three words, and that goes to Open Food Facts.

## Calculations

A check-in keeps only the values that the message names. The others are NULL and do not count in averages, in the burnout score, in the reminders or on the chart. The duration of a workout works the same way: without it the workout counts, its minutes do not.

`backend/agents/duration.py` reads every duration: "1.5 hours", "1 год 30 хв", "45 min". Only pages turn into minutes by a guess, and the answer says so.

None of these is a trained model.

| What | How | Where |
|---|---|---|
| Burnout score | points for low mood, short sleep, low energy and a drop in learning, thresholds chosen by hand | `backend/ml/burnout.py` |
| Spending forecast | average per day in each category, times 30 | `backend/ml/forecasting.py` |
| Spending category | stems of keywords at the start of a word, then the language model if it is there | `backend/ml/classifier.py` |
| Review dates | the SM-2 algorithm | `backend/ml/sm2.py` |
| Links between areas | rules, for example short sleep and little learning in the same week | `backend/graph/queries.py`, `backend/llm/insights.py` |

## Messages that Knome sends first

APScheduler in `backend/triggers/engine.py` runs three jobs in Kyiv time: a reminder to check in at 09:00, a weekly summary on Sunday at 10:00, and a scan every 15 minutes for four signs. The signs are three days without learning, four check-ins in a row with a low mood, spending at least twice the daily average of the last week, and a high burnout score. A user gets at most two such messages a day and never the same kind twice.

## Good to know

- `$desc` is a reserved word in Kuzu. Name the parameter differently, for example `$tx_desc`.
- Only one process can open a Kuzu database. Stop the server before you run `seed.py`, and do not start several workers.
- Dates are stored as local time with an offset, because "today" means the day of the user.
- `text-2xs` lives in `@layer utilities`, so `@apply` cannot use it inside `@layer components`.

## Planned and not built

The first plan was larger. These parts do not exist in the code:

- PostgreSQL and Neo4j instead of the embedded databases.
- Trained models: knowledge tracing, a neural spending forecast, a random forest for burnout, mood from text.
- Food recognition from a photo.
- Hiding names and amounts before a request to the model. The only supported model runs locally.
- Encryption of the databases.
- Reminders about birthdays, subscriptions and task deadlines.
