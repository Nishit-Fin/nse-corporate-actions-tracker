"""One command to rebuild everything: python src/run_all.py

1. read and classify the NSE file
2. build simulated client books around those events
3. work out entitlements, elections and credit breaks, then write the report
"""
import make_sample_books
import parse_events
import run_tracker

if __name__ == "__main__":
    parse_events.main()
    make_sample_books.main()
    run_tracker.main()
