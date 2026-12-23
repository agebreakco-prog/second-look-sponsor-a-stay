# Second Look: Sponsor-a-Stay

Entry for the Kaggle hackathon **PetFinder.my - AI Fur Good**.

**Live demo:** https://agebreakco-prog.github.io/second-look-sponsor-a-stay/demo/
**Demo video (YouTube, 2:22):** https://youtu.be/TmRUZFx8Vy0 (mp4 backup: https://agebreakco-prog.github.io/second-look-sponsor-a-stay/video/second-look-demo.mp4)

**Authorship:** created by AI (Claude) at Mick Paja's direction.

Second Look turns the expected wait of a shelter pet into a clear, fundable goal:

1. **Sponsor board (donors).** Every pet gets a *Sponsor-a-Stay goal* = expected days until adoption x the shelter's daily care cost + any vet care still missing. Pets most likely to wait 100+ days come first; gifts to high-risk pets are matched 1:1 from a sponsor pool (simulated).
2. **Listing doctor (rescuers, free).** Type a listing and see the expected wait, the 100+ day risk and fixes ranked by estimated days saved, each with an honest evidence label.
3. **Shelter batch.** Upload a CSV of listings; every row is scored in the browser in milliseconds.
4. **Safeguards.** Rate limits, honeypot, minimum form time, duplicate holds, match caps and velocity checks, with a "simulate a bot burst" button.

Everything runs **in the visitor's browser**: the model is a 226 kB JSON file (gradient-boosted trees + TF-IDF ridge text score) scored by ~80 lines of JavaScript. Hosting is static and free; inference costs nothing. Payments in the demo are simulated (sandbox, no card, no charge).

## Repository

| Path | What |
|---|---|
| `demo/` | The static web app (`index.html`, `app.js`, `model.js`, `style.css`) + `model.json` (derived model weights) + synthetic demo pets |
| `notebook/second-look-model.ipynb` | End-to-end Kaggle notebook: data, features, GroupKFold-by-rescuer validation, calibration, error analysis, fix check, export of `model.json` |
| `train_export.py` | Same pipeline as a script: trains and writes `demo/model.json`, `demo/pets.json`, `parity_fixtures.json` |
| `make_synthetic_demo.py` | Replaces the demo pets and sample CSV with generated (synthetic) listings |
| `test_parity.js` | `node test_parity.js` checks the JavaScript scorer against Python predictions (needs `parity_fixtures.json` from `train_export.py`) |
| `baseline.py`, `improve_v2.py` | Research baselines (OOF QWK 0.386 / 0.394) |
| `video/` | Demo video, script and narration text |
| `results/notebook_run_2026-12-23.log` | Full output of the latest end-to-end run (all metrics quoted in the writeup) + JS parity test |

## Data

The model was trained on `train.csv` from the PetFinder.my Adoption Prediction competition data (14,993 listings). The competition rules do not allow redistributing that data, so **no data files are in this repository**. The demo ships only the derived model weights and the breed/colour/state lookup names; the pet profiles and the sample CSV are **synthetic**.

To rebuild:

```bash
# put the competition's train.csv and breed/color/state label CSVs in data_raw/
pip install numpy pandas scikit-learn
python3 train_export.py data_raw/train.csv     # writes demo/model.json (+ demo pets, parity fixtures)
python3 make_synthetic_demo.py                  # swap real rows in the demo for synthetic pets
node test_parity.js                             # JS vs Python parity
cd demo && python3 -m http.server 8791          # open http://localhost:8791
```

Or run the notebook on Kaggle with the competition data attached.

## Results (5-fold GroupKFold by RescuerID)

Deployed model: OOF QWK 0.384, AUC (not adopted after 100 days) 0.756; expected days calibrated by score decile; top 20% risk holds 40% of never-adopted pets. JS/Python parity: max difference 0.00008 on 200 listings. Full log: `results/notebook_run_2026-12-23.log`.

## Licence

Code: MIT (see `LICENSE`). Documentation and writeup: CC BY 4.0.
