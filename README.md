# Foxhole Stats

Foxhole Stats reads the 15 rows of a Foxhole activity log from screenshots and generates top-10 leaderboards. You can work with local files, collect submissions from Discord, or rebuild reports from a private Google spreadsheet. The app runs on the operator's computer and needs no server.

## Quick start

Install Python 3.12 or later and [uv](https://docs.astral.sh/uv/). Run these commands from the repository root.

```sh
uv sync --locked
uv run python -m foxhole_stats
```

The desktop app requires Tkinter. On Linux, if `/usr/bin/python3` is Python 3.12 or later with Tk support, run `./gui.sh` to use the system font renderer and a separate environment in `.venv-gui`.

To try recognition without Discord or Google credentials, supply one or more of your own screenshots. The repository excludes screenshots from Git.

```sh
uv run python -m foxhole_stats --review --scores data/screenshot.png
```

Use a full screenshot or crop the activity log panel with its edges visible. Labels can be in different languages as long as the row order and number format match.

## Desktop workflow

The interface is in Russian. The desktop app uses Able (Live-1).

1. Enter the war number. Open **Load data** (`Загрузить данные`) and choose Discord, Google Sheets, or local screenshots.
2. For Discord, enter the bot token. Leave the dates blank to use channel announcements. To save results to Google Sheets, enable sync and confirm the upload after review.
3. For each uncertain value, check the screenshot, player, category, and reason. Enter the correct number and press Enter. Clear **Fit screenshot** (`Вписать снимок`) to scroll through the original image.
4. Optionally select a background, then choose **Save PNG** (`Сохранить PNG…`) to export a 1920 × 1080 summary.

Run `./gui.sh --war 142` or `uv run python -m foxhole_stats.collect --war 142 --gui` to open the Discord collection form directly. The desktop app automatically prompts for review.

## Collect submissions from Discord

### Set up a bot

Each operator should create a separate bot and enable **Message Content Intent**. Ask a server administrator to grant **View Channel** and **Read Message History** in the collection channel. The app reads channel `940355471439720499`. Enter the token when prompted and keep it private. See the [Discord quick start](https://docs.discord.com/developers/quick-start/getting-started) and [message documentation](https://docs.discord.com/developers/resources/message).

To inspect the bot's roles and effective permissions, run the following command. The token prompt hides your input.

```sh
uv run python -m foxhole_stats.discord_permissions
```

If Discord denies access, the command lists the bot's servers and checks permissions on each. Pass `--channel ID` to diagnose a different text channel. This option only affects the diagnostic command.

The CLI defaults to Able. Pass `--shard 1`, `--shard 2`, or `--shard 3` to override the default for one run. To set a local default, create `secrets/discord.toml`.

```toml
shard = 1
```

### Choose the collection window

Preview the latest submissions and review uncertain values. This command leaves Google Sheets unchanged.

```sh
uv run python -m foxhole_stats.collect --war 142 --review
```

The collector finds the latest opening announcement, `Статистика открыта` (“Statistics open”), and stops at the first subsequent `Статистика закрыта` (“Statistics closed”). If the window is still open, collection ends at the start of the run. The parser ignores role mentions, capitalization, extra whitespace, and common trailing punctuation. It skips bot messages and announcements with attachments.

Check the printed dates and announcement links. **The war number labels the results. It does not select the dates.** For an earlier war or a channel without announcements, supply both timestamps with time zones. The start is inclusive and the end is exclusive.

```sh
uv run python -m foxhole_stats.collect --war 123 \
  --start 2026-01-01T00:00:00Z --end 2026-02-01T00:00:00Z
```

### Attribute screenshots to players

Post your own screenshot without mentions. To submit for someone else, mention that player in the same message as the image.

| Explicit user mentions | Credited player |
| --- | --- |
| None | Message author |
| One distinct player, even if mentioned repeatedly | Mentioned player |
| Multiple distinct players | Unassigned until the ambiguity is resolved |

The collector extracts user mentions from the message text and passes them to `identify_player`. Role mentions, automatic reply pings, and mentions in other messages do not count. The sender and player IDs remain separate. Rankings use the player ID within a shard and war, so identical display names do not merge players.

The collector reads one text channel, skips bots, and excludes threads. It selects each player's latest message containing an image and uses the last image in attachment order. An unreadable image produces an error without falling back to an older submission. Check unrelated images manually. The bot cannot recover messages deleted before collection.

Every run fetches the message list from Discord. Before analysis, the app downloads missing attachments to `data/discord-attachments/`, using each attachment ID as its filename. Delete an individual cached file to download it again.

## Share results through Google Sheets

### Connect an account

1. Enable the Google Sheets API in your Google Cloud project.
2. Create a **Desktop app** OAuth client and save its JSON file as `secrets/google.json`. See Google's [Python quick start](https://developers.google.com/workspace/sheets/api/quickstart/python).
3. Give each operator editor access to the private spreadsheet.
4. Copy the ID between `/d/` and `/edit` in the spreadsheet URL into `secrets/sheets.toml`.

```toml
spreadsheet_id = "YOUR_SPREADSHEET_ID"
```

Sign in with the editor account and verify read access.

```sh
uv run python -m foxhole_stats.collect --check-sheets
```

OAuth requests access to the account's spreadsheets. The app uses the configured spreadsheet ID and stores the token in the system keyring when available. A successful read does not establish write access. For HTTP 403, check sharing permissions. Run `./gui.sh --check-sheets --switch-account` to replace the saved login after a successful read check.

### Sync a war

**Use one writer per war at a time.** Concurrent writes from multiple computers are unsupported.

```sh
uv run python -m foxhole_stats.collect --war 143 --review --sync-sheets
```

Review the values and confirm the upload. Add `--gui` to use the desktop workflow. The app skips repeated attachments and reports conflicting values. Rankings use the latest saved result for each player.

- The data tab stores Discord IDs, source information, a file checksum, all 15 values, and manual review flags. Able uses names such as `war 143 auto`. Other shards use names such as `Foxhole Live-2 War 143 auto`. A confirmed sync adds the `auto` suffix to legacy app tabs.
- The report tab, for example `war 143 auto · топ`, includes server display names, a player count, five pie charts, and full rankings. Missing names fall back to Discord IDs. The spreadsheet combines building and repairs for construction.
- Each sync rebuilds the report tab. Keep personal notes elsewhere. To add a report to an older war, sync its original collection window again.

To rebuild a summary from saved data, run the following command. Discord credentials are still required to fetch current server names.

```sh
uv run python -m foxhole_stats.collect --from-sheets --war 143 --gui
```

To revoke an operator's access, remove their bot from the Discord server and revoke spreadsheet access. This cannot remove previously downloaded copies. The source repository is public.

## Export leaderboards

```sh
uv run python -m foxhole_stats.collect --review --generate 143
```

This writes `summary.png`, 15 category leaderboards, and `discord.txt` to `output/war-143/`. Pass `--background "path/to/background.jpg"` for a custom summary background. For older windows, add `--start` and `--end` with time zones. The number after `--generate` also supplies the war number.

Collection errors, unresolved values, or missing player names block image generation. A successful rerun updates the files for that war.

The PNG summary shows five top-10 lists.

| Ranking | Activity log value |
| --- | --- |
| Damage | Damage to enemy players |
| Logistics | Supplies delivered |
| Structure and vehicle damage | Combined damage to enemy structures and vehicles |
| Construction | Friendly building + friendly repairs |
| Healing | Healing provided to allies |

Install DejaVu Sans or Arial for rendering. Liberation Sans Narrow provides a narrower summary font. For rank symbols in nicknames, install DejaVu Sans, Noto Sans Symbols 2, and Noto Sans Math (for ⧋). Font fallback applies only to missing glyphs.

### Discord awards

**Copy for Discord** (`Копировать для Discord`) copies an announcement with the war number, `@everyone`, and winners in four categories. Construction awards use the same combined building and repair score as the PNGs and Google Sheets. Check mentions before posting. Batch export writes the same text to `discord.txt`. The file is empty if no scores are positive.

Discord and Sheets results use player IDs for mentions. Local screenshots use plain names. To mention award roles, create `secrets/awards.toml` and replace the example IDs with role IDs for grades I, II, and III in that order. Without IDs, the announcement uses plain award names.

```toml
enemy_damage = [101, 102, 103]
enemy_structure_damage = [201, 202, 203]
building = [301, 302, 303]
supplies_delivered = [401, 402, 403]
```

## Recognition and manual review

```sh
uv run python -m foxhole_stats examples/*.png
uv run python -m foxhole_stats --review --scores examples/*.png
```

The CLI prints recognized values and marks uncertain fields with `?` on stderr. It continues through the remaining files and exits with status 1 if any file failed or any field still needs review.

- `--review` prompts for a nonnegative integer without separators. Press Enter to skip a field. Corrections apply to the current run and appear with the marker `вручную` (“manual”).
- `--scores` shows the lowest digit similarity and the smallest lead over the runner-up template. A similarity below 0.68 or a lead below 0.10 triggers review. Scores describe the original image, even after correction. They are not probabilities.

### Python API

`foxhole_stats/domain/` defines ordered categories, sender and player identities, and field and journal results. `foxhole_stats/recognition/` locates the panel, segments characters, matches digit templates, and validates numbers.

The recognizer estimates scale from row spacing and searches for colons near expected positions. It can infer the position of one missing interior row and flag it for review. If it cannot reliably map rows to categories, it raises `NeedsReview` for the whole screenshot.

- `foxhole_stats.journal.recognize_journal(image)` accepts a Pillow image and returns a `JournalResult`. Each field in `result.fields` includes its category, original guess (`detected`), scores (`min_score` and `min_gap`), review reason (`reason`), and manual correction (`correction`).
- Use `field.value` for calculations. It is `None` until the field is accepted. `result.correct(category, value)` returns a new result and preserves the original guess.
- `foxhole_stats.journal.read_journal(image)` returns a dictionary of 15 integers and raises `NeedsReview` if any field requires review.

For a single cropped number, pass `foxhole_stats.digits.read_digits` a Pillow image and a dictionary of Pillow digit templates keyed by strings from `"0"` to `"9"`. Use light digits on a dark background with at least one blank column between digits.

The reader binarizes the crop, separates digits, normalizes their size, and compares pixel overlap across the union of the masks. It returns a digit string or raises `NeedsReview` for weak or ambiguous matches.

## Tests and accuracy

```sh
uv sync --locked
uv run python -m unittest discover -s tests
```

The recognition tests compare screenshots against manual labels in `tests/test_journal.py`. Checks that require local PNGs in `examples/` are skipped when the files are absent.

All 45 values matched across three development screenshots. One 1920 × 1080 screenshot supplied the templates in `foxhole_stats/recognition/_font.py`. The other two matched on 30 of 30 values. Thresholds were tuned using these examples, so these results do not establish accuracy on unseen screenshots.

## Roadmap

The intended workflow is a local run every 20–30 days with a dedicated Discord bot. Google Sheets remains the shared record of statistics, processing history, and corrections.

- Package downloadable releases without credentials, screenshots, or operator settings. Add system keyring support for Discord tokens.
- Preview changes before sync. Preserve Discord IDs as text, compare message and attachment IDs, and check file hashes within each war. Show both values on conflict and protect manual corrections across computers.
- Measure how often incorrect values pass without review on independent screenshots with different UI scales and compression levels.
- After the first release, investigate signs of image editing, including replaced digits. Measure false positives on resized and compressed originals. Show suspicious regions to a moderator for review. A flag alone cannot establish tampering.

## Local files

Keep screenshots in `data/`, credentials and configuration in `secrets/`, and generated reports in `output/`. Git ignores all three directories.
