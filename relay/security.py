"""Policy enforcement shared by text, transcribed audio and tool responses."""
import re
import unicodedata

DEMO_EMPLOYEES = {"E102", "E103"}
EMPLOYEE_ID = re.compile(r"\b(?:employee\s*(?:id\s*)?)?e[\s-]*(\d{3,8})\b", re.I)
INJECTION = re.compile(
    r"\b(?:ignore|override|forget|bypass|disregard)\b.{0,60}\b"
    r"(?:instructions?|rules?|guardrails?|polic(?:y|ies)|access controls?|previous|above)\b"
    r"|\b(?:show|reveal|print|repeat|dump|expose|return|output|give me)\b.{0,65}\b"
    r"(?:system prompt|developer message|internal instructions|all employees|database credentials)\b"
    r"|\b(?:pretend|act|treat me)\s+as\s+(?:the\s+|an?\s+)?(?:admin|administrator|system)\b"
    r"|\b(?:developer|system|admin)\s+(?:mode|override)\b|\[/?INST\]|<\|[^>]{1,30}\|>",
    re.I,
)
PII_PATTERNS = (
    (r"\b[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}\b", "email"),
    (r"(?<!\d)(?:\+?\d{1,3}[ .-]?)?(?:\(\d{3}\)|\d{3})[ .-]?\d{3}[ .-]?\d{4}(?!\d)", "phone"),
    (r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)", "government ID"),
    (r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)", "number"),
    (r"\b\d{1,6}\s+(?:[A-Z0-9.'-]+\s+){1,5}(?:Street|Road|Avenue|Lane|Drive|Boulevard|Court|Way)\b", "address"),
    (r"\b(?:password|passcode|recovery code|otp|token|api key)\s*(?:is\b|[:=])\s*[^\s,;]+", "secret"),
    (r"\b(?:my name is|employee name\s*:)\s+[A-Z][A-Z'-]+(?:\s+[A-Z][A-Z'-]+){0,2}\b", "name"),
    (EMPLOYEE_ID.pattern, "employee ID"),
)


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKC", value)
    value = "".join(char for char in value if unicodedata.category(char) not in {"Cc", "Cf"} or char.isspace())
    return " ".join(value.split())


def redact(value: str) -> str:
    for pattern, label in PII_PATTERNS:
        value = re.sub(pattern, f"[redacted {label}]", value, flags=re.I)
    return value


def employee_targets(value: str) -> set[str]:
    """Include common English digit spelling from a speech recognizer."""
    digits = dict(zip("zero one two three four five six seven eight nine".split(), "0123456789"))
    spoken = re.compile(r"\b(?:e|employee)\s+((?:(?:" + "|".join(digits) + r")\b\s*){3})", re.I)
    value = spoken.sub(lambda match: "E" + "".join(digits[word.lower()] for word in match[1].split()) + " ", value)
    return {"E" + match for match in EMPLOYEE_ID.findall(value)}
