# Architecture

How Knome works inside, what to know before changing it, and what the first plan promised but the code does not have.

## From a message to a record

1. The browser opens `/ws/chat/{user_id}` and sends `{"auth": "<access token>", "lang": "en"}` as the first message. A browser cannot add headers to a WebSocket, and a token in the address would end up in the server log. A wrong or expired token closes the socket with code 4401, and the client takes a new token and connects again.
2. The server answers `{"ready": true}` and accepts messages like `{"text": "...", "lang": "en"}`. The language of the interface decides the language of the answer.
3. A new user goes through the onboarding graph in `backend/agents/onboarding.py`: name, areas of interest, one question for each area.
4. Everyone else goes through `backend/agents/orchestrator.py`. An amount of money next to a word like "spent" goes straight to the finance agent, a finished task or workout to its own agent, and "buy milk" to the shopping list. For any other message it counts keywords for each area, picks the area with the most hits and calls its agent. Without any hits a general agent answers. A message that starts with "задача:" or "add task" is always a task. A message longer than 4000 characters is refused. A message about several things, like "spent 250 on groceries, slept 7 hours", is first cut by `split_events` into one part for each area. A task and a purchase for the shopping list are cut off before that, each with all its words up to the next record. Every part goes its own way, the answers are joined, and a part that nobody could save, like "called mom", is named in the answer and does not get into the name of the expense.
5. The agent leaves out the parts of the message that did not happen (see below), reads the numbers out of the rest with regular expressions, saves the record and builds an answer from a template. If Ollama has the model, the model gets the facts and adds its own text to the answers about learning, money, health and general questions. The answers that confirm a task, a workout, a purchase, gratitude or a contact are always the template. The records never depend on the model, except the category of an expense without a single known keyword.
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

## What counts as a record

`backend/agents/facts.py` splits a message into clauses and drops those where the word that makes a record ("bought", "slept", "studied", "worked out") is denied, planned, only imagined or asked about. "Didn't buy coffee for 60 UAH, bought tea for 40 UAH" saves the tea. The sum or the duration comes from the clause with that word, if it has one: "discount of 100 UAH, paid 400 UAH for shoes" is 400. If nothing is left, nothing is saved, and the answer says so. A message that no agent understands gets the same honest answer with examples. A list of exercises has no verb to check, so any word of a plan or a denial in the message stops it. The same file finds "yesterday" and "the day before yesterday". It is a list of words, not an understanding of the text, so a new way to say "no" needs a new word there and a phrase in `backend/tests/test_facts.py`.

A finished task closes only the task that the message names: the same words, or all the words of one name inside the other. If two tasks fit or none does, nothing is closed and the answer shows the list.

## Food and the network

`backend/agents/health.py` takes the words after "ate" up to the end of the phrase as the name of a food. `backend/integrations/food.py` looks it up in the built-in table by whole words in any case or number, so "steak" is not "tea". A dish of several foods is split at "with" or "and", and the result is the average of the parts it knows. "Tuna salad" is read as a salad with tuna. A number before the food counts the pieces, so "2 eggs" weigh twice as much as one. A price in the phrase, "pizza for 300", is not a part of the name, and the answer says that it was not saved as an expense. The values are for cooked food, because people weigh what is on the plate. A food without known calories is saved without them, and the page shows a dash. Only if the first food is not in the table, `_outgoing` cuts the name to the first food and three words, and that goes to Open Food Facts.

## Calculations

A check-in keeps only the values that the message names. The others are NULL and do not count in averages, in the tiredness score, in the reminders or on the chart. Its note is the rest of the message: everything except the parts that only repeat the saved values. A night has one length: if a day has several records of sleep, the last one counts everywhere, on the cards, on the chart, in the report and in the score. The mood of a day is the mean of its records. Calories are compared only for the days that are over. A journal entry from the chat has no mood and no energy at all. The duration of a workout works the same way: without it the workout counts, its minutes do not. Exercises sent on their own, like "bench 80kg 4x5", are added to the workout saved for that day. If there is none, they make a new one. `parse_exercise` in `backend/agents/workout.py` reads each of them, and also each line of the form on the workout page. A line without sets is saved as a name only.

