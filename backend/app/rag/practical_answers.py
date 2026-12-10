"""Direct answers for narrowly matched questions with known catalog sources."""

import re

from app.utils.arabic import simple_normalize


def grounded_practical_answer(question, excerpts):
    normalized = simple_normalize(question)
    if re.search(r"يطرد|طرد|اخلاء|فسخ", normalized) and re.search(
        r"قبل.*(?:العقد|المدة)|العقد.*(?:لسه|ما خلص)", normalized
    ):
        lease = [
            item for item in excerpts
            if item["source_url"].split("#", 1)[0]
            == "https://www.eta.gov.eg/sites/default/files/2024-10/law-131-1948.pdf"
            and "المادتان 147 و598" in item["title"]
        ]
        if lease:
            return {
                "legalDomain": "قانون مدني — إيجار",
                "preliminaryApplication": (
                    "لو الإيجار محدد المدة وخاضع للقانون المدني، طلب المالك وحده ما ينهيش العقد "
                    "قبل موعده. سبب طلب الإخلاء وبنود الفسخ ممكن يغيّروا النتيجة."
                ),
                "explanation": lease[0]["text"],
                "possibleProcedures": [
                    "راجع تاريخ انتهاء العقد وأي بند بخصوص الفسخ أو الإنهاء المبكر.",
                    "احتفظ بعقد الإيجار وإيصالات الأجرة والرسائل وأي إنذار وصلك.",
                    "لو استلمت إنذار أو ورقة من المحكمة، اعرضها مع العقد والإيصالات لتحديد الرد وميعاده.",
                ],
                "missingInformation": [
                    "إمتى اتكتب العقد وإمتى تنتهي مدته؟",
                    "هل المالك ذكر سبب للإخلاء أو بعت إنذار مكتوب؟",
                ],
            }, lease + [item for item in excerpts if item["article_number"] == "598"]
    if re.search(r"رفد|فصل", normalized) and re.search(r"شغل|عمل|شركة|وظيفة", normalized) and re.search(
        r"سبب|ما قال|مقال|بدون|من غير", normalized
    ):
        labor = [
            item for item in excerpts
            if item["article_number"] == "148"
            and item["source_url"] == "https://portal.eta.gov.eg/sites/default/files/2026-03/law.no_.14.of_.2025.pdf#page=63"
        ]
        if labor:
            return {
                "legalDomain": "قانون العمل",
                "preliminaryApplication": (
                    "لو قانون العمل رقم ١٤ لسنة ٢٠٢٥ ينطبق على حالتك، الفصل كجزاء تأديبي من "
                    "اختصاص المحكمة العمالية. لازم نعرف سبب إنهاء العلاقة عشان نحدد إذا كان ده فصل تأديبي."
                ),
                "explanation": labor[0]["text"],
                "possibleProcedures": [
                    "اطلب مبرر إنهاء العمل وتاريخ سريانه كتابيًا، واحتفظ بصورة من طلبك وأي رد.",
                    "اجمع عقدك وكشوف الأجر والرسائل وأي قرار أو إنذار استلمته.",
                    "اعرض الأوراق على محامٍ عمالي لتحديد الإجراء والميعاد وفق تاريخ الواقعة ونوع الإنهاء.",
                ],
                "missingInformation": [
                    "إمتى حصل الفصل وكيف اتبلغت؟",
                    "هل وصلك قرار مكتوب أو كان فيه تحقيق تأديبي؟",
                ],
            }, labor
    return None
