"""Invented data for the demo: about four months of spending, 45 days of sleep, study and workouts.

    python seed.py            one account with an email and a password, in Ukrainian
    python seed.py en         the same in English

Run it while the server is stopped: Kuzu lets one process open the database. A second run replaces the account and
prints a new password. The button "Try the demo" on the sign-in page calls `create_demo_user` and needs no password.
"""
import random
import secrets
import sys
from datetime import datetime, timedelta

from dotenv import load_dotenv

load_dotenv()

from auth.db import create_auth_user, delete_auth_user, get_auth_by_email
from auth.security import hash_password
from graph import queries as q
from graph.schema import get_connection, init_schema
from lang import language, say, use_language

EMAIL = "demo@example.com"
SPENDING_DAYS = 125  # enough to try the forecast on the months that are over
DAYS = 45

# Ukrainian and English description, category, lowest and highest price, chance on a weekday and at the weekend
SPENDING = [
    ("Продукти", "Groceries", "їжа", 180, 620, 0.4, 0.8),
    ("Кава", "Coffee", "їжа", 65, 110, 0.6, 0.4),
    ("Обід у кафе", "Lunch at a cafe", "їжа", 190, 340, 0.3, 0.45),
    ("Таксі", "Taxi", "транспорт", 95, 260, 0.12, 0.35),
    ("Метро", "Metro", "транспорт", 16, 32, 0.75, 0.2),
    ("Кіно", "Cinema", "розваги", 180, 320, 0.02, 0.3),
    ("Аптека", "Pharmacy", "здоров'я", 120, 450, 0.05, 0.05),
    ("Книга", "Book", "навчання", 250, 480, 0.03, 0.08),
]
# Description, category, price, day of the month
MONTHLY = [("Оренда кімнати", "Room rent", "комунальні", 6500, 5), ("Спортзал", "Gym", "здоров'я", 700, 12)]


def _at(days_ago: int, hour: int) -> str:
    moment = datetime.now().astimezone().replace(hour=hour, minute=0, second=0, microsecond=0)
    return (moment - timedelta(days=days_ago)).isoformat()


