# GlobalPay Wallet API

Complete FastAPI backend project for the **GlobalPay Digital Wallet** (Task 1 + Task 2: Auth, Wallets, Atomic Transfers, Idempotency, Security Hardening, Logging, Tests, and Docker).

## Quick Start (Local)

1. **Create & activate virtual environment**
   ```bash
   python -m venv venv
   # Windows:
   venv\Scripts\activate
   # Mac/Linux:
   source venv/bin/activate
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Seed demo users (optional)**
   ```bash
   python seed.py
   ```
   - `alice@globalpay.com` / `password123` (USD Wallet: $1,000.00)
   - `bob@globalpay.com` / `password123` (USD Wallet: $250.00)

4. **Run the API server**
   ```bash
   uvicorn app.main:app --reload
   ```
   Open interactive Swagger docs at: **http://127.0.0.1:8000/docs**

## Run Tests
```bash
pytest -v
```

## Run with Docker & PostgreSQL
```bash
docker-compose up --build
```
