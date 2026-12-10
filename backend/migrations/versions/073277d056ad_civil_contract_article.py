"""Publish paragraph one of Civil Code Article 147 with its official page."""

from alembic import op
from sqlalchemy.orm import Session

from scripts.import_reviewed_legislation import import_records

revision = "073277d056ad"
down_revision = "df87ca205b31"
branch_labels = None
depends_on = None

RECORD = (
    "egypt-civil-131-1948-article-147",
    "القانون المدني 131 لسنة 1948 — القوة الملزمة للعقد — المادة 147 (الفقرة الأولى)",
    "https://www.eta.gov.eg/sites/default/files/2024-10/law-131-1948.pdf#page=10",
    10, 10, "legislation",
    "العقد شريعة المتعاقدين، فلا يجوز نقضه ولا تعديله إلا باتفاق الطرفين، أو للأسباب التي يقررها القانون.",
)


def upgrade():
    with Session(bind=op.get_bind(), join_transaction_mode="rollback_only") as db:
        import_records(db, (RECORD,), extraction_method="reviewed_transcription")
        db.flush()


def downgrade():
    pass
