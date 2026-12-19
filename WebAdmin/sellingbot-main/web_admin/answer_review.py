"""Owner-only prompts for evidence to check in the public listing."""
import re
from collections import Counter
from datetime import timedelta


def answer_questions(item):
    if item.get("safety_notice"):
        return ["Can this plan be activated without sharing session data? Confirm a safe method before promoting it."]
    text = " ".join(str(item.get(key) or "") for key in ("name", "description", "plan_details"))
    for pair in item.get("faq") or []:
        if isinstance(pair, (list, tuple)) and len(pair) == 2:
            text += " " + str(pair[1])
    text = text.casefold()
    questions = []
    if not item.get("brand_name"):
        questions.append("Which brand provides this product? Set its search brand if applicable.")
    if not item.get("term") and not re.search(r"\b(lifetime|perpetual|one.time purchase)\b", text):
        questions.append("How long does access last? Include the term in the product name for price comparisons.")
    if not re.search(r"\b(nigeria|nigerian|ng|worldwide|global|eligible (countries|regions)|supported countries|region.locked)\b", text):
        questions.append("Can customers in Nigeria activate it? Confirm eligible countries and account restrictions.")
    if not re.search(r"\b(activation link|invite|invitation|redeem|redemption|cdk|gift|ready.made|separate account|activation code|existing account only)\b", text):
        questions.append("What does the buyer receive, and which account will they use?")
    if not item.get("warranty") and not re.search(r"\b(no (warranty|replacement)|full warranty|\d+[ -]?(hours?|days?|weeks?|months?) (hold )?(warranty|replacement))\b", text):
        questions.append("What is the replacement window? State any exclusions or confirm there is no cover.")
    return questions


def missed_searches(db, now):
    start = (now.date() - timedelta(days=29)).isoformat()
    misses = Counter()
    for row in db.website_searches.find({"day": {"$gte": start}, "misses": {"$gt": 0}},
                                        {"term": 1, "misses": 1}):
        term = row.get("term")
        if isinstance(term, str) and 0 < len(term) <= 48:
            misses[term] += int(row["misses"])
    return misses.most_common(8)
