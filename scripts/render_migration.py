"""Render an Alembic migration that creates the given ORM tables — no database needed.

Usage: python scripts/render_migration.py <rev> <down_rev|-> "<message>" table [table ...]
Writes apps/api/migrations/versions/<rev>_<slug>.py. CI then proves `alembic upgrade head`
matches the models (`alembic check`), so a hand-rendered migration can't drift silently.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from alembic.autogenerate import render_python_code
from alembic.operations import ops
from sqlalchemy import Enum

from twiggy_api.db import models  # noqa: F401
from twiggy_api.db.base import Base

TEMPLATE = '''"""{message}

Revision ID: {rev}
Revises: {down}
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "{rev}"
down_revision: str | None = {down_repr}
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
{up}


def downgrade() -> None:
{down_body}
'''


def main() -> None:
    rev, down, message, *tables = sys.argv[1:]
    meta = Base.metadata
    creates = [ops.CreateTableOp.from_table(meta.tables[t]) for t in tables]
    index_ops = [
        ops.CreateIndexOp.from_index(ix)
        for t in tables
        for ix in sorted(meta.tables[t].indexes, key=lambda i: str(i.name))
    ]
    up = render_python_code(ops.UpgradeOps(ops=[*creates, *index_ops]), render_as_batch=False)
    # inner types of postgresql.ARRAY are rendered without the "sa." prefix
    up = re.sub(r"postgresql\.ARRAY\((?!sa\.)(\w+\()", r"postgresql.ARRAY(sa.\1", up)
    up = up.replace("astext_type=Text()", "astext_type=sa.Text()")
    # a Postgres enum shared by several columns must only be created once
    seen: set[str] = set()

    def _once(m: re.Match[str]) -> str:
        name = m.group(2)
        if name in seen:
            return f"postgresql.ENUM(name='{name}', create_type=False)"
        seen.add(name)
        return m.group(0)

    up = re.sub(r"sa\.Enum\((.*?)name='(\w+)'\)", _once, up)
    drops = [f'    op.drop_table("{t}")' for t in reversed(tables)]
    enum_names = sorted(
        {c.type.name for t in tables for c in meta.tables[t].columns if isinstance(c.type, Enum)}
    )
    drops += [f'    sa.Enum(name="{n}").drop(op.get_bind(), checkfirst=True)' for n in enum_names]
    # render_python_code indents with 4 spaces and wraps the body in "###" comments
    body = "\n".join(ln for ln in up.splitlines() if "###" not in ln).strip("\n")
    slug = re.sub(r"[^a-z0-9]+", "_", message.lower()).strip("_")[:40]
    out = Path("apps/api/migrations/versions") / f"{rev}_{slug}.py"
    out.write_text(
        TEMPLATE.format(
            message=message,
            rev=rev,
            down=down if down != "-" else "",
            down_repr=repr(down) if down != "-" else "None",
            up=body or "    pass",
            down_body="\n".join(drops) or "    pass",
        ),
        encoding="utf-8",
    )
    print(out)


if __name__ == "__main__":
    main()
