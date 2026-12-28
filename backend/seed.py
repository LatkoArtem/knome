"""Fill the database with one demo account and 30 days of invented data.

    python seed.py

Run it while the server is stopped: Kuzu lets one process open the database.
A second run replaces the account and prints a new password.
"""
import random
import secrets
from datetime import datetime, timedelta

from dotenv import load_dotenv

load_dotenv()

from auth.db import create_auth_user, delete_auth_user, get_auth_by_email
from auth.security import hash_password
from graph import queries as q
from graph.schema import get_connection, init_schema

EMAIL = "demo@example.com"
DAYS = 30

# (description, category, lowest and highest price, chance on a given day)
SPENDING = [
    ("Продукти", "їжа", 180, 720, 0.55),
    ("Кава", "їжа", 65, 110, 0.6),
    ("Обід у кафе", "їжа", 190, 340, 0.3),
    ("Таксі", "транспорт", 95, 260, 0.25),
    ("Метро", "транспорт", 16, 32, 0.5),
    ("Кіно", "розваги", 180, 320, 0.08),
    ("Аптека", "здоров'я", 120, 450, 0.08),
    ("Книга", "навчання", 250, 480, 0.06),
]
TOPICS = ["SQL", "Python", "React", "англійська"]


def _at(days_ago: int, hour: int) -> str:
    moment = datetime.now().astimezone().replace(hour=hour, minute=0, second=0, microsecond=0)
    return (moment - timedelta(days=days_ago)).isoformat()


def _fill(uid: str) -> None:
    rnd = random.Random(7)  # the same numbers on every run
    for day in reversed(range(DAYS)):
        tired = 8 <= day <= 12  # a hard week, so that the charts show a trend
        sleep = round(rnd.uniform(5, 6.2) if tired else rnd.uniform(6.6, 8.2), 1)
        q.add_checkin(uid, sleep, rnd.randint(4, 5) if tired else rnd.randint(6, 9), rnd.randint(4, 8), date=_at(day, 8))
        for name, category, low, high, chance in SPENDING:
            if rnd.random() < chance:
                q.add_transaction(uid, rnd.randint(low, high), "UAH", category, name, date=_at(day, rnd.randint(9, 21)))
        if rnd.random() < (0.3 if tired else 0.7):
            q.add_learning_session(uid, rnd.choice([25, 30, 45, 60, 90]), rnd.choice(TOPICS), date=_at(day, 19))
        if day % 3 == 1:
            session = q.add_workout_session(uid, duration=rnd.choice([45, 60, 75]), rating=rnd.randint(3, 5), date=_at(day, 18))
            q.add_exercise_log(session, "Присідання", 4, "8", "60")
            q.add_exercise_log(session, "Жим лежачи", 4, "8", "45")
    q.add_transaction(uid, 2900, "UAH", "комунальні", "Комунальні послуги", date=_at(DAYS - 1, 12))

    for topic in TOPICS:
        q.upsert_topic_review(uid, topic, quality=4)
    get_connection().execute(
        "MATCH (:User {id: $uid})-[:HAS_REVIEW]->(r:TopicReview {topic_name: 'SQL'}) "
        "SET r.last_review_date = $last, r.next_review_date = $next",
        {"uid": uid, "last": q.days_ago(3), "next": q.days_ago(2)},
    )
    q.add_goal(uid, "learning", "Пройти курс із SQL")
    q.add_goal(uid, "learning", "Читати технічні статті англійською")
    q.add_goal(uid, "finance", "Відкласти на відпустку")
    q.add_food_entry(uid, "вівсянка", 180, 6, 3.5, 30)
    q.add_food_entry(uid, "борщ", 150, 6, 6, 18)
    for category, limit in (("їжа", 14000), ("транспорт", 2500), ("розваги", 800)):
        q.set_budget(uid, category, limit)

    q.create_workout_program(uid, "Сила, 3 дні", "сила", 3, "тренажерний зал", "середній", 60)
    q.add_task(uid, "Підготувати презентацію", priority=5, due_date=q.days_ago(-2), project="Робота")
    q.add_task(uid, "Записатися до стоматолога", priority=3)
    q.add_project(uid, "Робота", "Квартальний звіт", q.days_ago(-20))
    q.add_journal_entry(uid, "Спокійний день, встигла все заплановане.", mood=8, energy=7)
    q.add_gratitude_entry(uid, "Прогулянка в парку", "Розмова з подругою", "Добра кава")
    q.add_contact(uid, "Марія", "friend", birthday=f"1996-{q.days_ago(-9)[5:]}", notes="Любить настільні ігри")
    q.add_contact(uid, "Андрій", "colleague")
    q.add_career_skill(uid, "SQL", 6, "technical")
    q.add_career_skill(uid, "Презентації", 7, "soft")
    q.add_achievement(uid, "Автоматизувала звіт", "Звіт збирається за хвилину")
    q.add_job_application(uid, "Приклад Софт", "Аналітик даних")
    q.add_subscription(uid, "Музика", 149, next_billing=q.days_ago(-6))
    q.add_subscription(uid, "Хмарне сховище", 99, category="cloud", next_billing=q.days_ago(-14))
    q.add_life_goal(uid, "Пробігти півмарафон", category="health", target_date=q.days_ago(-200))
    q.add_bucket_item(uid, "Побачити фіорди Норвегії")
    q.add_asset(uid, "Заощадження", "cash", 84000)
    q.add_debt(uid, "Розстрочка за ноутбук", "installment", 18000, due_date=q.days_ago(-90))
    q.add_home_task(uid, "Полити квіти", "cleaning", "weekly")
    q.add_shopping_item(uid, "Молоко", "dairy")
    q.add_shopping_item(uid, "Хліб", "bakery")
    q.add_trip(uid, "Львів", q.days_ago(-27), q.days_ago(-30), 12000)


def main() -> None:
    try:
        init_schema()
    except RuntimeError as error:
        raise SystemExit(f"Cannot open the database. Stop the server and run this again.\n{error}")

    if old := get_auth_by_email(EMAIL):
        q.delete_user(old["user_id"])
        delete_auth_user(old["user_id"])
    uid = q.create_user("Олена")
    _fill(uid)
    password = secrets.token_urlsafe(9)
    create_auth_user(uid, EMAIL, hash_password(password), _at(0, 0))
    print(f"Email: {EMAIL}\nPassword: {password}")


if __name__ == "__main__":
    main()
