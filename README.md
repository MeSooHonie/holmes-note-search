# Holmes Note Search

Find a phrase in a folder of Markdown and plain-text notes. The results show the file, line number and a short excerpt, so you can jump straight to the passage. The search runs locally with Python's standard library. It creates no index or database.

## Try the sample

Download and extract the repository. Open a terminal in the freshly extracted folder. The first two commands create a folder for the example and copy the fictional notes into it. The search needs Python 3.10 or later.

**Windows PowerShell**

```powershell
New-Item -ItemType Directory -Path demo-notes
Copy-Item sample.md demo-notes
py -3 search.py demo-notes "sunrise team"
```

**Linux**

```sh
mkdir demo-notes
cp sample.md demo-notes/
python3 search.py demo-notes "sunrise team"
```

You should see two matching lines in the sample.

```text
sample.md:3  The sunrise team set out three boxes of paper tags.
sample.md:5  The sunrise team will return next Saturday.
```

## Search your notes

Replace the folder and phrase with your own. Keep the quotation marks around paths with spaces.

```powershell
py -3 search.py "C:\Notes\Field work" "apple harvest" --limit 8
```

```sh
python3 search.py "$HOME/Notes/Field work" "apple harvest" --limit 8
```

The phrase is literal and case-insensitive. Each matching line appears once. Accented characters match across equivalent Unicode forms. The search covers UTF-8 `.md` and `.txt` files in the chosen folder and up to eight levels below it.

| Limit | Value |
| --- | --- |
| Matching lines | 20 by default, adjustable from 1 to 100 |
| Phrase | 1–128 printable characters on one line |
| File size | 1 MiB |
| Total file data per search | 64 MiB |
| Directory entries per search | 10,000 |

Exit code 0 means matches were found, including when the result limit was reached. Code 1 means no matches in eligible files. Code 2 signals invalid input, a scan limit, or unreadable or skipped entries with no results. Check standard error for notices about partial searches.

## Privacy and scope

Choose a trusted local folder containing only notes you intend to search. Keep it separate from this project. Avoid shared drives, cloud-synced locations and folders being changed during the search. The script makes no network requests, but your operating system may retrieve files on a mounted drive.

The tool skips links, Windows junctions, hidden entries, common system folders and several common sensitive filenames. These filters cannot identify every confidential document. Search terms may appear in your shell history and results can contain private text. Review them before sharing a screenshot or issue report.

## Run the checks

```sh
python3 -B -m unittest -v test_search
```

On Windows, replace `python3` with `py -3`. Tests use temporary fictional notes. The symbolic link test skips when the machine blocks link creation.

Built by [Holmes Web](https://holmesweb.ca). If you report an issue, include your Python version, operating system and a short fictional example that reproduces it.
