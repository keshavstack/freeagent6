"""Example: budget-alert warnings (same logic as `freeagent6 usage`).

    PYTHONPATH=. python3 examples/budget_alert.py

Shows the three warning levels. At the $0 default budget, any recorded
paid spend warns; with a positive budget you are warned at 80% and
100%, or at your own --alert-usd / budget_alert_usd threshold.
"""
from freeagent6.router import budget_alert


def main() -> None:
    cases = [
        ("$0 budget, no spend", budget_alert(0.0, 0.0)),
        ("$0 budget, $0.25 recorded", budget_alert(0.25, 0.0)),
        ("$5 budget, $4.20 spent", budget_alert(4.20, 5.0)),
        ("$5 budget, alert at $1, $1.30 spent",
         budget_alert(1.30, 5.0, alert_usd=1.0)),
    ]
    for label, alert in cases:
        print(f"{label}: {alert['message'] if alert else 'no warning'}")


if __name__ == "__main__":
    main()
