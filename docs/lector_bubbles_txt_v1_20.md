# EchoDZPRO v1.20 — Bubbles TXT seismic reader

Start_EchoDZPRO.bat remains the single entry point (Python 3.13.5 x64).
File > Open File / Add Files accepts one or more Garmin RSD and Bubbles TXT recordings. Existing recordings, interpretations, layers and viewport state are preserved when adding; mixed projects can be saved/reopened. Seismic TXT has a basic native TWT preview; full seismic-specific viewer and picking/export workflows are later roadmap milestones. Cut and Merge are reserved disabled actions in the menu bar until v1.25/v1.26. Palette is an icon-only left sidebar button with 12 gradient previews and Inverse.

Bubbles TXT uses the signed left-aligned 16/24-bit word convention of the MATLAB reference, not IEEE float bit reinterpretation. Amplitudes are exactly represented in Float32 16-bit-equivalent counts. UTC fixes remain unchanged in the reader's header index; the profile uses relative seconds with midnight rollover and repeated times retained. No interpolation of positions, no inferred seismic CRS or vertical datum. Optional Z is retained in meters per the reference convention. Records with irregular lengths are explicitly reported and excluded only if a dominant complete length covers >=90% of records; source IDs remain original 1-based trace ordinals. Invalid syntax and unsupported retained words fail the import. Two bounded passes compare hashes and file stat signatures. The shared memory budget remains 1 GiB estimated, not total process RSS.

CLI: `python EchoDZPRO.py --decode-txt path/to/recording.txt`.
