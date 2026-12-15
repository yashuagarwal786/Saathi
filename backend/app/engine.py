"""Deterministic, three-valued scheme rules. No model makes eligibility decisions."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Result:
    status: str
    missing: tuple[str, ...] = ()
    explanation: str = ""


def evaluate(node: dict[str, Any], profile: dict[str, Any]) -> Result:
    """Evaluate rule trees with Kleene AND/OR; absent facts remain UNKNOWN."""
    if "all" in node:
        children = [evaluate(child, profile) for child in node["all"]]
        if any(child.status == "NOT_ELIGIBLE" for child in children):
            return Result("NOT_ELIGIBLE", explanation="A required condition is not met.")
        missing = tuple(sorted({field for child in children for field in child.missing}))
        if missing:
            return Result("UNKNOWN", missing, "More information is needed to assess this condition.")
        return Result("ELIGIBLE", explanation="The recorded conditions passed. An authority makes the final decision.")
    if "any" in node:
        children = [evaluate(child, profile) for child in node["any"]]
        if any(child.status == "ELIGIBLE" for child in children):
            return Result("ELIGIBLE", explanation="At least one recorded alternative passed.")
        missing = tuple(sorted({field for child in children for field in child.missing}))
        if missing:
            return Result("UNKNOWN", missing, "More information is needed to assess the alternatives.")
        return Result("NOT_ELIGIBLE", explanation="None of the recorded alternatives passed.")
    field = node["field"]
    value = profile.get(field)
    if value is None:
        return Result("UNKNOWN", (field,))
    op, expected = node["op"], node["value"]
    outcomes = {
        "==": lambda: value == expected,
        "!=": lambda: value != expected,
        "<": lambda: value < expected,
        "<=": lambda: value <= expected,
        ">": lambda: value > expected,
        ">=": lambda: value >= expected,
        "in": lambda: value in expected,
        "not_in": lambda: value not in expected,
    }
    if op not in outcomes:
        raise ValueError(f"Unsupported rule operator: {op}")
    return Result("ELIGIBLE" if outcomes[op]() else "NOT_ELIGIBLE", explanation=node.get("explanation", "A recorded condition was checked."))


def evaluate_scheme(scheme: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    result = evaluate(scheme["rules"], profile)
    return {"scheme_id": scheme["id"], "status": result.status, "missing_fields": list(result.missing), "explanation": result.explanation, "citations": scheme["citations"]}


def next_question(results: list[dict[str, Any]], profile: dict[str, Any], language: str = "en") -> str | None:
    """Greedy information gain: ask the missing field resolving most unknown schemes."""
    counts: dict[str, int] = {}
    for result in results:
        if result["status"] == "UNKNOWN":
            for field in result["missing_fields"]:
                counts[field] = counts.get(field, 0) + 1
    if not counts:
        return None
    field = sorted(counts, key=lambda key: (-counts[key], key))[0]
    prompts = {
        "has_land": "Do you or your household own cultivable agricultural land, according to official land records? You can skip this.",
        "institutional_landholder": "Is the land owned by an institution? You can skip this.",
        "pmkisan_exclusion": "Does any PM-KISAN exclusion category in the official scheme rules apply to your farmer family? I can explain the categories before you answer.",
        "girl_child_age": "How old is the girl child the account would be for? You can skip this.",
        "child_under_10": "Has the girl child reached her 10th birthday? You can skip this.",
        "location_state": "Which state do you live in? You can skip this.",
        "scheme_registry_match": "After checking the official scheme beneficiary list with a local e-Mitra or CSC, does it show your name? We cannot access that list here, and you can skip this question.",
        "unskilled_work_willing": "Would an adult in your household like to request unskilled manual work under MGNREGA? You can skip this.",
        "has_bank_account": "Do you have a bank account for direct benefit payments? You can skip this.",
        "is_woman": "Is the applicant a woman? This is asked only to explore the related maternity scheme; you can skip it.",
        "pregnancy_count": "Is this your first or second live birth? You can skip this.",
        "child_studying": "Is the child currently enrolled in school? You can skip this.",
        "job_card": "Does your household have a job card under MGNREGA? You can skip this.",
    }
    hindi_prompts = {
        "has_land": "क्या सरकारी भूमि रिकॉर्ड के अनुसार आपके या आपके परिवार के पास खेती की ज़मीन है? आप इस प्रश्न को छोड़ सकते हैं।",
        "institutional_landholder": "क्या ज़मीन किसी संस्था के नाम पर है? आप इस प्रश्न को छोड़ सकते हैं।",
        "pmkisan_exclusion": "क्या आधिकारिक पीएम-किसान नियमों में बताई गई कोई अपवर्जन श्रेणी आपके किसान परिवार पर लागू होती है? उत्तर देने से पहले मैं उन श्रेणियों को समझा सकता हूँ।",
        "girl_child_age": "बचत खाते के लिए लड़की की उम्र कितनी है? आप इस प्रश्न को छोड़ सकते हैं।",
        "child_under_10": "क्या लड़की ने अपना 10वाँ जन्मदिन मना लिया है? आप इस प्रश्न को छोड़ सकते हैं।",
        "location_state": "आप किस राज्य में रहते हैं? आप इस प्रश्न को छोड़ सकते हैं।",
        "scheme_registry_match": "स्थानीय ई-मित्र या सीएससी से आधिकारिक लाभार्थी सूची जाँचने पर क्या उसमें आपका नाम दिखता है? हम यहाँ उस सूची तक पहुँच नहीं सकते। आप प्रश्न छोड़ सकते हैं।",
        "unskilled_work_willing": "क्या आपके परिवार का कोई वयस्क मनरेगा के तहत अकुशल काम माँगना चाहेगा? आप इस प्रश्न को छोड़ सकते हैं।",
        "has_bank_account": "क्या आपके पास सीधे लाभ भुगतान के लिए बैंक खाता है? आप इस प्रश्न को छोड़ सकते हैं।",
        "is_woman": "क्या आवेदक महिला हैं? यह प्रश्न केवल संबंधित मातृत्व योजना देखने के लिए है; आप इसे छोड़ सकते हैं।",
        "pregnancy_count": "क्या यह आपका पहला या दूसरा जीवित जन्म है? आप इस प्रश्न को छोड़ सकते हैं।",
        "child_studying": "क्या बच्चा अभी स्कूल में पढ़ रहा है? आप इस प्रश्न को छोड़ सकते हैं।",
        "job_card": "क्या आपके परिवार के पास मनरेगा का जॉब कार्ड है? आप इस प्रश्न को छोड़ सकते हैं।",
    }
    if language == "hi":
        return hindi_prompts.get(field, "क्या आप इस जानकारी के बारे में थोड़ा बता सकते हैं? आप इस प्रश्न को छोड़ सकते हैं।")
    return prompts.get(field, f"Could you share a little about {field.replace('_', ' ')}? You can skip this.")