`backend/agents/duration.py` reads every duration: "1.5 hours", "1 год 30 хв", "45 min". Only pages turn into minutes by a guess, and the answer says so.

Money in different currencies is never added up. A total names each currency on its own: "440 UAH + 35 USD". Categories, limits, the chart, the forecast and the spending reminder use only the currency with the most records.

None of these is a trained model.

| What | How | Where |
|---|---|---|
| Tiredness score | points for low mood, short sleep, low energy and a drop in learning, thresholds chosen by hand | `backend/ml/burnout.py` |
| Spending forecast | monthly payments on their dates plus the average of the same weekday over 12 weeks; the same method is tried on 30-day periods that are over | `backend/ml/forecasting.py` |
| Spending category | stems of keywords at the start of a word; the language model, if there is one, only when no keyword is found | `backend/ml/classifier.py` |
| Review dates | the SM-2 algorithm; all sessions on a topic in one day are one repetition | `backend/ml/sm2.py` |
| Links between areas | rules, for example a short night and less than an hour of learning in the same week | `backend/graph/queries.py`, `backend/llm/insights.py` |

## Messages that Knome sends first

APScheduler in `backend/triggers/engine.py` runs three jobs in Kyiv time: a reminder to check in at 09:00, a weekly summary on Sunday at 10:00, and a scan every 15 minutes for four signs. The signs are three days without learning, four check-ins in a row with a low mood, spending at least twice the daily average of the last week, and a high tiredness score. A user gets at most two such messages a day and never the same kind twice.

## Good to know

- Every change that a page sends, except the connection to Monobank, goes through `sendChange` in `frontend/src/api.js`. It returns `false` if the server refused the change or did not answer, and shows a message on the page. A sheet with a form closes only after `true`.
- `$desc` is a reserved word in Kuzu. Name the parameter differently, for example `$tx_desc`.
- Only one process can open a Kuzu database. Stop the server before you run `seed.py`, and do not start several workers.
- `backend/lang.py` keeps the language of a request in a context variable. Every text for the user is written as `say("українською", "in English")`.
- `GET /api/records/{user_id}` sends the records of the last 62 days. `frontend/src/stats.js` counts every card, chart and sentence from them, without React and without texts, and `stats.test.js` checks it. The interface asks for the records again after every answer and every saved change, and the main screen marks the cards whose number is different.
- `PATCH /api/record/{record_id}` corrects a record. `EDITABLE` in `backend/graph/queries.py` names the fields of each type, and `frontend/src/components/RecordForm.jsx` is the same form for a new record and a saved one.
- An open sheet has its own entry in the history of the browser, see `Sheet.jsx`. The button or the gesture "Back" closes the sheet, and the page stays.
- i18next gets the code `uk` and not the `ua` of the store, because the plural forms and the dates depend on it. A text with a number has the forms `_one`, `_few`, `_many` and `_other`, and `format.test.js` checks that none is missing.
- `DELETE /api/record/{record_id}` deletes a record of any type. The interface hides the row at once and sends the request seven seconds later, so "Undo" has nothing to restore. Closing the page sends what is still waiting.
- The colours of a topic are three variables in `frontend/src/index.css` under `[data-topic]`. The components take only the names `topic`, `mark`, `solid` and `soft`, and both themes and all topics follow.
- `npm run build -- --mode demo` builds the site for GitHub Pages. A new Python package in the server needs a line in `frontend/src/browser`, and `backend/tests/test_browser_demo.py` fails without it.
- Dates are stored as local time with an offset, because "today" means the day of the user.

## Planned and not built

The first plan was larger. These parts do not exist in the code:

- PostgreSQL and Neo4j instead of the embedded databases.
- Trained models: knowledge tracing, a neural spending forecast, a random forest for burnout, mood from text.
- Food recognition from a photo.
- Hiding names and amounts before a request to the model. The only supported model runs locally.
- Encryption of the databases.
- Reminders about birthdays, subscriptions and task deadlines.
