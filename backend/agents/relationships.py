from __future__ import annotations
import re
import uuid
from datetime import date, timedelta
from lang import counted, say
from agents.facts import told
from graph import queries as q
from llm.client import llm_respond
from llm.prompts import RELATIONSHIPS_SYSTEM

_ADD_KW         = {"додати контакт", "новий контакт", "add contact", "познайомився", "познайомилась"}
_LIST_KW        = {"контакти", "contacts", "список людей", "мої контакти"}
_BIRTHDAY_KW    = {"день народження", "birthday", "іменини", "хто народжується"}
_INTERACTION_KW = [
    "розмовляв з", "розмовляла з", "зустрівся з", "зустрілася з",
    "зателефонував", "зателефонувала", "написав", "написала",
    "побачився з", "побачилася з", "спілкувався з", "спілкувалася з",
    "talked to", "met with", "called",
]
_MET = re.compile("|".join([*_INTERACTION_KW, "познайомився", "познайомилась"]), re.I)


def _nominative(name: str) -> str:
    """Best-effort Ukrainian genitive → nominative conversion for names."""
    # Female names: "Марини" → "Марина", "Тетяни" → "Тетяна"
    if len(name) > 4 and name.endswith("ини"):
        return name[:-3] + "ина"
    if len(name) > 4 and name.endswith("іни"):
        return name[:-3] + "іна"
    # Male names ending in genitive -а: "Максима" → "Максим", "Андрія" → "Андрій"
    if len(name) > 4 and name[-1] == "а":
        return name[:-1]
    if len(name) > 4 and name[-1] == "я":
        return name[:-1] + "й"
    return name


def _extract_birthday_person(text: str) -> str | None:
    """Extract person name from 'день народження X' or 'у X день народження'."""
    patterns = [
        r"день народження\s+(?:мого|моєї|нашого|нашої)?\s*(?:друга|подруги|брата|сестри|колеги)?\s*([А-ЯІЇЄa-яіїє][а-яіїє'A-Za-z]+)",
        r"(?:у|в)\s+([А-ЯІЇЄa-яіїє][а-яіїє']+)\s+(?:завтра|сьогодні|скоро)?\s*день народження",
        r"(?:у|в)\s+([А-ЯІЇЄa-яіїє][а-яіїє']+)\s+ДН\b",
        r"birthday\s+of\s+([A-Za-z]+)",
    ]
    for pattern in patterns:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            raw = m.group(1).strip()
            return _nominative(raw).title()
    return None


def _extract_interaction_person(text: str, contacts: list[dict]) -> str | None:
    patterns = [
        r"(?:розмовляв|розмовляла|зустрівся|зустрілася|спілкувався|спілкувалася|побачився|побачилася)\s+з\s+([А-ЯІЇЄa-яіїє][а-яіїє']+)",
        r"(?:зателефонував|зателефонувала|написав|написала)\s+([А-ЯІЇЄa-яіїє][а-яіїє']+)",
        r"(?:talked to|met with|called)\s+([A-Za-z]+(?:\s+[A-Za-z]+)?)",
    ]
    for pattern in patterns:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            raw = m.group(1).strip()
            return _nominative(raw).title()
    for c in contacts:
        if c["name"].lower() in text.lower():
            return c["name"]
    return None


def _upcoming_birthdays(contacts: list[dict], days: int = 14) -> list[dict]:
    today = date.today()
    result = []
    for c in contacts:
        bd = c.get("birthday", "")
        if not bd:
            continue
        try:
            parts = bd.split("-")
            bday = date(today.year, int(parts[1]), int(parts[2]))
            if bday < today:
                bday = date(today.year + 1, int(parts[1]), int(parts[2]))
            if 0 <= (bday - today).days <= days:
                result.append({**c, "days_until": (bday - today).days})
        except Exception:
            pass
    return sorted(result, key=lambda x: x["days_until"])


