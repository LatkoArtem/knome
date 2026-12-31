"""Invented data for the demo: about four months of spending, 45 days of sleep, study and workouts, three weeks of food.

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
    now = datetime.now().astimezone()
    moment = now.replace(hour=hour, minute=0, second=0, microsecond=0) - timedelta(days=days_ago)
    return min(moment, now).isoformat()  # early in the morning the breakfast of today is not in the future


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
    for category, limit in (("їжа", 12000), ("транспорт", 2000), ("розваги", 1000)):
        q.set_budget(uid, category, limit)

    q.create_workout_program(uid, say("Сила, 3 дні", "Strength, 3 days"), "сила", 3, "тренажерний зал", "середній", 60)
    work = say("Робота", "Work")
    q.add_task(uid, say("Підготувати презентацію", "Prepare the slides"), priority=5, due_date=q.days_ago(-2), project=work)
    q.add_task(uid, say("Записатися до стоматолога", "Book a dentist"), priority=3)
    q.add_task(uid, say("Оплатити інтернет", "Pay for the internet"), priority=3, due_date=q.days_ago(-5))
    _fill_habits(uid)
    q.add_project(uid, work, say("Квартальний звіт", "Quarterly report"), q.days_ago(-20))
    for day, uk, en, mood, energy in (
        (6, "Важкий тиждень позаду. Нарешті виспалася.", "The hard week is over. I finally slept enough.", 7, 6),
        (3, "Презентація рухається, лишилися два слайди.", "The slides are moving, two are left.", 7, 7),
        (0, "Спокійний день, усе заплановане зроблено.", "A calm day, everything planned is done.", 8, 7),
    ):
        q.add_journal_entry(uid, say(uk, en), mood=mood, energy=energy, date=_at(day, 8))
    q.add_gratitude_entry(uid, say("Тепла погода", "Warm weather"), say("Довгий сон", "A long sleep"), date=_at(4, 21))
    q.add_gratitude_entry(
        uid, say("Прогулянка в парку", "A walk in the park"), say("Розмова з другом", "A talk with a friend"),
        say("Добра кава", "Good coffee"), date=_at(1, 21),
    )
    maria = q.add_contact(
        uid, say("Марія", "Maria"), "friend", birthday=f"1996-{q.days_ago(-9)[5:]}", notes=say("Любить настільні ігри", "Likes board games")
    )
    andrii = q.add_contact(uid, say("Андрій", "Andrii"), "colleague")
    q.add_contact(uid, say("Мама", "Mum"), "family", birthday=f"1968-{q.days_ago(-70)[5:]}")
    q.add_interaction(uid, maria, say("Домовилися зіграти в суботу", "We agreed to play on Saturday"), "call", date=q.days_ago(2))
    q.add_interaction(uid, andrii, say("Обговорили звіт", "We talked about the report"), "meeting", date=q.days_ago(5))
    q.add_career_skill(uid, "SQL", 6, "technical")
    q.add_career_skill(uid, "Python", 5, "technical")
    q.add_career_skill(uid, say("Презентації", "Presentations"), 7, "soft")
    q.add_achievement(uid, say("Звіт збирається сам", "The report builds itself"), say("Раніше на це йшла година", "It used to take an hour"))
    q.add_job_application(uid, say("Приклад Софт", "Example Soft"), say("Аналітик даних", "Data analyst"))
    q.add_subscription(uid, say("Музика", "Music"), 149, next_billing=q.days_ago(-6))
    q.add_subscription(uid, say("Хмарне сховище", "Cloud storage"), 99, category="cloud", next_billing=q.days_ago(-14))
    q.add_subscription(uid, say("Мовний застосунок", "Language app"), 1800, billing_cycle="yearly", category="education", next_billing=q.days_ago(-80))
    q.add_life_goal(uid, say("Пробігти півмарафон", "Run a half marathon"), category="health", target_date=q.days_ago(-200))
    q.add_life_goal(uid, say("Перейти в команду аналітики", "Move to the analytics team"), category="career", target_date=q.days_ago(-120))
    q.add_bucket_item(uid, say("Побачити фіорди Норвегії", "See the fjords of Norway"))
    q.add_bucket_item(uid, say("Навчитися кататися на сноуборді", "Learn to snowboard"), "health")
    q.add_asset(uid, say("Заощадження", "Savings"), "cash", 84000)
    q.add_asset(uid, say("Облігації", "Bonds"), "investment", 25000)
    q.add_debt(uid, say("Розстрочка за ноутбук", "Laptop instalments"), "loan", 18000, due_date=q.days_ago(-90))
    q.add_home_task(uid, say("Полити квіти", "Water the plants"), "garden", "weekly")
    q.add_home_task(uid, say("Помити вікна", "Clean the windows"), "cleaning", "quarterly")
    for uk, en, category in (("Молоко", "Milk", "dairy"), ("Хліб", "Bread", "bakery"), ("Яблука", "Apples", "produce")):
        q.add_shopping_item(uid, say(uk, en), category)
    q.add_trip(uid, say("Львів", "Lviv"), q.days_ago(-27), q.days_ago(-30), 12000)


def _fill_habits(uid: str) -> None:
    """Food of three weeks, tasks that are done and focus sessions."""
    rnd = random.Random(8)  # not the one above: its numbers, and the forecast with them, stay as they were
    breakfast = [("вівсянка", "oatmeal", 320), ("омлет", "omelette", 280), ("сирники", "cottage cheese pancakes", 410)]
    lunch = [("борщ", "borscht", 420), ("рис із куркою", "chicken with rice", 610), ("паста", "pasta", 680)]
    dinner = [("салат із тунцем", "tuna salad", 380), ("запечена риба", "baked fish", 450), ("гречка з грибами", "buckwheat with mushrooms", 430)]
    for day in range(20, -1, -1):
        for hour, dishes in ((8, breakfast), (13, lunch), (19, dinner)):
            if day or hour == 8:
                uk, en, calories = rnd.choice(dishes)
                q.add_food_entry(uid, say(uk, en), calories + rnd.randint(-40, 60), date=_at(day, hour))
        if day:
            for block in range(rnd.randint(0, 3)):
                q.add_pomodoro(uid, date=_at(day, 10 + block))

    for day, uk, en in (
        (1, "Надіслати рахунок", "Send the invoice"), (2, "Забрати посилку", "Pick up the parcel"),
        (2, "Відповісти орендодавцю", "Answer the landlord"), (4, "Оновити резюме", "Update the CV"),
        (5, "Купити подарунок", "Buy a present"), (6, "Перевірити квартальні цифри", "Check the quarterly numbers"),
        (9, "Поміняти лампу", "Change the lamp"), (11, "Записати витрати за місяць", "Write down the monthly spending"),
        (15, "Здати взуття в ремонт", "Take the shoes to repair"), (22, "Подати документи", "Hand in the documents"),
    ):
        q.update_task_status(q.add_task(uid, say(uk, en)), "done", _at(day, 17))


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
