"""Copy a staged Drive catalog into the configured database without publishing it.

Use --dry-run to validate against the destination. Take a restorable backup
before applying to a production database.
"""

import argparse
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from sqlalchemy import insert, select

from app.database import SessionLocal
from app.models.library_catalog import LibraryAsset, LibraryTextChunk


ASSET_FIELDS = (
    "external_file_id", "parent_external_id", "original_path", "title",
    "source_url", "mime_type", "byte_size", "sha256", "category",
    "extraction_status",
)
CHUNK_FIELDS = ("chunk_index", "page_start", "page_end", "text", "extraction_method")


def import_drive_text(source, target):
    assets = source.execute(
        """SELECT * FROM library_assets WHERE provider = 'google_drive'
           ORDER BY external_file_id"""
    )
    existing = {
        asset.external_file_id: asset
        for asset in target.scalars(select(LibraryAsset).filter_by(provider="google_drive"))
    }
    added_assets = added_chunks = 0
    while rows := assets.fetchmany(100):
        mapped_assets = {}
        for row in rows:
            asset = existing.get(row["external_file_id"])
            if asset is None:
                asset = LibraryAsset(
                    provider="google_drive", review_status="unverified", rights_status="unknown",
                    **{field: row[field] for field in ASSET_FIELDS},
                )
                target.add(asset)
                added_assets += 1
            elif asset.sha256 and row["sha256"] and asset.sha256 != row["sha256"]:
                raise ValueError(f"Different file revision for Drive ID {row['external_file_id']}")
            elif asset.review_status == "unverified" and asset.extraction_status == "pending":
                asset.sha256 = row["sha256"] or asset.sha256
                asset.extraction_status = row["extraction_status"]
            mapped_assets[row["id"]] = asset
        target.flush()

        source_ids = list(mapped_assets)
        existing_ids = [
            asset.id for asset in mapped_assets.values() if asset.external_file_id in existing
        ]
        existing_chunks = defaultdict(dict)
        if existing_ids:
            for chunk in target.scalars(
                select(LibraryTextChunk).where(LibraryTextChunk.asset_id.in_(existing_ids))
            ):
                existing_chunks[chunk.asset_id][chunk.chunk_index] = chunk
        placeholders = ",".join("?" for _ in source_ids)
        staged_chunks = source.execute(
            f"SELECT * FROM library_text_chunks WHERE asset_id IN ({placeholders})",
            source_ids,
        )
        new_chunks = []
        for staged in staged_chunks:
            asset = mapped_assets[staged["asset_id"]]
            previous = existing_chunks[asset.id].get(staged["chunk_index"])
            fields = {field: staged[field] for field in CHUNK_FIELDS}
            if previous is not None:
                if any(getattr(previous, field) != value for field, value in fields.items()):
                    raise ValueError(f"Conflicting text for Drive ID {asset.external_file_id}")
                continue
            new_chunks.append({"asset_id": asset.id, "verified": False, **fields})
            added_chunks += 1
            if len(new_chunks) == 250:
                target.execute(insert(LibraryTextChunk), new_chunks)
                new_chunks.clear()
        if new_chunks:
            target.execute(insert(LibraryTextChunk), new_chunks)
    return added_assets, added_chunks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    stage = args.stage.resolve(strict=True)
    with closing(sqlite3.connect(f"{stage.as_uri()}?mode=ro", uri=True)) as source, SessionLocal() as target:
        source.row_factory = sqlite3.Row
        source.execute("BEGIN")
        assets, chunks = import_drive_text(source, target)
        if args.apply:
            target.commit()
        else:
            target.rollback()
    print(f"{'Imported' if args.apply else 'Would import'} {assets} Drive assets and {chunks} text chunks.")


if __name__ == "__main__":
    main()
