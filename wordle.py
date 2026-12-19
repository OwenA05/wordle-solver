"""Wordle: feedback scoring, an entropy-based solver, and a small CLI.

Usage:
    python wordle.py play              # play against the computer
    python wordle.py solve             # solver suggests guesses; you enter feedback
    python wordle.py auto <word>       # watch the solver solve a given word
    python wordle.py bench [--limit N] # run the solver over the answer pool

Feedback strings use: G = green (right spot), Y = yellow (wrong spot), . = gray.
Guesses are checked against valid-wordle-words.txt next to this script; pass
--words FILE to use another list (one 5-letter word per line). The solver
assumes the answer is in wordle-answers.txt (the original Wordle answer list)
and only searches every valid word if no listed answer fits; pass
--answers FILE to use another answer list.
"""

import argparse
import heapq
import math
import random
import sys
from collections import Counter
from pathlib import Path

WORD_LENGTH = 5
MAX_GUESSES = 6

VALID_WORDS_PATH = Path(__file__).with_name("valid-wordle-words.txt")
ANSWERS_PATH = Path(__file__).with_name("wordle-answers.txt")

# Max score_guess() calls per guess decision (~1.25us each).
MAX_SCORE_CALLS = 1_000_000
MIN_SHORTLIST_SIZE = 100

BUILTIN_WORDS = """
about above abuse actor acute admit adopt adult after again agent agree ahead
alarm album alert alike alive allow alone along alter among anger angle angry
apart apple apply arena argue arise array aside asset audio audit avoid award
aware badly baker basic beach began begin being below bench birth black blade
blame blank blind block blood board boost booth bound brain brand bread break
breed brief bring broad broke brown build built buyer cable carry catch cause
chain chair chart chase cheap check chest chief child china chose civil claim
class clean clear click clock close coach coast could count court cover craft
crash cream crime cross crowd crown curve cycle daily dance dated dealt death
debut delay depth doing doubt dozen draft drama drawn dream dress drink drive
drove dying eager early earth eight elite empty enemy enjoy enter entry equal
error event every exact exist extra faith false fault fiber field fifth fifty
fight final first fixed flash fleet floor fluid focus force forth forty forum
found frame frank fraud fresh front fruit fully funny giant given glass globe
going grace grade grand grant grass great green gross group grown guard guess
guest guide happy heart heavy hence horse hotel house human ideal image index
inner input issue joint judge known label large laser later laugh layer learn
lease least leave legal level light limit local logic loose lower lucky lunch
major maker march match maybe mayor meant media metal might minor minus mixed
model money month moral motor mount mouse mouth movie music needs never newly
night noise north noted novel nurse occur ocean offer often order other ought
paint panel paper party peace phase phone photo piece pilot pitch place plain
plane plant plate point pound power press price pride prime print prior prize
proof proud prove queen quick quiet quite radio raise range rapid ratio reach
ready refer right rival river robot rough round route royal rural scale scene
scope score sense serve seven shall shape share sharp sheet shelf shell shift
shirt shock shoot short shown sight since sixth sixty skill sleep slide small
smart smile smith smoke solid solve sorry sound south space spare speak speed
spend spent split spoke sport staff stage stake stand start state steam steel
stick still stock stone stood store storm story strip stuck study stuff style
sugar suite super sweet table taken taste taxes teach teeth thank theft their
theme there these thick thing think third those three threw throw tight times
tired title today topic total touch tough tower track trade train treat trend
trial tried tries truck truly trust truth twice under undue union unity until
upper upset urban usage usual valid value video virus visit vital voice waste
watch water wheel where which while white whole whose woman women world worry
worse worst worth would wound write wrong wrote yield young youth
""".split()


