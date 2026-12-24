from decimal import Decimal
from typing import List
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, Wallet, Transaction, TransactionType, TransactionStatus
from app.schemas import (
    WalletCreate,
    WalletResponse,
    AmountRequest,
    TransferRequest,
    TransactionResponse,
)
from app.security import get_current_user, limiter
from app.logging_config import logger

router = APIRouter(prefix="/wallets", tags=["Wallets & Transactions"])


@router.post("", response_model=WalletResponse, status_code=status.HTTP_201_CREATED)
def create_wallet(
    payload: WalletCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    wallet = Wallet(
        user_id=current_user.id,
        currency=payload.currency.upper(),
        balance=Decimal("0.00"),
    )
    db.add(wallet)
    db.commit()
    db.refresh(wallet)
    logger.info(f"Wallet created: wallet_id={wallet.id}, user_id={current_user.id}")
    return wallet


@router.get("", response_model=List[WalletResponse])
def list_my_wallets(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return db.query(Wallet).filter(Wallet.user_id == current_user.id).all()


@router.get("/{wallet_id}", response_model=WalletResponse)
def get_wallet(
    wallet_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    wallet = (
        db.query(Wallet)
        .filter(Wallet.id == wallet_id, Wallet.user_id == current_user.id)
        .first()
    )
    if not wallet:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wallet not found",
        )
    return wallet


@router.post("/{wallet_id}/deposit", response_model=TransactionResponse)
def deposit(
    wallet_id: int,
    payload: AmountRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        wallet = (
            db.query(Wallet)
            .filter(Wallet.id == wallet_id, Wallet.user_id == current_user.id)
            .with_for_update()
            .first()
        )
        if not wallet:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Wallet not found",
            )

        wallet.balance = Decimal(wallet.balance) + payload.amount
        tx = Transaction(
            sender_wallet_id=None,
            receiver_wallet_id=wallet.id,
            amount=payload.amount,
            tx_type=TransactionType.DEPOSIT,
            status=TransactionStatus.COMPLETED,
            description=payload.description or "Wallet deposit",
        )
        db.add(tx)
        db.commit()
        db.refresh(tx)
        logger.info(f"Deposit succeeded: wallet_id={wallet.id}, amount={payload.amount}")
        return tx
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        logger.error(f"Deposit failed: wallet_id={wallet_id}, error={exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred during deposit",
        )


@router.post("/{wallet_id}/withdraw", response_model=TransactionResponse)
def withdraw(
    wallet_id: int,
    payload: AmountRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        wallet = (
            db.query(Wallet)
            .filter(Wallet.id == wallet_id, Wallet.user_id == current_user.id)
            .with_for_update()
            .first()
        )
        if not wallet:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Wallet not found",
            )

        if Decimal(wallet.balance) < payload.amount:
            logger.warning(
                f"Withdraw rejected (insufficient funds): wallet_id={wallet.id}, amount={payload.amount}"
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Insufficient balance",
            )

        wallet.balance = Decimal(wallet.balance) - payload.amount
        tx = Transaction(
            sender_wallet_id=wallet.id,
            receiver_wallet_id=None,
            amount=payload.amount,
            tx_type=TransactionType.WITHDRAW,
            status=TransactionStatus.COMPLETED,
            description=payload.description or "Wallet withdrawal",
        )
        db.add(tx)
        db.commit()
        db.refresh(tx)
        logger.info(f"Withdrawal succeeded: wallet_id={wallet.id}, amount={payload.amount}")
        return tx
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        logger.error(f"Withdrawal failed: wallet_id={wallet_id}, error={exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred during withdrawal",
        )


@router.post("/transfer", response_model=TransactionResponse)
@limiter.limit("20/minute")
def transfer(
    request: Request,
    payload: TransferRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 1. Server-side validation: cannot transfer to same wallet
    if payload.sender_wallet_id == payload.receiver_wallet_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot transfer to the same wallet",
        )

    # 2. Idempotency check BEFORE touching balances
    existing_tx = (
        db.query(Transaction)
        .filter(Transaction.idempotency_key == payload.idempotency_key)
        .first()
    )
    if existing_tx:
        logger.info(
            f"Idempotent retry hit: idempotency_key={payload.idempotency_key}, tx_id={existing_tx.id}"
        )
        return existing_tx

    # 3. Atomic transaction with row locking (ordered by ID to avoid deadlocks)
    try:
        wallet_ids = sorted([payload.sender_wallet_id, payload.receiver_wallet_id])
        locked_wallets = (
            db.query(Wallet)
            .filter(Wallet.id.in_(wallet_ids))
            .with_for_update()
            .all()
        )
        wallet_map = {w.id: w for w in locked_wallets}

        sender = wallet_map.get(payload.sender_wallet_id)
        receiver = wallet_map.get(payload.receiver_wallet_id)

        if not sender or sender.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Sender wallet not found",
            )
        if not receiver:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Receiver wallet not found",
            )

        # Re-check balance INSIDE the lock
        if Decimal(sender.balance) < payload.amount:
            logger.warning(
                f"Transfer failed (insufficient balance): wallet {sender.id} -> {receiver.id}, amount={payload.amount}"
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Insufficient balance",
            )

        sender.balance = Decimal(sender.balance) - payload.amount
        receiver.balance = Decimal(receiver.balance) + payload.amount

        tx = Transaction(
            sender_wallet_id=sender.id,
            receiver_wallet_id=receiver.id,
            amount=payload.amount,
            tx_type=TransactionType.TRANSFER,
            status=TransactionStatus.COMPLETED,
            idempotency_key=payload.idempotency_key,
            description=payload.description or "Wallet transfer",
        )
        db.add(tx)
        db.commit()
        db.refresh(tx)

        logger.info(
            f"Transfer succeeded: wallet {sender.id} -> {receiver.id}, amount={payload.amount}, key={payload.idempotency_key}"
        )
        return tx
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        logger.error(
            f"Transfer rolled back: {payload.sender_wallet_id} -> {payload.receiver_wallet_id}, error={exc}"
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred during transfer",
        )


@router.get("/{wallet_id}/transactions", response_model=List[TransactionResponse])
def wallet_transactions(
    wallet_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    wallet = (
        db.query(Wallet)
        .filter(Wallet.id == wallet_id, Wallet.user_id == current_user.id)
        .first()
    )
    if not wallet:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wallet not found",
        )
    return (
        db.query(Transaction)
        .filter(
            (Transaction.sender_wallet_id == wallet_id)
            | (Transaction.receiver_wallet_id == wallet_id)
        )
        .order_by(Transaction.created_at.desc())
        .all()
    )
