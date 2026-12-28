from __future__ import annotations
import re
import uuid
from datetime import date
from agents.facts import DAY_WORDS, told
from graph import queries as q
from llm.client import llm_respond
from llm.prompts import CAREER_SYSTEM

# Whole words, because "скільки" is not a "скіл". The name follows them: "нова навичка: Docker", "освоїв новий скіл Docker"
_SKILL = re.compile(
    r"\b(?:навичка|додати навичку|скіл|skills?|вміння|вивчив|освоїв)\b[\s:—–-]*"
    r"(?:(?:навичк[ау]|скіл|вміння|нов(?:а|е|у|ий))\b[\s:—–-]*)*(?P<name>.*)",
    re.I,
)
_ACHIEVEMENT_KW = {"досягнення", "achievement", "виконав", "зробив", "реалізував", "запустив", "закінчив"}
_JOB_KW         = {"вакансі", "вакансію", "заявку", "подав заявку", "job application", "applied for"}
# What the person did: "не подав заявку" and "хочу подати заявку" are not an application
_APPLIED = re.compile(r"\b(?:(?:пода|надісла|відправи)(?:в|ла)\s+(?:\w+\s+)?(?:заявку|резюме)|applied for)\b|^\s*job application\b", re.I)
_DID = re.compile(r"\b(?:вивчи|освої|викона|зроби|реалізува|запусти|закінчи)(?:в|ла)\b", re.I)
_LIST_KW        = {"мої навички", "my skills", "список навичок", "мої досягнення", "my achievements",
                   "мої заявки", "my applications", "список заявок"}


# Where the name of a company ends: "до Приклад Софт на посаду аналітика", "at Example Soft yesterday"
_NAME_END = (
    r"(?=\s*(?:[,;!?(\n]|\.(?!\w)|[—–-]\s|$)|\s+(?:"
    rf"(?:на|в|у|до|як|і|й|та|але|бо|and|but|зарплата|salary|зп)\b|{DAY_WORDS}))"
)


def _parse_job_application(text: str) -> tuple[str, str, str]:
    """Extract company, position, salary from job application message."""
    # Try to find company name (after "в компанії", "at", "до")
    company = ""
    for lead in (r"в компанії", r"\bat", r"\bдо(?:\s+компанії)?"):
        m = re.search(rf"{lead}\s+[«\"]?(\w.*?)[»\"]?{_NAME_END}", text, re.IGNORECASE)
        if m:
            company = m.group(1)
            break

    # Try to find position (after "на вакансію", "на посаду", "position")
    position = ""
    for pattern in [r"(?:на вакансію|на посаду|position[:\s]+)\s*([A-Za-zА-Яа-яІіЄєЇїҐґ\s]+?)(?:\s+(?:в|до)\b|[,.]|$)",
                    r"(?:заявку на|applied for)\s+([A-Za-z\s]+?)(?:\s+(?:at|в|до)\b|[,.]|$)"]:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            position = m.group(1).strip()
            break

    # Try salary
    salary = ""
    m = re.search(r"(?:зарплата|salary|зп)[:\s]*(\d[\d\s$€₴]*(?:usd|грн|uah|€|\$)?)", text, re.IGNORECASE)
    if m:
        salary = m.group(1).strip()

    return company or "Невідома компанія", position or "Невідома позиція", salary


async def process(message: str, user_id: str, context: dict) -> tuple[str, list]:
    low = message.lower()
    updates: list[dict] = []

    if any(k in low for k in _LIST_KW):
        if "заявк" in low or "application" in low:
            jobs = q.get_job_applications(user_id)
            if jobs:
                lines = [f"• {j['position']} @ {j['company']} [{j['status']}]" for j in jobs[:5]]
                return "Твої заявки на вакансії:\n" + "\n".join(lines), updates
            return "Заявок ще немає.", updates
        if "навич" in low or "skill" in low:
            skills = q.get_career_skills(user_id)
            if skills:
                top = sorted(skills, key=lambda s: s.get("level", 0), reverse=True)[:5]
                names = ", ".join(f"{s['name']} ({s['level']}/10)" for s in top)
                return f"Топ навичок: {names}.", updates
            return "Навичок ще немає — додай перші!", updates
        else:
            achievements = q.get_achievements(user_id)
            if achievements:
                recent = achievements[:3]
                names = "; ".join(a["title"] for a in recent)
                return f"Останні досягнення: {names}.", updates
            return "Досягнень ще немає — є час це виправити!", updates

    if _APPLIED.search(told(message, _APPLIED)):
        company, position, salary = _parse_job_application(message)
        jid = q.add_job_application(user_id, company, position, salary, message)
        updates.append({"type": "job_application_added", "id": jid})
        salary_str = f" (зарплата: {salary})" if salary else ""
        return f"Заявку на вакансію записано! 💪\n{position} @ {company}{salary_str}\nТримаємо кулаки!", updates

    fact = told(message, _DID)
    if skill := _SKILL.search(told(fact, _SKILL)):
        name = skill["name"].lstrip(" «\"").rstrip(" .,;!»\"")
        if not name:
            return "Яку саме навичку? Напиши: «навичка: Docker»", updates
        sid = q.add_career_skill(user_id, name, 5, "general")
        updates.append({"type": "career_skill_added", "name": name, "id": sid})
        return f"Навичку «{name}» додано на рівні 5/10!", updates

    if any(k in fact.lower() for k in _ACHIEVEMENT_KW):
        title = message[:80].strip()
        aid = q.add_achievement(user_id, title, "", "medium", "")
        updates.append({"type": "achievement_added", "id": aid})
        return "Досягнення зафіксовано — молодець!", updates

    # Job search / career change intent
    _JOB_CHANGE_KW = ["змінити роботу", "нова робота", "шукаю роботу", "знайти роботу",
                      "пошук роботи", "нова посада", "змінити місце"]
    if any(k in low for k in _JOB_CHANGE_KW) or any(k in low for k in _JOB_KW):
        skills = q.get_career_skills(user_id)
        jobs = q.get_job_applications(user_id)
        skill_note = ""
        if skills:
            top = sorted(skills, key=lambda s: s.get("level", 0), reverse=True)[:3]
            names = ", ".join(s["name"] for s in top)
            skill_note = f"\nТвої топ навички: {names} — виглядає сильно для резюме!"
        apps_note = f"\nЗаявок вже подано: {len(jobs)}" if jobs else ""
        fallback = (
            f"Хочеш змінити роботу — це важливий крок 💼\n"
            f"Ось план дій для кар'єрного переходу:{skill_note}{apps_note}\n"
            "1. Оновіть резюме з навичками\n"
            "2. Визначте вакансії-цілі\n"
            "3. Подайте 3-5 заявок на тиждень\n"
            "Напишіть «подав заявку до X» — я запишу до трекеру!"
        )
        ctx = f"Навичок: {len(skills)}, заявок: {len(jobs)}"
        prompt = f"Контекст: {ctx}\nПовідомлення: {message}"
        resp = await llm_respond(CAREER_SYSTEM, prompt)
        return (f"{fallback}\n\n{resp}" if resp else fallback), updates

    # General career context
    skills = q.get_career_skills(user_id)
    achievements = q.get_achievements(user_id)
    ctx = f"Навичок: {len(skills)}, досягнень: {len(achievements)}"
    prompt = f"Контекст: {ctx}\nПовідомлення: {message}"
    resp = await llm_respond(CAREER_SYSTEM, prompt) or "Кар'єрний ріст — це марафон, не спринт."
    return resp, updates
