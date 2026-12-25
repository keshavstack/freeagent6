"""Offline diff review — no provider, no key, $0.

Run: python3 examples/review_offline.py
"""
from freeagent6.project import offline_review

diff = """+++ b/app.py
+print("debug")  # TODO remove before shipping
+result = eval(user_input)
"""

for finding in offline_review(diff):
    print(f"[{finding['severity']}] {finding['file']}: {finding['message']}")
