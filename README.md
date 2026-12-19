# Wordle Solver

A Wordle game and solver in a single Python script. You can play Wordle in
the terminal, get guess suggestions for a real game, watch the solver crack a
word, or benchmark how well it does.

## Requirements

- Python 3.8 or newer
- No extra packages needed

## Files

| File                     | Purpose                                         |
| ------------------------ | ----------------------------------------------- |
| `wordle.py`              | The program                                     |
| `valid-wordle-words.txt` | Every word accepted as a guess                  |
| `wordle-answers.txt`     | Words that can be the answer (the original Wordle list) |
| `slate-helper.html`      | Standalone web page that suggests a second guess after SLATE |

Keep the two word lists in the same folder as `wordle.py`.

## Quick start

Clone or download this repository, then run this from its folder:

```sh
python wordle.py
```

With no arguments, you pick a mode from a numbered menu in the terminal.

You can also go straight to a mode:

```sh
python wordle.py play              # play against the computer
python wordle.py solve             # get suggestions for a real Wordle game
python wordle.py auto crane        # watch the solver solve "crane"
python wordle.py bench --limit 100 # test the solver on 100 answers
```

## Modes

### `play`

The computer picks a secret word and you get 6 guesses. Type a word and press
Enter. Each guess is shown with colored tiles:

- **Green**: right letter, right spot
- **Yellow**: the letter is in the word, but in a different spot
- **Gray**: the letter isn't in the word

Guesses must be in `valid-wordle-words.txt`.

### `solve`

Use this alongside a real Wordle game. Each turn:

1. The solver suggests a word and shows how many possible answers are left.
2. Type the word you actually played, or press Enter if you used the suggestion.
3. Type the feedback the game gave you as 5 characters:
   - `G` = green
   - `Y` = yellow
   - `.` = gray

   For example, if the first and fourth letters were green, the third was
   yellow and the rest were gray, enter `G.YG.`.

Once 10 or fewer answers are left, they're listed. Enter `q` at the feedback
prompt to quit.

### `auto <word>`

The solver plays against a word you choose and prints each guess with its
colored feedback:

```sh
python wordle.py auto crane
```

### `bench`

Runs the solver against many answers and prints how many guesses each took,
the average, and how many games needed more than 6 guesses.

```sh
python wordle.py bench             # every answer in wordle-answers.txt
python wordle.py bench --limit 50  # a sample of 50 answers
```

The sample is the same every run, so you can compare results after making
changes.

Results for all 2,315 answers with the default opening guess, `slate`:

| Guesses | 1 | 2   | 3    | 4   | 5   | 6  | 7 | 8 |
| ------- | - | --- | ---- | --- | --- | -- | - | - |
| Answers | 1 | 146 | 1034 | 942 | 155 | 30 | 5 | 2 |

The average is 3.529 guesses. The solver finds 2,308 of the 2,315 answers
(99.7%) within 6 guesses.

## Options

| Option           | Description                                                    |
| ---------------- | -------------------------------------------------------------- |
| `--first WORD`   | Opening guess for the solver (default: `slate`)                |
| `--limit N`      | `bench` only: test N answers instead of all of them            |
| `--words FILE`   | Use a different list of allowed guesses                        |
| `--answers FILE` | Use a different list of possible answers                       |

Word list files have one 5-letter word per line. Other lines are ignored.

Examples:

```sh
python wordle.py solve --first crane
python wordle.py bench --first trace --limit 200
```

## How the solver works

The solver keeps a list of every answer that still fits the feedback so far.
For each guess, it picks the word from that list whose feedback would split
the remaining answers into the most even groups. On average, that rules out
the most answers per guess. When the list is large, it only checks a
shortlist of words with common letters, to keep each guess fast.

If your feedback rules out every word in the answer list (for example, an
answer that was added to Wordle later), the solver switches to searching the
full list of valid words.

## SLATE helper page

Open `slate-helper.html` in a browser if you always start with SLATE. Tap the
tiles to match the colors Wordle gave you, and the page suggests your next
guess. It doesn't need Python or the word lists.

## Tests

```sh
python -m unittest
```

## License

[MIT](LICENSE)

## Disclaimer

This is an unofficial fan project. It isn't affiliated with or endorsed by
The New York Times, which owns Wordle.
