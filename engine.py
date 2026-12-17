"""Evidence-gated regression triage for a small, synthetic retail issue catalog."""
from dataclasses import dataclass, asdict
import re
import uuid

from memory import tokens, MemoryUnavailable


@dataclass(frozen=True)
class Issue:
    key: str
    title: str
    area: str
    symptom: str
    failed: str
    fix: str
    fixed_in: str
    check: str
    report: str


ISSUES = [
    Issue("BUG-1042", "Cart loss after app switching", "cart",
          "Switching out of the Android app to copy a WhatsApp coupon left the cart empty on return.",
          "Increasing the cache lifetime did not survive a session reset.",
          "Restore the server-side cart when the app resumes.", "2.3",
          "Add an item, switch out for ten seconds, then check the restore request and cart ID on resume.",
          "I opened WhatsApp to copy a coupon. When I came back, my basket was empty."),
    Issue("BUG-1081", "Duplicate charge on retry", "payment",
          "After a network timeout, a payment retry charged a shopper twice.",
          "Disabling the pay button could not stop network retries.",
          "Reuse an idempotency key across retries of the same checkout attempt.", "2.4",
          "Use a test checkout, simulate a lost acknowledgement and compare both request keys.",
          "My card was charged twice when the app retried my payment."),
    Issue("BUG-1112", "Duplicate push alerts", "notification",
          "Each push notification was delivered twice to one device.",
          "A delivery delay only postponed the duplicate notification.",
          "Deduplicate deliveries by event ID and installation.", "2.3",
          "Replay a sample event twice and compare installation IDs and delivery receipts.",
          "Every push notification appears twice on my phone.")
]
CATALOG = {i.key: i for i in ISSUES}
POLICY_ID = "recur-guest-cart-30"
POLICY = ("Reviewer correction for Android cart loss after app switching. A guest basket expires "
          "at 30 minutes of inactivity. This expiry does not apply to signed-in shoppers.")
BASELINE = "Ask for the reproduction steps and compare the build against the issue history."


def source_id(issue):
    return "recur-" + issue.key.lower()


def history():
    return {source_id(i): f"{i.key}. {i.symptom} Failed attempt: {i.failed} "
            f"Fix shipped in v{i.fixed_in}: {i.fix} Verification: {i.check}" for i in ISSUES}


def version(s):
    if not s:
        return None
    if not re.fullmatch(r"v?\d{1,4}\.\d{1,4}(?:\.\d{1,4})?", s):
        raise ValueError("Enter a build like 2.5 or leave it blank.")
    numbers = [int(p) for p in s.removeprefix("v").split(".")]
    return tuple(numbers + [0] * (3 - len(numbers)))


def field(data, key, limit=1600):
    value = data.get(key, "")
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"Invalid {key}.")
    return value.strip()


def save_review(store, data):
    issue = CATALOG.get(field(data, "key", 16))
    note = field(data, "note", 650)
    if not issue or len(note) < 5:
        raise ValueError("Select an issue and enter a useful review note.")
    doc = "review-" + issue.key.lower() + "-" + uuid.uuid4().hex[:12]
    store.retain({doc: f"Engineer note for {issue.key}, {issue.title}. {note}"})
    return {"message": "Review saved. Run the report again to check recall.", "id": doc}


def investigate(store, data):
    report = field(data, "report")
    build = field(data, "build", 24)
    current = version(build)
    account = field(data, "account", 16) or "unknown"
    platform = field(data, "platform", 16) or "Android"
    away = field(data, "minutes", 5)
    if len(report) < 6:
        raise ValueError("Describe what happened in the app.")
    if account not in {"signed in", "guest", "unknown"} or platform not in {"Android", "iOS", "Web"}:
        raise ValueError("Use a supported account and platform.")
    if away and (not re.fullmatch(r"[0-9]+", away) or int(away) > 10080):
        raise ValueError("Time away must be between 0 and 10080 minutes.")
    query = (f"{report} Platform {platform}. Build {build or 'unknown'}. Account {account}. "
             f"Minutes away {away or 'unknown'}. What matching earlier incident, failed attempt, "
             "released fix and relevant account policy apply?")
    facts = store.recall(query)
    ids = {row["id"] for row in facts}
    words = tokens(report)
    candidates = [i for i in ISSUES if i.area in words and source_id(i) in ids]
    result = {"before": BASELINE, "decision": "Need more evidence", "next": BASELINE,
              "issue": None, "facts": facts, "query": query, "mode": store.mode}
    if len(candidates) != 1:
        if len(candidates) > 1:
            result["next"] = "Separate the symptoms and investigate one issue at a time."
        return result
    issue = candidates[0]
    cart = issue.area == "cart"
    result["issue"] = asdict(issue)
    if cart and platform != "Android":
        decision, step = "Check platform", "The historical cart issue concerned Android. Reproduce on this platform separately."
    elif cart and (not words.intersection({"empty", "missing", "cleared", "blank", "disappears", "vanished"})
                   or not words.intersection({"switch", "whatsapp", "return", "returned", "came", "resumed", "coupon", "away", "resume"})):
        decision, step = "Check the trigger", "Confirm that the cart emptied after leaving the app and returning."
    elif not cart and not words.intersection({"duplicate", "double", "two", "doubled", "repeated"}):
        decision, step = "Check the symptom", "Ask whether the same event happened twice."
    elif current is None:
        decision, step = "Ask for build", "Request the app version before comparing releases."
    elif current < version(issue.fixed_in):
        decision, step = "Earlier build", "Retest on a build containing the fix before reopening the ticket."
    elif cart and account == "unknown":
        decision, step = "Ask about account", "Was the shopper signed in or using a guest basket?"
    elif cart and account == "guest" and not away:
        decision, step = "Check inactivity", "How many minutes was the guest away from the app?"
    elif cart and account == "guest" and POLICY_ID in ids and int(away) >= 30:
        decision, step = "Expected guest expiry", "The recalled 30-minute rule applies. Verify the session type before closing."
    else:
        decision, step = "Possible regression", issue.check
    result.update(decision=decision, next=step)
    if data.get("reflect") is True and hasattr(store, "reflect"):
        try:
            result["suggestion"] = store.reflect(query)
        except MemoryUnavailable as exc:
            result["warning"] = str(exc)
    return result
