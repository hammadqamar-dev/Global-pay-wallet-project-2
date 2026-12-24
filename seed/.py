from decimal import Decimal
from app.database import SessionLocal, Base, engine
from app.models import User, Wallet
from app.security import hash_password

Base.metadata.create_all(bind=engine)

def seed():
    db = SessionLocal()
    try:
        if not db.query(User).filter(User.email == "alice@globalpay.com").first():
            alice = User(
                email="alice@globalpay.com",
                full_name="Alice Khan",
                hashed_password=hash_password("password123"),
            )
            db.add(alice)
            db.flush()
            db.add(Wallet(user_id=alice.id, currency="USD", balance=Decimal("1000.00")))

        if not db.query(User).filter(User.email == "bob@globalpay.com").first():
            bob = User(
                email="bob@globalpay.com",
                full_name="Bob Ahmed",
                hashed_password=hash_password("password123"),
            )
            db.add(bob)
            db.flush()
            db.add(Wallet(user_id=bob.id, currency="USD", balance=Decimal("250.00")))

        db.commit()
        print("Seed completed! Demo users:")
        print("  - alice@globalpay.com / password123 (Balance: $1000.00)")
        print("  - bob@globalpay.com   / password123 (Balance: $250.00)")
    finally:
        db.close()

if __name__ == "__main__":
    seed()
