from __future__ import annotations
import re
import uuid
from datetime import date
from lang import say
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

    return say(company or "Невідома компанія", company or "Unknown company"), say(position or "Невідома позиція", position or "Unknown position"), salary


async def process(message: str, user_id: str, context: dict) -> tuple[str, list]:
    low = message.lower()
    updates: list[dict] = []

    if any(k in low for k in _LIST_KW):
        if "заявк" in low or "application" in low:
            jobs = q.get_job_applications(user_id)
            if jobs:
                lines = [f"• {j['position']} @ {j['company']} [{j['status']}]" for j in jobs[:5]]
                return say("Твої заявки на вакансії:\n", "Your job applications:\n") + "\n".join(lines), updates
            return say("Заявок ще немає.", "There are no applications yet."), updates
        if "навич" in low or "skill" in low:
            skills = q.get_career_skills(user_id)
            if skills:
                top = sorted(skills, key=lambda s: s.get("level", 0), reverse=True)[:5]
                names = ", ".join(f"{s['name']} ({s['level']}/10)" for s in top)
                return say(f"Топ навичок: {names}.", f"Your best skills: {names}."), updates
            return say("Навичок ще немає — додай перші!", "There are no skills yet. Write: «skill: Docker»"), updates
        else:
            achievements = q.get_achievements(user_id)
            if achievements:
                recent = achievements[:3]
                names = "; ".join(a["title"] for a in recent)
                return say(f"Останні досягнення: {names}.", f"Your latest achievements: {names}."), updates
            return say("Досягнень ще немає.", "There are no achievements yet."), updates

    if _APPLIED.search(told(message, _APPLIED)):
        company, position, salary = _parse_job_application(message)
        jid = q.add_job_application(user_id, company, position, salary, message)
        updates.append({"type": "job_application_added", "id": jid})
        salary_str = say(f" (зарплата: {salary})", f" (salary: {salary})") if salary else ""
        return say(
            f"Заявку на вакансію записано.\n{position} @ {company}{salary_str}",
            f"The job application is saved.\n{position} @ {company}{salary_str}",
        ), updates

    fact = told(message, _DID)
    if skill := _SKILL.search(told(fact, _SKILL)):
        name = skill["name"].lstrip(" «\"").rstrip(" .,;!»\"")
        if not name:
            return say("Яку саме навичку? Напиши: «навичка: Docker»", "Which skill? Write: «skill: Docker»"), updates
        sid = q.add_career_skill(user_id, name, 5, "general")
        updates.append({"type": "career_skill_added", "name": name, "id": sid})
        return say(f"Навичку «{name}» додано на рівні 5/10!", f"The skill «{name}» is added at level 5/10."), updates

    if any(k in fact.lower() for k in _ACHIEVEMENT_KW):
        title = message[:80].strip()
        aid = q.add_achievement(user_id, title, "", "medium", "")
        updates.append({"type": "achievement_added", "id": aid})
        return say("Досягнення зафіксовано.", "The achievement is saved."), updates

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
            skill_note = say(f"\nТвої топ навички: {names}.", f"\nYour best skills for a CV: {names}.")
        apps_note = say(f"\nЗаявок вже подано: {len(jobs)}", f"\nApplications sent so far: {len(jobs)}") if jobs else ""
        fallback = say(
            f"План, як змінити роботу:{skill_note}{apps_note}\n"
            "1. Онови резюме з навичками\n"
            "2. Вибери вакансії-цілі\n"
            "3. Надсилай 3-5 заявок на тиждень\n"
            "Напиши «подав заявку до X», і вона збережеться.",
            f"A plan for changing the job:{skill_note}{apps_note}\n"
            "1. Update the CV with your skills\n"
            "2. Pick the jobs you want\n"
            "3. Send 3 to 5 applications a week\n"
            "Write «applied for analyst at X», and it will be saved.",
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
    resp = await llm_respond(CAREER_SYSTEM, prompt) or say("Напиши «навичка: Docker» або «подав заявку до X»: це збережеться на сторінці «Кар'єра».", "Write «skill: Docker» or «applied for analyst at X», and it will be saved on the Career page.")
    return resp, updates
