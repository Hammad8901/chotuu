# Module 15: Documents and the CV/résumé engine

## What it does
Turns Markdown into real, polished **Word (.docx)** and **PDF** documents entirely offline — and includes a dedicated
**CV/résumé renderer** that produces clean, ATS-friendly résumés on demand.

## General documents (`backend/doc_helpers/mandy_docs.py`)
From plain Markdown the engine builds a properly formatted document with:
- headings, paragraphs, **bold**/*italic*/`code`, bullet and numbered lists
- styled tables, code blocks, horizontal rules, page numbers
- embedded pictures and charts

So when Chotuu writes a report or guide, it can hand back a finished file, not just text.

## The CV/résumé renderer (`markdown_to_cv`)
A separate renderer tuned for résumés that pass an Applicant Tracking System (ATS):
- The first `# Heading` becomes the person's **name** (large, centred); the line under it is the **contact line**
  (e.g. `City, Country • +1 555 123 4567 • you@email.com • linkedin.com/in/you`).
- `## Headings` become ruled section headers (Summary, Experience, Skills, Projects, Education…).
- Single-column, text-only layout so an ATS parses every line cleanly, while still reading well to a human.
- Outputs **both** `.docx` and `.pdf` from the same source.

## How it's used
Give Chotuu a base CV and a target job description and it tailors a role-specific résumé, renders it to Word + PDF,
and returns both files — all locally, no cloud service involved.
