"""Publish a source-linked lease example and its Civil Code definition."""

from alembic import op
from sqlalchemy.orm import Session

from scripts.import_reviewed_legislation import import_records

revision = "df87ca205b31"
down_revision = "b492c73ac011"
branch_labels = None
depends_on = None

SOURCE = "https://www.eta.gov.eg/sites/default/files/2024-10/law-131-1948.pdf#page=44"
ARTICLE = (
    "egypt-civil-131-1948-article-558",
    "القانون المدني 131 لسنة 1948 — تعريف عقد الإيجار — المادة 558",
    SOURCE, 44, 44, "legislation",
    "الإيجار عقد يلتزم المؤجر بمقتضاه أن يمكن المستأجر من الانتفاع بشيء معين مدة معينة لقاء أجر معلوم.",
)
TEMPLATE = (
    "egypt-civil-fixed-term-residential-lease-example",
    "نموذج عقد إيجار سكني محدد المدة",
    SOURCE, 44, 44, "template",
    """صيغة تعليمية لعقد إيجار سكني محدد المدة، للحالات التي يحكمها القانون المدني المصري. راجع النظام القانوني المنطبق قبل استخدام النموذج.

١. الطرفان
المؤجر [الاسم والعنوان والصفة] والمستأجر [الاسم والعنوان].

٢. العين والغرض
يؤجر الطرف الأول للطرف الثاني الوحدة الكائنة في [العنوان ورقم الوحدة والطابق] لاستعمالها للسكن. يثبت الطرفان حالة الوحدة ومفاتيحها وملحقاتها في محضر التسليم.

٣. المدة والتسليم
تبدأ مدة الإيجار في [التاريخ] وتنتهي في [التاريخ]. يحدد الطرفان تاريخ التسليم في [التاريخ] ويوثّقان أي اتفاق لاحق على التجديد.

٤. الأجرة والتأمين
الأجرة [المبلغ بالجنيه المصري]، وتُدفع كل [الفترة] في [الموعد] بطريقة [وسيلة الدفع]. يثبت السداد بإيصال أو بتحويل قابل للإثبات. إن اتفق الطرفان على تأمين، يذكران قيمته وحالات الخصم منه وطريقة رده.

٥. المرافق والإخطارات
يتفق الطرفان على من يتحمل [المرافق والصيانة]، وعلى عناوين ووسائل الإخطار. يحرر الطرفان محضرًا عند رد العين والمفاتيح.

تاريخ التوقيع [التاريخ] · توقيع المؤجر [التوقيع] · توقيع المستأجر [التوقيع]

الأساس القانوني: المادة 558 من القانون المدني بشأن العين والمدة والأجرة. راجع أيضًا المادتين 598 و599 عند بحث انتهاء المدة أو التجديد الضمني.""",
)


def upgrade():
    with Session(bind=op.get_bind(), join_transaction_mode="rollback_only") as db:
        import_records(db, (ARTICLE,), extraction_method="reviewed_transcription")
        import_records(db, (TEMPLATE,), extraction_method="editorial_template")
        db.flush()


def downgrade():
    pass
