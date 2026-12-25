"""Schedule with python -m scripts.reconcile. Nonzero exit requires review."""

from app.modules.ledger.application.reconcile import reconcile

if __name__ == "__main__":
    run = reconcile()
    print(
        f"{run.run_id} accounts={run.accounts_checked} postings={run.postings_checked} issues={run.issue_count}"
    )
    raise SystemExit(1 if run.issue_count else 0)
