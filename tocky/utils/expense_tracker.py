# Tracks expense and writes them to the sqlite table

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from app.db.utils import DbContext


@dataclass
class ExpenseEntry:
    phase: str
    toc_queue_id: int
    cost: int
    duration: int
    batch_id: int | None
    record: dict[str, Any]

    def to_sql(self) -> tuple[str, tuple]:
        """Return SQL statement and parameters for inserting this expense."""
        return (
            """
                INSERT INTO expenses (toc_queue_id, batch_id, phase, cost, duration, record)
                VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                self.toc_queue_id,
                self.batch_id,
                self.phase,
                self.cost,
                self.duration,
                json.dumps(self.record)
            )
        )


@dataclass
class DbExpenseEntry(ExpenseEntry):
    id: int
    created: datetime

    @staticmethod
    def from_db_row(row: dict) -> 'DbExpenseEntry':
        """Create a DbExpenseEntry instance from a database row."""
        return DbExpenseEntry(
            id=row['id'],
            created=row['created'],
            toc_queue_id=row['toc_queue_id'],
            batch_id=row['batch_id'],
            phase=row['phase'],
            cost=row['cost'],
            duration=row['duration'],
            record=json.loads(row['record'])
        )





class ExpenseTracker(Protocol):
    """Protocol for expense trackers.

    Any implementation should provide an ``add_expense`` method accepting an
    ``ExpenseEntry`` and returning the inserted id or ``None``.
    """

    def add_expense(self, entry: ExpenseEntry) -> int | None: ...


class InMemoryExpenseTracker(ExpenseTracker):
    def __init__(self):
        self.expenses: list[ExpenseEntry] = []

    def add_expense(self, entry: ExpenseEntry) -> int | None:
        """Add an expense entry to the in-memory list and return None."""
        self.expenses.append(entry)
        return None
    
    def report(self):
        if not self.expenses:
            print("No expenses recorded.")
            return

        total_cost = sum(expense.cost for expense in self.expenses) / 1_000_000 / 100 / 100
        print(f"Total cost: ${total_cost:.8f}")
        print(f"Average cost: ${total_cost / len(self.expenses):.8f} over {len(self.expenses)} entries")
        total_duration = sum(expense.duration for expense in self.expenses) / 1000
        print(f"Total duration: {total_duration:.2f} seconds")
        print(f"Average duration: {total_duration / len(self.expenses):.2f} seconds over {len(self.expenses)} entries")

        print("Phase\tCost ($)\tDuration (s)\tRecord")
        for expense in self.expenses:
            cost = expense.cost / 1_000_000 / 100 / 100
            print('\t'.join([
                expense.phase,
                f"${cost:.8f}",
                f"{expense.duration / 1000:1f}",
                json.dumps(expense.record)
            ]))


class DatabaseExpenseTracker(InMemoryExpenseTracker):
    def __init__(self):
        pass

    def add_expense(self, entry: ExpenseEntry) -> int | None:
        """Add an expense entry to the database and return the expense ID."""
        with DbContext() as (conn, cur):
            sql, params = entry.to_sql()
            cur.execute(sql, params)
            conn.commit()
            return cur.lastrowid

    @staticmethod
    def get_expenses_by_batch(batch_id: int) -> list[DbExpenseEntry]:
        """Get all expenses for a specific batch."""
        with DbContext() as (conn, cur):
            cur.execute("""
                SELECT id, created, toc_queue_id, batch_id, phase, cost, duration, record
                FROM expenses
                WHERE batch_id = ?
                ORDER BY created ASC
            """, (batch_id,))
            
            return [DbExpenseEntry.from_db_row(row) for row in cur.fetchall()]

    @staticmethod
    def get_expenses_by_toc_queue_ids(toc_queue_ids: list[int]) -> list[DbExpenseEntry]:
        """Get all expenses for a list of toc_queue item IDs."""
        if not toc_queue_ids:
            return []
        # Ensure all IDs are integers to prevent SQL injection
        placeholders = ','.join('?' for _ in toc_queue_ids)
        query = f"""
            SELECT id, created, toc_queue_id, batch_id, phase, cost, duration, record
            FROM expenses
            WHERE toc_queue_id IN ({placeholders})
            ORDER BY created ASC
        """
        with DbContext() as (_, cur):
            cur.execute(query, toc_queue_ids)
            return [DbExpenseEntry.from_db_row(row) for row in cur.fetchall()]

    @staticmethod
    def get_total_costs_by_toc_queue_ids(toc_queue_ids: list[int]) -> dict[int, int]:
        """Total cost in micropennies of each toc_queue item that has any expenses."""
        if not toc_queue_ids:
            return {}
        placeholders = ','.join('?' for _ in toc_queue_ids)
        with DbContext() as (_, cur):
            cur.execute(f"""
                SELECT toc_queue_id, SUM(cost)
                FROM expenses
                WHERE toc_queue_id IN ({placeholders})
                GROUP BY toc_queue_id
            """, toc_queue_ids)
            return dict(cur.fetchall())

    @staticmethod
    def get_expense_by_id(expense_id: int) -> DbExpenseEntry | None:
        """Get a single expense by its ID."""
        with DbContext() as (conn, cur):
            cur.execute("""
                SELECT id, created, toc_queue_id, batch_id, phase, cost, duration, record
                FROM expenses
                WHERE id = ?
            """, (expense_id,))
            
            row = cur.fetchone()
            return DbExpenseEntry.from_db_row(row) if row else None

    @staticmethod
    def get_total_cost_by_batch(batch_id: int) -> int:
        """Get the total cost for a batch in micropennies."""
        with DbContext() as (conn, cur):
            cur.execute("""
                SELECT COALESCE(SUM(cost), 0) as total_cost
                FROM expenses
                WHERE batch_id = ?
            """, (batch_id,))
            return cur.fetchone()[0]
