# Canvas PDF Downloader

A small Python script that pulls every PDF out of a Canvas course and saves them locally, organized by module and ordered the way they appear in the course.

I got tired of clicking through Modules to download lecture slides one at a time, so I wrote this.

## What it does

- Asks for your Canvas URL, API token, and course ID (auto-detects the course ID if you paste a full course URL).
- Walks the course's Modules to figure out the intended order of files.
- Pulls PDFs both from File items and from PDFs linked inside Page items.
- Falls back to the `/courses/<id>/files` endpoint when modules don't cover everything.
- Saves files into `output/<Course Name>/<NN_ModuleName>/<NN_filename.pdf>` so they sort naturally.
- Anything not attached to a module ends up in an `other_files/` folder.

## Requirements

- Python 3.8+
- `requests`

```
pip install requests
```

## Getting an API token

1. Open Canvas in a browser.
2. Account → Settings → New Access Token.
3. Copy the token. Treat it like a password — anyone with it can read your account.

## Usage

```
python canvas_pdf_downloader.py
```

It'll prompt you for:
- Canvas URL (e.g. `https://canvas.youruniversity.edu`, or paste a full course URL)
- API token
- Course ID (auto-filled if you pasted a course URL)
- Output folder (defaults to `./canvas_pdfs`)

Then it goes through modules and downloads everything.

## Output layout

```
canvas_pdfs/
└── My Course Name/
    ├── 01_Week 1 Intro/
    │   ├── 01_lecture-slides.pdf
    │   └── 02_reading.pdf
    ├── 02_Week 2/
    │   └── 01_slides.pdf
    └── other_files/
        └── syllabus.pdf
```

The leading `NN_` prefixes come from each module's and item's position in Canvas, so file managers sort them in the same order Canvas shows them.

## Notes

- If the `/files` endpoint is locked down on your institution's Canvas (some are), the script falls back to discovering files purely through modules.
- Filenames are sanitized for Windows-invalid characters.
- Re-running won't dedupe — it'll overwrite. Move/rename the output folder if you want to keep an old copy.

## License

MIT.