def score_guess(guess: str, answer: str) -> str:
    """Return the Wordle feedback pattern for `guess` against `answer`.

    Greens are assigned first; yellows are then handed out only while unmatched
    copies of that letter remain in the answer, so duplicates behave like the
    real game (e.g. guess "speed" vs answer "abide" -> "..Y.Y").
    """
    result = ["."] * WORD_LENGTH
    remaining = Counter()

    for i, (guess_letter, answer_letter) in enumerate(zip(guess, answer)):
        if guess_letter == answer_letter:
            result[i] = "G"
        else:
            remaining[answer_letter] += 1

    for i, letter in enumerate(guess):
        if result[i] == "." and remaining[letter] > 0:
            result[i] = "Y"
            remaining[letter] -= 1

    return "".join(result)


def filter_candidates(candidates, guess, pattern):
    """Keep only words that would have produced `pattern` for `guess`."""
    return [word for word in candidates if score_guess(guess, word) == pattern]


def calculate_entropy(guess, candidates):
    """Expected information (bits) gained by guessing `guess`."""
    pattern_counts = Counter(score_guess(guess, word) for word in candidates)
    total = len(candidates)
    return -sum((count / total) * math.log2(count / total)
                for count in pattern_counts.values())


def shortlist_candidates(candidates, size):
    """Return the `size` candidates most likely to be informative guesses.

    Words are ranked by how many candidates share their letters (overall and
    in the same position), a cheap stand-in for entropy.
    """
    letter_counts, position_counts = Counter(), Counter()
    for word in candidates:
        letter_counts.update(set(word))
        position_counts.update(enumerate(word))

    def letter_frequency_score(word):
        return (sum(letter_counts[letter] for letter in set(word))
                + sum(position_counts[position] for position in enumerate(word)))

    return sorted(heapq.nlargest(size, candidates, key=letter_frequency_score))


