from pathlib import Path
from common import run, clean, one_of

from decimal import Decimal, InvalidOperation
fields = ("id", "title", "kind", "cents")
schema = "CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY, title TEXT NOT NULL, kind TEXT NOT NULL, cents INTEGER NOT NULL)"
def create(d):
    try:
        amount = Decimal(clean(d, "amount", 20).replace(",", "."))
        if not amount.is_finite() or not 0 < amount <= 1_000_000 or amount * 100 != (amount * 100).to_integral_value():
            raise ValueError("Укажи положительную сумму до миллиона с точностью до копейки")
    except InvalidOperation as exc:
        raise ValueError("Некорректная сумма") from exc
    return clean(d, "title"), one_of(d, "kind", ("income", "expense")), int(amount * 100)
def present(rows):
    balance = sum(x["cents"] if x["kind"] == "income" else -x["cents"] for x in rows)
    return {"items": [{**x, "cents": str(Decimal(x["cents"]) / 100) + " ₽"} for x in rows], "summary": f"Баланс: {Decimal(balance)/100:.2f} ₽"}

if __name__ == "__main__":
    run(schema, fields, create, present, Path(__file__).with_name("index.html"))
