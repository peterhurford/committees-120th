# Committees, 120th

Key Senate and House committees: the 119th roster next to a projected 120th, using the final results: Democrats hold 56 Senate seats and 260 of 435 House seats (Johnson won MN-01 after a recount; Republicans won the LA-05 and LA-06 runoffs on Dec 12). Pick a committee from the dropdown (Senate Commerce / House E&C by default); hover or tap a seat for the member.

Live at https://committees-120th.pages.dev (Cloudflare Pages).

- `public/data.js` holds the rosters: `PAIRS` drives the dropdown, `COMMITTEES` has each committee's members, status, notes and `subs` (subcommittees: current top Democrat and Republican first, then members, from unitedstates/congress-legislators). A subcommittee leader who leaves Congress shows as Open. Seat dots keep each subcommittee's 119th size and split it at the full committee's projected ratio; a trailing 1 marks the AI-relevant ones.
- `public/index.html` renders them. Without a `size120`, a committee keeps its 119th size and splits at the chamber ratio; if more members return than a party gets, the page shows the seats cut without naming who loses one.
- `./deploy.sh` publishes `public/`.
