"""Delete documents with NULL embeddings so seed script can re-insert with real ones."""
import asyncio
from sqlalchemy import text


async def main() -> None:
    from app.db.postgres import SessionLocal

    async with SessionLocal() as db:
        r = await db.execute(text("SELECT id FROM workspaces LIMIT 1"))
        ws_id = r.scalar()
        if not ws_id:
            print("[ERR] No workspace found")
            return
        print(f"[OK] Workspace: {ws_id}")

        await db.execute(text(f"SET LOCAL app.workspace_id = '{ws_id}'"))

        r = await db.execute(text("SELECT COUNT(*) FROM documents WHERE embedding IS NULL"))
        count = r.scalar()
        print(f"[INFO] Documents with NULL embedding: {count}")

        if count:
            await db.execute(text("DELETE FROM documents WHERE embedding IS NULL"))
            await db.commit()
            print(f"[OK] Deleted {count} null-embedding documents. Re-run seed script.")
        else:
            print("[INFO] No null-embedding documents found.")


if __name__ == "__main__":
    asyncio.run(main())
