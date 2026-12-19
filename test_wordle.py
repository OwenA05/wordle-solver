import subprocess
import sys
import unittest
from pathlib import Path

import wordle

SCRIPT = Path(wordle.__file__)


def run_cli(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args],
                          capture_output=True, text=True, timeout=60)


class ScoreTest(unittest.TestCase):
    def test_feedback(self):
        self.assertEqual(wordle.score_guess("crane", "crane"), "GGGGG")
        self.assertEqual(wordle.score_guess("slate", "crane"), "..G.G")

    def test_duplicate_letters(self):
        self.assertEqual(wordle.score_guess("speed", "abide"), "..Y.Y")


class SolverTest(unittest.TestCase):
    def test_solves_word(self):
        allowed, candidates, _ = wordle.load_word_lists(None, None)
        guesses = wordle.solve_word("crane", candidates, "slate", allowed)
        self.assertEqual(guesses[-1], "crane")

    def test_falls_back_when_answer_is_not_listed(self):
        guesses = wordle.solve_word("crane", ["slate", "round"], "slate", ["crane", "round"])
        self.assertEqual(guesses, ["slate", "crane"])


class CommandLineTest(unittest.TestCase):
    def assert_rejected(self, message, *args):
        result = run_cli(*args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_limit_must_be_positive(self):
        for limit in ("0", "-3"):
            with self.subTest(limit=limit):
                self.assert_rejected("--limit must be at least 1", "bench", "--limit", limit)

    def test_first_must_be_five_letters(self):
        for first in ("abc", "ab1de"):
            with self.subTest(first=first):
                self.assert_rejected("--first must be", "auto", "crane", "--first", first)

    def test_missing_answer_file(self):
        self.assert_rejected("Answer file not found", "auto", "crane", "--answers", "nope.txt")

    def test_valid_options(self):
        result = run_cli("bench", "--limit", "2", "--first", "CRANE")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Answers tested: 2", result.stdout)


if __name__ == "__main__":
    unittest.main()