def _fill(uid: str) -> None:
    rnd = random.Random(7)  # the same chances on every run
    topics = ["SQL", "Python", "React", say("англійська", "English")]
    for day in range(SPENDING_DAYS, 0, -1):
        moment = datetime.now() - timedelta(days=day)
        for uk, en, category, low, high, weekday, weekend in SPENDING:
            if rnd.random() < (weekend if moment.weekday() >= 5 else weekday):
                q.add_transaction(uid, rnd.randint(low, high), "UAH", category, say(uk, en), date=_at(day, rnd.randint(9, 21)))
        for uk, en, category, price, day_of_month in MONTHLY:
            if moment.day == day_of_month:
                q.add_transaction(uid, price, "UAH", category, say(uk, en), date=_at(day, 12))

    for day in range(DAYS, -1, -1):
        tired = 16 <= day <= 21  # a hard week, so that the charts show a trend
        sleep = 5.4 if day == 0 else round(rnd.uniform(5, 6.2) if tired else rnd.uniform(6.6, 8.2), 1)
        q.add_checkin(uid, sleep, rnd.randint(4, 5) if tired else rnd.randint(6, 9), rnd.randint(4, 8), date=_at(day, 7))
        if day and rnd.random() < (0.3 if tired else 0.7):
            q.add_learning_session(uid, rnd.choice([25, 30, 45, 60, 90]), rnd.choice(topics), date=_at(day, 19))
        if day % 3 == 1:
            session = q.add_workout_session(uid, duration=rnd.choice([45, 60, 75]), rating=rnd.randint(3, 5), date=_at(day, 18))
            q.add_exercise_log(session, say("Присідання", "Squat"), 4, "8", "60")
            q.add_exercise_log(session, say("Жим лежачи", "Bench press"), 4, "8", "45")

    for topic in topics:
        q.upsert_topic_review(uid, topic, quality=4)
    get_connection().execute(
        "MATCH (:User {id: $uid})-[:HAS_REVIEW]->(r:TopicReview {topic_name: 'SQL'}) "
        "SET r.last_review_date = $last, r.next_review_date = $next",
        {"uid": uid, "last": q.days_ago(3), "next": q.days_ago(2)},
    )
    q.add_goal(uid, "learning", say("Пройти курс із SQL", "Finish the SQL course"))
    q.add_goal(uid, "learning", say("Читати технічні статті англійською", "Read one technical article a week"))
    q.add_goal(uid, "finance", say("Відкласти на відпустку", "Save for a holiday"))
    q.add_food_entry(uid, say("вівсянка", "oatmeal"), 180, 6, 3.5, 30)
    q.add_food_entry(uid, say("борщ", "borscht"), 150, 6, 6, 18)
    for category, limit in (("їжа", 12000), ("транспорт", 2000), ("розваги", 1000)):
        q.set_budget(uid, category, limit)

    q.create_workout_program(uid, say("Сила, 3 дні", "Strength, 3 days"), "сила", 3, "тренажерний зал", "середній", 60)
    work = say("Робота", "Work")
    q.add_task(uid, say("Підготувати презентацію", "Prepare the slides"), priority=5, due_date=q.days_ago(-2), project=work)
    q.add_task(uid, say("Записатися до стоматолога", "Book a dentist"), priority=3)
    q.add_project(uid, work, say("Квартальний звіт", "Quarterly report"), q.days_ago(-20))
    q.add_journal_entry(uid, say("Спокійний день, усе заплановане зроблено.", "A calm day, everything planned is done."), mood=8, energy=7)
    q.add_gratitude_entry(
        uid, say("Прогулянка в парку", "A walk in the park"), say("Розмова з другом", "A talk with a friend"), say("Добра кава", "Good coffee")
    )
    q.add_contact(
        uid, say("Марія", "Maria"), "friend", birthday=f"1996-{q.days_ago(-9)[5:]}", notes=say("Любить настільні ігри", "Likes board games")
    )
    q.add_contact(uid, say("Андрій", "Andrii"), "colleague")
    q.add_career_skill(uid, "SQL", 6, "technical")
    q.add_career_skill(uid, say("Презентації", "Presentations"), 7, "soft")
    q.add_achievement(uid, say("Звіт збирається сам", "The report builds itself"), say("Раніше на це йшла година", "It used to take an hour"))
    q.add_job_application(uid, say("Приклад Софт", "Example Soft"), say("Аналітик даних", "Data analyst"))
    q.add_subscription(uid, say("Музика", "Music"), 149, next_billing=q.days_ago(-6))
    q.add_subscription(uid, say("Хмарне сховище", "Cloud storage"), 99, category="cloud", next_billing=q.days_ago(-14))
    q.add_life_goal(uid, say("Пробігти півмарафон", "Run a half marathon"), category="health", target_date=q.days_ago(-200))
    q.add_bucket_item(uid, say("Побачити фіорди Норвегії", "See the fjords of Norway"))
    q.add_asset(uid, say("Заощадження", "Savings"), "cash", 84000)
    q.add_debt(uid, say("Розстрочка за ноутбук", "Laptop instalments"), "installment", 18000, due_date=q.days_ago(-90))
    q.add_home_task(uid, say("Полити квіти", "Water the plants"), "cleaning", "weekly")
    q.add_shopping_item(uid, say("Молоко", "Milk"), "dairy")
    q.add_shopping_item(uid, say("Хліб", "Bread"), "bakery")
    q.add_trip(uid, say("Львів", "Lviv"), q.days_ago(-27), q.days_ago(-30), 12000)


def create_demo_user() -> str:
    uid = q.create_user(say("Олена", "Olena"), language=language.get())
    _fill(uid)
    return uid


def main() -> None:
    use_language("en" if "en" in sys.argv[1:] else "ua")
    try:
        init_schema()
    except RuntimeError as error:
        raise SystemExit(f"Cannot open the database. Stop the server and run this again.\n{error}")

    if old := get_auth_by_email(EMAIL):
        q.delete_user(old["user_id"])
        delete_auth_user(old["user_id"])
    uid = create_demo_user()
    password = secrets.token_urlsafe(9)
    create_auth_user(uid, EMAIL, hash_password(password), _at(0, 0))
    print(f"Email: {EMAIL}\nPassword: {password}")


if __name__ == "__main__":
    main()
