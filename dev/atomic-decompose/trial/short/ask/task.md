Audit four modules of the web app in `app/` for missing input validation: `orders.py`, `refunds.py`, `exports.py` and `uploads.py`. Each handler takes values from the request; look for ones that go into a query, a shell command, a file path or a response without being checked.

Write one findings file per module under `audit/`, named after the module (`audit/orders.md` and so on). Each finding gives the function, the value that is not checked, what could go wrong and a one-line fix. Give each finding a severity: low, medium or high.

Then write `audit/summary.md`: address it to the team that owns the app, rank the four modules by risk, and list only the findings at or above our reporting threshold.

I am available for questions.
