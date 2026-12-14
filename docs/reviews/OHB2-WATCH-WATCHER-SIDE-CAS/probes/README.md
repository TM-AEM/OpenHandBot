# Review probes (base 2612789)

Fake clients and temporary SQLite only; no network. These print observed
behavior; they are not pass/fail tests. Run from the repository root:

    P=docs/reviews/OHB2-WATCH-WATCHER-SIDE-CAS/probes
    PYTHONPATH=.:$P python $P/adversarial.py   # scenarios 1-14, E1-E5
    PYTHONPATH=.:$P python $P/e2_real.py       # WR-01 through the real outbox path
    PYTHONPATH=.:$P python $P/authz.py         # authorization probes
    python $P/mutate.py                        # test-suite mutation checks (slow)
