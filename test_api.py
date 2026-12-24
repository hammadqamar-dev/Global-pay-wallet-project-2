import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.database import Base, get_db

TEST_DATABASE_URL = "sqlite:///./test_globalpay.db"
engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


client = TestClient(app)


def signup_and_login(email: str, name: str, password: str = "secret123"):
    r = client.post(
        "/auth/signup",
        json={"email": email, "full_name": name, "password": password},
    )
    assert r.status_code == 201
    login = client.post(
        "/auth/login",
        data={"username": email, "password": password},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    wallets = client.get("/wallets", headers=headers).json()
    return headers, wallets[0]["id"]


def test_full_wallet_flow_and_idempotency():
    alice_headers, alice_wallet = signup_and_login("alice@test.com", "Alice")
    bob_headers, bob_wallet = signup_and_login("bob@test.com", "Bob")

    # Deposit $200 into Alice's wallet
    dep = client.post(
        f"/wallets/{alice_wallet}/deposit",
        json={"amount": 200},
        headers=alice_headers,
    )
    assert dep.status_code == 200

    # Transfer $50 with idempotency key
    transfer_payload = {
        "sender_wallet_id": alice_wallet,
        "receiver_wallet_id": bob_wallet,
        "amount": 50,
        "idempotency_key": "unique-key-1234",
    }
    t1 = client.post("/wallets/transfer", json=transfer_payload, headers=alice_headers)
    assert t1.status_code == 200

    # Retry with the SAME idempotency key -> must NOT debit twice
    t2 = client.post("/wallets/transfer", json=transfer_payload, headers=alice_headers)
    assert t2.status_code == 200
    assert t1.json()["id"] == t2.json()["id"]

    # Check balances
    alice_bal = float(client.get(f"/wallets/{alice_wallet}", headers=alice_headers).json()["balance"])
    bob_bal = float(client.get(f"/wallets/{bob_wallet}", headers=bob_headers).json()["balance"])
    assert alice_bal == 150.0
    assert bob_bal == 50.0


def test_insufficient_balance_and_edge_cases():
    alice_headers, alice_wallet = signup_and_login("alice2@test.com", "Alice Two")
    bob_headers, bob_wallet = signup_and_login("bob2@test.com", "Bob Two")

    # Withdraw with zero balance
    w = client.post(
        f"/wallets/{alice_wallet}/withdraw",
        json={"amount": 10},
        headers=alice_headers,
    )
    assert w.status_code == 400

    # Negative amount -> 422
    neg = client.post(
        f"/wallets/{alice_wallet}/deposit",
        json={"amount": -50},
        headers=alice_headers,
    )
    assert neg.status_code == 422

    # Transfer to self -> 400
    self_tx = client.post(
        "/wallets/transfer",
        json={
            "sender_wallet_id": alice_wallet,
            "receiver_wallet_id": alice_wallet,
            "amount": 10,
            "idempotency_key": "self-tx-001",
        },
        headers=alice_headers,
    )
    assert self_tx.status_code == 400

    # Unauthorized request -> 401
    unauth = client.get("/wallets")
    assert unauth.status_code == 401
