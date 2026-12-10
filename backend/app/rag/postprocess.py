"""Law-aware reranking, citation verification and deadline flagging."""
import re
from app.utils.arabic import simple_normalize
from typing import Any, Dict, List


_RULES = [
    (r"فصل|عامل|موظف|صاحب العمل|مرتب|راتب|اجاز|إجاز|نهاية الخدمة|مستحقات|إنذار|انذار|عقد عمل|تأمينات|استقال", ["العمل"]),
    (r"إيجار|ايجار|مؤجر|مستأجر|شقة|شقه|طرد|إخلاء|اخلاء", ["تأجير", "الإيجار", "ايجار", "إيجار"]),
    (r"مستهلك|منتج|استرجاع|ضمان|فاتورة|بضاعة", ["المستهلك"]),
    (r"شيك|كمبيالة|إفلاس|افلاس|تاجر", ["التجارة", "التجاري"]),
    (r"ابتزاز|تهديد|اختراق|انترنت|إنترنت|قذف|جريمة إلكترونية|فيسبوك|واتساب|حسابي|صوري|صور", ["تقنية المعلومات", "المعلوماتية", "العقوبات"]),
    (r"طلاق|نفقة|حضانة|خلع|زواج|رؤية|أحوال شخصية", ["الأحوال الشخصية", "الاحوال الشخصية", "الأسرة"]),
    (r"سرقة|ضرب|قتل|جنحة|جناية|عقوبة|نصب|احتيال", ["العقوبات"]),
    (r"ملكية فكرية|حق مؤلف|علامة تجارية|براءة", ["الملكية الفكرية"]),
    (r"رفع دعوى|اختصاص|استئناف|نقض|طعن|صحيفة|إعلان", ["المرافعات", "الإجراءات"]),
]

_ART_REF = re.compile(r"(?:المادة|مادة)\s*[\d٠-٩]+")
_DEADLINE = re.compile(r"([\d٠-٩]+)\s*(يوماً|يوما|يوم|أيام|ايام|شهراً|شهرا|شهر|أشهر|اشهر|شهور|سنة|سنوات|سنين|ساعة|ساعات)")
_STRAY = re.compile(r"(?<=[\u0600-\u06FF])[A-Za-z\u0400-\u04FF]+|[A-Za-z\u0400-\u04FF]+(?=[\u0600-\u06FF])")
_TYPOS = {"القحمة": "المحكمة", "المحكة": "المحكمة"}


def rerank_for_question(results, question, limit=8):
    """Boost articles of the law the question is actually about."""
    q = question or ""
    if _ART_REF.search(q):
        return list(results)[:limit]
    wanted = []
    for pat, subs in _RULES:
        if re.search(pat, q):
            wanted.extend(subs)

    def key(item):
        i, r = item
        score = float(getattr(r, "score", 0) or 0)
        title = getattr(r, "title", "") or ""
        if wanted and any(s in title for s in wanted):
            score = score * 3 + 5
        return (-score, i)

    ordered = [r for _, r in sorted(enumerate(results), key=key)]
    return ordered[:limit]


def _clean(t):
    if not isinstance(t, str):
        return t
    t = _STRAY.sub("", t)
    for a, b in _TYPOS.items():
        t = t.replace(a, b)
    return t


def _two_sentences(t):
    if not isinstance(t, str) or len(t) <= 300:
        return t
    parts = re.split(r"(?<=[.!؟?])\s+", t.strip())
    out = " ".join(parts[:2])
    return parts[0] if len(out) > 330 and len(parts[0]) > 40 else out


def _duration_keys(text: str) -> set[tuple[str, str]]:
    return {
        (match.group(1), match.group(2)[:2])
        for match in _DEADLINE.finditer(simple_normalize(text or ""))
    }


def finalize_answer(answer: Dict[str, Any], reviewed_texts: List[str]) -> Dict[str, Any]:
    # Only the application can attach source records from its legal database.
    answer["relevantLegalTexts"] = []
    answer["answerSources"] = []
    reviewed_durations = _duration_keys(" ".join(reviewed_texts))
    omitted_deadline = False
    for key in ("understandingOfQuestion", "explanation", "preliminaryApplication"):
        value = answer.get(key)
        if not isinstance(value, str):
            answer[key] = ""
            continue
        paragraphs = []
        for paragraph in re.split(r"\n\s*\n", _clean(value)):
            sentences = re.split(r"(?<=[.!؟?])\s+", paragraph)
            retained = [s for s in sentences if _duration_keys(s) <= reviewed_durations]
            omitted_deadline |= len(retained) != len(sentences)
            if retained:
                paragraphs.append(" ".join(retained))
        answer[key] = "\n\n".join(paragraphs)
    answer["preliminaryApplication"] = _two_sentences(answer["preliminaryApplication"])
    for key in ("missingInformation", "possibleProcedures"):
        items = answer.get(key)
        items = items if isinstance(items, list) else []
        retained = [_clean(s) for s in items if isinstance(s, str) and _duration_keys(s) <= reviewed_durations]
        omitted_deadline |= len(retained) != len(items)
        answer[key] = retained
    if omitted_deadline:
        answer["missingInformation"].append("لو سؤالك عن ميعاد إجراء، اذكر نوعه وتاريخ الإعلان أو استلام الورقة.")
    return answer


_W = r"(?<![\u0600-\u06FF])"
_EXPAND = [
    (_W + r"(?:سرق|سرقة|سارق|موبايل|محفظة|شنطة|نشل)", "السرقة اختلس منقولا مملوكا لغيره سارق السرقات"),
    (_W + r"(?:ضرب|اتضرب|اعتد|إصاب|اصاب|مشاجر|خناق)", "الضرب الجرح عمدا إيذاء الأشغال الشخصية"),
    (_W + r"(?:نصب|احتيال|نصاب|استولى)", "النصب الاحتيال الاستيلاء على نقود"),
    (_W + r"(?:ابتز|هدد|تهديد|بيهدد)", "التهديد الحصول بالتهديد على مبلغ من النقود"),
    (_W + r"(?:قتل|قتله)", "القتل عمدا"),
    (_W + r"(?:سب|شتم|قذف|اهان|إهان)", "السب القذف خدش الشرف والاعتبار"),
    (_W + r"(?:تحرش|معاكس)", "التعرض للغير إيحاءات جنسية التحرش"),
    (_W + r"(?:تزوير|مزور|زور)", "التزوير محرر مزور"),
    (_W + r"(?:خيانة|وصل امانة|وصل أمانة|إيصال أمانة|ايصال امانة)", "خيانة الأمانة اختلس بدد وديعة"),
    (_W + r"(?:اختراق|هاك|هكر|حسابي|فيسبوك|واتساب)", "الدخول غير المشروع النظام المعلوماتي الحساب الخاص"),
    (_W + r"(?:صور|فيديو|تسريب)", "الاعتداء على حرمة الحياة الخاصة الصور المحادثات"),
]


def expand_query(q):
    q = q or ""
    extra = [e for pat, e in _EXPAND if re.search(pat, q)]
    return (q + " " + " ".join(extra)).strip() if extra else q
