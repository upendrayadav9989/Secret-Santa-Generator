# Secret Santa Generator (PY-059)
Python Hackathon, A.Y. 2026-27, Batch B-27

## Run
Open a terminal in the folder that contains app.py, then:

    python -m pip install -r requirements.txt
    python -m streamlit run app.py

## Features
- Load names from a sample, a CSV upload or typed text
- Random pairing with no self-pairs, no repeats from last year, and optional "never pair" rules
- One file per person (zip download or saved to a folder)
- Verification of the pairing
- Email each person their match through Gmail (needs an App Password)

## CSV formats
names.csv: `name,email`    last_year.csv: `giver,receiver`
The included files hold made-up people.
- 3D animated look: spinning gift cube, falling snow, flip-card reveal, colourful tabs
- Reveal tab: each person picks their own name and sees only their match
- Extra rules: never-pair list (couples), one single gift circle, budget and message
