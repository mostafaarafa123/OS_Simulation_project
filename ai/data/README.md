# CLI AI dataset

`cli_dataset.csv` is the data for the CLI AI model (`ai/cli_model.py`).
To add sentences, use the last cell of `ai/train_cli_model.ipynb`.

| column | meaning |
|---|---|
| text | what the user types |
| label | the CLI command it means (ps, kill, alloc, cat, mkdir, mv, ...) |
| source | `synthetic` = sentences we made (some with typos), `nl2bash` = real sentences, `handwritten` = our test sentences |
| split | `train` or `test` (the model never trains on test rows) |

**License:** the `nl2bash` rows come from NL2Bash (Lin et al., LREC 2018,
https://github.com/TellinaTool/nl2bash). It is GPL-3.0, so keep this note if the
project is published.
