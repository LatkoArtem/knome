"""The panel next to the chat: a message changes the number it is about and nothing else."""
import pytest

from graph import queries as q


def _today(person):
    return person.get("/api/today/{id}").json()


def test_a_message_changes_the_panel(person):
    empty = _today(person)
    assert (empty["money"]["month"], empty["health"]["sleep"], empty["learning"]["minutes"], empty["tasks"]["active"]) == (0, None, 0, 0)

    person.ask("витратив 250 на продукти")
    spent = _today(person)
    assert (spent["money"]["today"], spent["money"]["month"]) == (250, 250)
    assert spent["money"]["categories"] == [{"category": "їжа", "spent": 250, "limit": None}]
    assert {key: spent[key] for key in ("health", "learning", "tasks", "workouts")} == {
        key: empty[key] for key in ("health", "learning", "tasks", "workouts")
    }

    person.ask("спав 7 годин, настрій 8", "позаймався SQL 40 хвилин", "задача: подзвонити в банк", "потренувався 30 хв")
    after = _today(person)
    assert (after["health"]["sleep"], after["health"]["mood"], after["learning"]["minutes"], after["workouts"]) == (7, 8, 40, 1)
    assert after["tasks"]["first"][0]["title"] == "подзвонити в банк"
    assert after["money"] == spent["money"]


def test_limits_come_first(person):
    q.set_budget(person.id, "розваги", 800)
    person.ask("витратив 250 на продукти")
    assert [(c["category"], c["spent"], c["limit"]) for c in _today(person)["money"]["categories"]] == [
        ("розваги", 0, 800), ("їжа", 250, None),
    ]


@pytest.mark.parametrize("message", ["скільки я витратив?", "не витратив 250 на продукти", "привіт"])
def test_a_question_changes_nothing(person, message):
    before = _today(person)
    person.ask(message)
    assert _today(person) == before
