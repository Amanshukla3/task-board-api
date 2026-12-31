"""Pages for long lists: never everything at once, only 10 rows at a time."""

from sqlalchemy import func, select

PAGE_SIZE = 10


def paginate(db, query, page, total_name):
    """Read only one page of this query. Also say how many rows and pages there are.

    total_name is the name of the total in the answer, for example "total_tasks".
    """
    # The database counts the rows, so they do not have to be loaded for that.
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    # Page 1 skips nothing, page 2 skips the first 10 rows, page 3 the first 20.
    rows = query.limit(PAGE_SIZE).offset((page - 1) * PAGE_SIZE)
    return {
        "page": page,
        "total_pages": max(1, -(-total // PAGE_SIZE)),  # rounded up: 12 rows = 2 pages
        total_name: total,
        "items": db.scalars(rows).all(),
    }