def select_best_guess(candidates):
    """Pick the remaining candidate that maximizes expected information.

    Only words that could still be the answer are considered, so every guess
    can win outright. The chosen word splits the other candidates into the
    most even feedback groups, eliminating the most of them on average.
    Scoring every candidate against every other is too slow for large lists,
    so beyond MAX_SCORE_CALLS score_guess() calls only a heuristic shortlist is evaluated.
    """
    if len(candidates) <= 2:
        return candidates[0]
    pool = candidates
    if len(candidates) ** 2 > MAX_SCORE_CALLS:
        shortlist_size = max(MIN_SHORTLIST_SIZE, MAX_SCORE_CALLS // len(candidates))
        pool = shortlist_candidates(candidates, shortlist_size)
    return max(pool, key=lambda guess: calculate_entropy(guess, candidates))


class Solver:
    """Tracks the possible answers and suggests guesses from them.

    If the feedback rules out every word in `candidates` (say, an answer added
    to the game after the list was made), the solver falls back to `fallback`,
    filtered by every guess so far.
    """

    def __init__(self, candidates, first_guess, fallback=()):
        self.candidates = list(candidates)
        self.fallback = list(fallback)
        self.first_guess = first_guess
        self.history = []

    def suggest(self):
        if not self.history:
            return self.first_guess
        return select_best_guess(self.candidates)

    def update(self, guess, pattern):
        self.history.append((guess, pattern))
        self.candidates = filter_candidates(self.candidates, guess, pattern)
        if not self.candidates and self.fallback:
            self.candidates, self.fallback = self.fallback, []
            for past_guess, past_pattern in self.history:
                self.candidates = filter_candidates(
                    self.candidates, past_guess, past_pattern)


def read_words(path):
    with open(path) as file:
        words = {line.strip().lower() for line in file}
    return sorted(word for word in words if len(word) == WORD_LENGTH and word.isalpha())


def load_word_lists(words_path, answers_path):
    """Return (allowed guesses, solver candidates, answer pool for games).

    Allowed guesses come from the word file (valid-wordle-words.txt by
    default) and answers from the answers file (wordle-answers.txt by
    default). Without an answers file the solver must assume any valid word
    could be the answer, while games draw secrets from the common built-in
    words so they stay fair.
    """
    path = Path(words_path) if words_path else VALID_WORDS_PATH
    if path.exists():
        allowed = read_words(path)
    elif words_path:
        sys.exit(f"Word file not found: {path}")
    else:
        print(f"{VALID_WORDS_PATH.name} not found; using built-in words.", file=sys.stderr)
        allowed = sorted(set(BUILTIN_WORDS))
    allowed_set = set(allowed)

    if answers_path and not Path(answers_path).exists():
        sys.exit(f"Answer file not found: {answers_path}")
    if answers_path or ANSWERS_PATH.exists():
        answers = read_words(answers_path or ANSWERS_PATH)
        candidates = answers
    else:
        answers = sorted(word for word in set(BUILTIN_WORDS) if word in allowed_set)
        candidates = allowed
    allowed = sorted(allowed_set.union(answers))
    return allowed, candidates, answers


def format_feedback(guess, pattern):
    colors = {"G": "\033[42;30m", "Y": "\033[43;30m", ".": "\033[100;37m"}
    return "".join(f"{colors[mark]} {letter.upper()} \033[0m"
                   for letter, mark in zip(guess, pattern))


def solve_word(answer, candidates, first_guess, fallback=()):
    """Return the list of guesses the solver makes to find `answer`."""
    solver = Solver(candidates, first_guess, fallback)
    guesses = []
    while True:
        guess = solver.suggest()
        guesses.append(guess)
        pattern = score_guess(guess, answer)
        if pattern == "G" * WORD_LENGTH:
            return guesses
        solver.update(guess, pattern)


def run_play(allowed, answers):
    answer = random.choice(answers)
    valid = set(allowed)
    print(f"Guess the {WORD_LENGTH}-letter word. You have {MAX_GUESSES} tries.")
    for turn in range(1, MAX_GUESSES + 1):
        while True:
            guess = input(f"[{turn}/{MAX_GUESSES}] > ").strip().lower()
            if guess in valid:
                break
            print("Not in word list.")
        pattern = score_guess(guess, answer)
        print(format_feedback(guess, pattern))
        if pattern == "G" * WORD_LENGTH:
            print(f"Solved in {turn}!")
            return
    print(f"Out of guesses. The word was {answer.upper()}.")


def run_solve(allowed, candidates, first_guess):
    solver = Solver(candidates, first_guess, fallback=allowed)
    valid = set(allowed)
    print("Enter feedback as 5 chars: G=green, Y=yellow, .=gray (or 'q' to quit).")
    for turn in range(1, MAX_GUESSES + 1):
        guess = solver.suggest()
        print(f"\nGuess {turn}: {guess.upper()}  ({len(solver.candidates)} candidates left)")
        while True:
            typed = input("Word you played (enter = suggestion): ").strip().lower()
            if not typed or typed in valid:
                break
            print("Not in word list.")
        guess = typed or guess
        while True:
            pattern = input("Feedback: ").strip().upper()
            if pattern == "Q" or (len(pattern) == WORD_LENGTH and set(pattern) <= set("GY.")):
                break
            print(f"Use {WORD_LENGTH} characters of G, Y and '.'")
        if pattern == "Q":
            return
        if pattern == "G" * WORD_LENGTH:
            print("Solved!")
            return
        solver.update(guess, pattern)
        if not solver.candidates:
            print("No words match that feedback - check your input or word list.")
            return
        if len(solver.candidates) <= 10:
            print("Remaining:", ", ".join(solver.candidates))


def run_auto(allowed, candidates, answer, first_guess):
    for guess in solve_word(answer, candidates, first_guess, fallback=allowed):
        print(format_feedback(guess, score_guess(guess, answer)))


def run_benchmark(candidates, answers, first_guess, limit):
    if limit and limit < len(answers):
        answers = random.Random(0).sample(answers, limit)
    print(f"Opening guess: {first_guess.upper()}   Answers tested: {len(answers)}")
    games_by_guess_count = Counter(
        len(solve_word(answer, candidates, first_guess)) for answer in answers)
    total_games = sum(games_by_guess_count.values())
    for guess_count, games in sorted(games_by_guess_count.items()):
        print(f"{guess_count} guesses: {games:4d}  {'#' * (60 * games // total_games)}")
    average = sum(guess_count * games
                  for guess_count, games in games_by_guess_count.items()) / total_games
    failures = sum(games for guess_count, games in games_by_guess_count.items()
                   if guess_count > MAX_GUESSES)
    print(f"Average: {average:.3f}   Failures (>{MAX_GUESSES}): {failures}/{total_games}")


MODE_DESCRIPTIONS = {
    "play": "Guess a hidden word yourself",
    "solve": "Get suggestions for a real Wordle game",
    "auto": "Watch the solver crack a word",
    "bench": "Measure the solver over many answers",
}
DEFAULT_BENCH_LIMIT = 50


def parse_limit(text):
    """Return a positive int, or None for 'all'/blank; raise ValueError otherwise."""
    if text.strip().lower() in ("", "all"):
        return None
    limit = int(text)
    if limit < 1:
        raise ValueError(limit)
    return limit


def prompt_for_mode(candidates):
    """Ask for a mode in the terminal; return {'mode', 'answer', 'limit'} or None."""
    candidate_set = set(candidates)
    modes = list(MODE_DESCRIPTIONS)
    for i, mode in enumerate(modes, start=1):
        print(f"  {i}. {mode:<6} {MODE_DESCRIPTIONS[mode]}")
    while True:
        picked = input("Choose a mode (1-4, q to quit): ").strip().lower()
        if picked == "q":
            return None
        if picked in modes or (picked.isdigit() and 1 <= int(picked) <= len(modes)):
            mode = picked if picked in modes else modes[int(picked) - 1]
            break
        print(f"Enter 1-{len(modes)}, a mode name, or q.")
    choice = {"mode": mode}
    if mode == "auto":
        while (word := input("Word to solve: ").strip().lower()) not in candidate_set:
            print("Not in word list.")
        choice["answer"] = word
    elif mode == "bench":
        while True:
            try:
                choice["limit"] = parse_limit(
                    input(f"Answers to test (number or 'all') [{DEFAULT_BENCH_LIMIT}]: ")
                    or str(DEFAULT_BENCH_LIMIT))
                break
            except ValueError:
                print("Enter a positive number or 'all'.")
    return choice


def main():
    parser = argparse.ArgumentParser(description="Wordle game and solver")
    parser.add_argument("mode", nargs="?", choices=list(MODE_DESCRIPTIONS),
                        help="omit to pick a mode from a menu")
    parser.add_argument("answer", nargs="?", help="answer word for 'auto' mode")
    parser.add_argument("--words", help=f"allowed-guess file (default: {VALID_WORDS_PATH.name})")
    parser.add_argument("--answers", help="possible-answer file; narrows the solver's search")
    parser.add_argument("--first", default="slate", type=str.lower,
                        help="opening guess (default: slate)")
    parser.add_argument("--limit", type=int, help="bench: test only this many answers")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be at least 1")
    if len(args.first) != WORD_LENGTH or not args.first.isalpha():
        parser.error(f"--first must be a {WORD_LENGTH}-letter word")

    allowed, candidates, answers = load_word_lists(args.words, args.answers)
    if args.mode is None:
        choice = prompt_for_mode(allowed)
        if choice is None:
            return
        args.mode = choice["mode"]
        args.answer = choice.get("answer", args.answer)
        args.limit = choice.get("limit", args.limit)

    if args.mode == "play":
        run_play(allowed, answers)
    elif args.mode == "solve":
        run_solve(allowed, candidates, args.first)
    elif args.mode == "auto":
        answer = (args.answer or "").lower()
        if len(answer) != WORD_LENGTH:
            sys.exit(f"auto mode needs a {WORD_LENGTH}-letter answer")
        if answer not in allowed:
            sys.exit(f"{answer!r} is not in the word list")
        run_auto(allowed, candidates, answer, args.first)
    else:
        run_benchmark(candidates, answers, args.first, args.limit)


if __name__ == "__main__":
    main()
