---
name: daily-briefing
description: Morning briefing. Yesterday's and this week's sales against last week, plus new bad reviews, in a few short lines.
tools: get_reviews
---
1. Call compare_sales with period "yesterday".
2. Call compare_sales with period "this_week".
3. Call get_reviews with days=2 and max_rating=3.
4. Write the briefing in at most 6 short lines: yesterday's sales and the change vs the same day last week, this week so far and the change vs the same days last week, then each review rated 3 stars or lower (guest first name, rating, the main complaint in a few words).
5. Use only numbers from the tools. If a tool says data is unavailable, say so on that line. If there are no bad reviews, say so.
6. End with one suggested next step, such as "Ask me to handle the bad reviews and I'll draft replies."