async def process(message: str, user_id: str, context: dict) -> tuple[str, list]:
    low = message.lower()
    updates: list[dict] = []
    contacts = q.get_contacts(user_id)

    if any(k in low for k in _BIRTHDAY_KW):
        # Check if user mentions a specific person's birthday
        person = _extract_birthday_person(message)
        if person:
            # Check if already in contacts
            existing = next((c for c in contacts if person.lower() in c["name"].lower()), None)
            if existing:
                bd_note = say(
                    f"День народження: {existing['birthday']}." if existing.get("birthday") else "Дати народження ще немає.",
                    f"Birthday: {existing['birthday']}." if existing.get("birthday") else "No birthday is saved yet.",
                )
                return say(f"Знаю {existing['name']}! {bd_note}", f"{existing['name']} is in your contacts. {bd_note}"), updates
            else:
                cid = q.add_contact(user_id, person, "friend")
                updates.append({"type": "contact_added", "name": person})
                return say(
                    f"Додав {person} до контактів. Нагадувань про дні народження поки немає.\n"
                    "Дату можна вказати, коли додаєш контакт на сторінці «Контакти»: там видно, скільки днів лишилося.",
                    f"{person} is added to the contacts. There are no birthday reminders yet.\n"
                    "You can give the date when you add a contact on the Contacts page: it shows how many days are left.",
                ), updates

        # Show upcoming birthdays
        upcoming = _upcoming_birthdays(contacts)
        if upcoming:
            names = say(", ".join(f"{c['name']} ({c['days_until']} дн.)" for c in upcoming), ", ".join(f"{c['name']} (in {counted(c['days_until'], 'day')})" for c in upcoming))
            return say(f"Найближчі дні народження: {names}.", f"The next birthdays: {names}."), updates
        return say(
            "Найближчих днів народження немає. Щоб додати людину, напиши: «новий контакт Марія». Дату можна вказати на сторінці «Контакти».",
            "No birthdays soon. To add a person, write: «add contact Maria». The date goes on the Contacts page.",
        ), updates

    fact = told(low, _MET)  # "не зателефонував" is not a call
    if any(k in fact for k in _INTERACTION_KW):
        person = _extract_interaction_person(message, contacts)
        if person:
            existing = next((c for c in contacts if person.lower() in c["name"].lower()), None)
            if existing:
                itype = "call" if any(k in low for k in ["зателефонував", "зателефонувала", "called"]) \
                    else "meeting" if any(k in low for k in ["зустрівся", "зустрілася", "met with"]) \
                    else "message" if any(k in low for k in ["написав", "написала"]) \
                    else "general"
                q.add_interaction(user_id, existing["id"], message, itype)
                updates.append({"type": "interaction_logged", "name": existing["name"], "itype": itype})
                return say(f"Записав взаємодію з {existing['name']}!", f"Saved that you were in touch with {existing['name']}."), updates
            return say(
                f"{person} ще немає в контактах. Спершу напиши: «новий контакт {person}».",
                f"{person} is not in the contacts. First write: «add contact {person}».",
            ), updates

    if any(k in low for k in _LIST_KW):
        if contacts:
            names = ", ".join(c["name"] for c in contacts[:10])
            return say(f"Твої контакти ({len(contacts)}): {names}.", f"Your contacts ({len(contacts)}): {names}."), updates
        return say("Контактів ще немає — додай першого!", "There are no contacts yet. Write: «add contact Maria»"), updates

    if any(k in fact for k in _ADD_KW):
        # Minimal add — name extracted from message after keyword
        name_part = message
        for kw in _ADD_KW:
            name_part = name_part.lower().replace(kw, "").strip()
        name = re.sub(r"^\W*(?:(?:з|із|зі)\s+)?", "", name_part).title() or say("Невідомий", "Unknown")
        contact_id = q.add_contact(user_id, name, "friend")
        updates.append({"type": "contact_added", "name": name})
        return say(f"Контакт {name} додано!", f"{name} is added to the contacts."), updates

    # General — show upcoming birthdays and count
    upcoming = _upcoming_birthdays(contacts, days=30)
    ctx = f"Контактів: {len(contacts)}"
    if upcoming:
        ctx += f"; найближче ДН: {upcoming[0]['name']} через {upcoming[0]['days_until']} дн."
    prompt = f"Контекст: {ctx}\nПовідомлення: {message}"
    resp = await llm_respond(RELATIONSHIPS_SYSTEM, prompt) or say("Напиши «новий контакт Марія» або «розмовляв з Марією»: це збережеться на сторінці «Контакти».", "Write «add contact Maria» or «talked to Maria», and it will be saved on the Contacts page.")
    return resp, updates
