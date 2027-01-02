"""Reproduce a small but realistic invoice lifecycle source (no external dependencies)."""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
FIELDS="billing_id account_id invoice_id payment_id created_date invoice_date due_date paid_date settlement_date ledger_date amount processor_fee currency status is_test is_disputed payment_method".split()

def records():
    rng=random.Random(202501)
    for i in range(720):
        month=i//60+1
        invoice=date(2025,month,rng.randint(1,28))
        created=invoice-timedelta(days=rng.randint(0,3))
        due=invoice+timedelta(days=30)
        status=rng.choices(["paid","succeeded","failed","pending","void"],[55,25,8,9,3])[0]
        method=rng.choice(["card","ach","bank_transfer"])
        amount=rng.choice([49,99,199,299,499,799,1299])*rng.randint(1,4)
        currency=rng.choices(["USD","EUR"],[85,15])[0]
        success=status in ("paid","succeeded")
        paid=invoice+timedelta(days=rng.randint(0,35)) if success else None
        settlement=paid+timedelta(days=rng.randint(1,5)) if paid else None
        ledger=settlement+timedelta(days=rng.randint(0,7)) if settlement else None
        fee=(amount*3+99)//100 if success and method=="card" else (2 if success else 0)
        yield dict(zip(FIELDS,[f"bill_{i+1:04}",f"account_{1+i%120:03}",f"inv_{i+1:04}",
             f"pay_{i+1:04}" if success else "",created,invoice,due,paid,settlement,ledger,
             amount,fee,currency,status,str(rng.random()<.035).lower(),
             str(success and rng.random()<.06).lower(),method]))

def render(path):
    with path.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=FIELDS,lineterminator="\n")
        w.writeheader()
        w.writerows(records())

if __name__=="__main__":
    render(ROOT/"seeds/billing_lifecycle.csv")
