from datetime import datetime
from web_admin.answer_review import answer_questions, missed_searches


def test_review_checks_buyer_answers_and_safety():
    item = dict(name="Example", brand_name="Example", term="1 month", warranty="7 days")
    assert len(answer_questions(item)) == 2
    item["faq"] = [["Is Nigeria supported?", "Check with support."]]
    assert len(answer_questions(item)) == 2
    item["faq"] = [["How does it work?", "Redeem the activation link in Nigeria."]]
    assert not answer_questions(item)
    item["safety_notice"] = True
    assert "session data" in answer_questions(item)[0]


def test_misses_roll_up_by_term():
    class Searches:
        def find(self, query, projection):
            assert query["day"]["$gte"] == "2026-11-21"
            return [{"term": "a", "misses": 2}, {"term": "b", "misses": 3}, {"term": "a", "misses": 4}]
    class DB:
        website_searches = Searches()
    assert missed_searches(DB(), datetime(2026, 12, 20)) == [("a", 6), ("b", 3)]
