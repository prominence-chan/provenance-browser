"""Odysseys (arXiv 2604.24964): a seeded read-only subset on the live web, judged with the benchmark's own judge prompt.
See bench/public_hard.py for the sources, the subset rule and how the judge is adapted."""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from public_hard import make_suite  # noqa: E402

globals().update(make_suite("odysseys", "odysseys"))
