"""Builds notebook/second-look-model.ipynb from train_export.py (single source of truth).
Run: python3 -P -E build_notebook.py   -> also writes notebook/_nb_as_script.py for a local smoke run.
"""
import json, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "train_export.py")).read()
consts = src[src.index("CLASS_DAYS"):src.index("def qwk")]
helpers = src[src.index("def qwk"):src.index("def main")]

cells = []
md = lambda s: cells.append({"cell_type": "markdown", "metadata": {}, "source": s.strip("\n")})
code = lambda s: cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s.strip("\n")})

md("""
# Second Look: the model behind Sponsor-a-Stay

**PetFinder.my - AI Fur Good.** Second Look is a fundraising system: every pet gets a *Sponsor-a-Stay* goal
(expected days until adoption x daily care cost + missing vet care), the sponsor board shows the pets most
likely to wait 100+ days first, and a free *Listing doctor* tells rescuers which profile fixes cut the
expected wait the most. All of that runs on one small model that is exported to JSON and scored **in the
visitor's browser** (no server inference).

This notebook reproduces that model end to end:
1. data and target, 2. features a rescuer can supply for one listing, 3. validation design,
4. baselines and ablations, 5. calibration of *expected days in care*, 6. error analysis,
7. a sanity check of the listing fixes, 8. export of `model.json` used by the web app.

Data: `train.csv` from the PetFinder.my Adoption Prediction starter dataset (14,993 listings). Nothing is
fetched from the live PetFinder.my site.
""")
code("""
import os, json, time, glob
import numpy as np, pandas as pd
from sklearn.model_selection import GroupKFold
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import cohen_kappa_score, roc_auc_score, confusion_matrix

def find(name):
    for pat in [f"/kaggle/input/**/{name}", f"../data_raw/{name}", f"data_raw/{name}"]:
        hits = sorted(glob.glob(pat, recursive=True))
        if hits: return hits[0]
    raise FileNotFoundError(name)

TRAIN = find("train.csv")
df = pd.read_csv(TRAIN)
df["rescuer_count"] = df["RescuerID"].map(df["RescuerID"].value_counts())
print(TRAIN, df.shape)
df["AdoptionSpeed"].value_counts().sort_index()
""")
md("""
## 1. Target -> days in care
`AdoptionSpeed`: 0 = same day, 1 = 1-7 days, 2 = 8-30 days, 3 = 31-90 days, 4 = not adopted after 100 days.
For fundraising we need **days**, so each class gets a representative stay (`CLASS_DAYS`; 120 days for class 4
is a conservative assumption, since those pets were still waiting at day 100). The model predicts a score;
a calibration table turns the score into a probability for each class, and expected days = sum(p_k x days_k).
""")
code(consts)
md("""
## 2. Features
Only things one rescuer can type into one listing form, plus two lookup tables (breed and state frequency)
shipped with the model. `rescuer_count` = how many listings this rescuer has posted (entered by the user).
The description enters through a small TF-IDF (3,000 words) ridge regression whose output is stacked into the
gradient-boosted trees. Photo count is constrained to be monotone (more photos can never raise the predicted
wait), so the Listing doctor never gives the absurd advice "remove photos".
""")
code(helpers)
code("""
lk = lookups(df)
X = features(df, lk); cols = list(X.columns)
y = df["AdoptionSpeed"].values; groups = df["RescuerID"].values
desc = df["Description"].fillna("").astype(str)
print(len(cols), "features:", cols)
""")
md("""
## 3. Validation design
* **5-fold GroupKFold by RescuerID.** Big shelters post hundreds of similar listings; a random split would
  leak the shelter's style into the test fold and inflate scores. Every rescuer is entirely in train or test.
* The text model inside each fold is itself stacked with an inner 3-fold GroupKFold, so the trees never see
  text scores fitted on their own rows.
* Metrics: quadratic weighted kappa (the original competition metric, thresholds fitted on OOF scores and,
  more honestly, nested: fitted on 4 folds and applied to the 5th), RMSE, and the AUC for the event the
  product cares about: *not adopted within 100 days*.
""")
code("""
t0 = time.time()
gkf = GroupKFold(5)
oof = {k: np.zeros(len(df)) for k in ["full", "no_text", "no_rescuer", "text_only", "linear"]}
fold_of = np.zeros(len(df), int)
for k, (tr, va) in enumerate(gkf.split(X, y, groups)):
    fold_of[va] = k
    tf = make_tfidf(); Ttr = tf.fit_transform(desc.iloc[tr])
    oof["text_only"][va] = Ridge(alpha=4.0).fit(Ttr, y[tr]).predict(tf.transform(desc.iloc[va]))
    inner = text_oof(desc, y, groups, tr)
    oof["full"][va] = make_gbm(cols + ["text_score"], k).fit(np.column_stack([X.values[tr], inner]), y[tr]).predict(
        np.column_stack([X.values[va], oof["text_only"][va]]))
    oof["no_text"][va] = make_gbm(cols, k).fit(X.values[tr], y[tr]).predict(X.values[va])
    ci = [i for i, c in enumerate(cols) if c != "rescuer_count"]
    oof["no_rescuer"][va] = make_gbm([cols[i] for i in ci] + ["text_score"], k).fit(
        np.column_stack([X.values[tr][:, ci], inner]), y[tr]).predict(np.column_stack([X.values[va][:, ci], oof["text_only"][va]]))
    sc = StandardScaler().fit(X.values[tr])
    oof["linear"][va] = Ridge(alpha=10).fit(sc.transform(X.values[tr]), y[tr]).predict(sc.transform(X.values[va]))
    print(f"fold {k} done in {time.time()-t0:.0f}s")
""")
md("## 4. Baselines and ablations")
code("""
rows = [{"model": "predict the mean", "qwk": 0.0, "rmse": float(np.std(y)), "auc_100d": 0.5}]
for name, p in oof.items():
    t, s = fit_thr(y, p)
    rows.append({"model": name, "qwk": s, "rmse": float(np.sqrt(np.mean((p - y) ** 2))), "auc_100d": roc_auc_score(y == 4, p)})
fair = np.zeros(len(df), int)
for k in range(5):
    t, _ = fit_thr(y[fold_of != k], oof["full"][fold_of != k])
    fair[fold_of == k] = np.digitize(oof["full"][fold_of == k], t)
print("full model, nested thresholds QWK:", round(cohen_kappa_score(y, fair, weights="quadratic"), 4))
pd.DataFrame(rows).round(4)
""")
md("""
Reading the table: the deployable model (`full`) is far above the mean-only and linear baselines; the text
model alone is weak but adds a little on top of the structured fields; dropping `rescuer_count` costs a
little, so the app asks for it but falls back to 1 when unknown. (A heavier research model with rescuer
aggregates reached OOF QWK 0.394; we ship the lighter one because every input must come from one form.)
""")
md("## 5. Calibration: are the expected days honest?")
code("""
ed = np.zeros(len(df))
for k in range(5):  # cross-fitted: calibration table built on the other folds
    e, pr = calib_table(oof["full"][fold_of != k], y[fold_of != k])
    ed[fold_of == k], _ = expected_days(oof["full"][fold_of == k], e, pr)
true_days = np.array(CLASS_DAYS)[y]
dec = pd.qcut(ed, 10, labels=False)
cal = pd.DataFrame({"pred_days": ed, "actual_days": true_days, "not_adopted": y == 4, "decile": dec}).groupby("decile").mean().round(2)
print("MAE days:", round(np.abs(ed - true_days).mean(), 1), "vs constant-mean baseline", round(np.abs(true_days.mean() - true_days).mean(), 1))
top = ed >= np.quantile(ed, 0.8)
print(f"Top-20% risk pets hold {(y[top]==4).sum()/(y==4).sum():.1%} of all never-adopted pets "
      f"(their 100+ day rate {(y[top]==4).mean():.1%} vs base {(y==4).mean():.1%})")
try:
    import matplotlib.pyplot as plt
    plt.figure(figsize=(4.5, 4)); plt.plot(cal.pred_days, cal.actual_days, "o-"); plt.plot([0, 100], [0, 100], "--", c="gray")
    plt.xlabel("predicted days (decile mean)"); plt.ylabel("actual days (decile mean)"); plt.title("Calibration, out of fold"); plt.show()
except ImportError:
    pass
cal
""")
md("""
The deciles line up with the diagonal, so the Sponsor-a-Stay goals are not inflated. Individual errors stay
large (the class itself is coarse), which is why the app shows a goal for a *stay*, not a promise for one pet,
and moves money left over after an early adoption to the same shelter's care fund.
""")
md("## 6. Error analysis")
code("""
tfull, _ = fit_thr(y, oof["full"]); pc = np.digitize(oof["full"], tfull)
q = lambda m: round(cohen_kappa_score(y[m], pc[m], weights="quadratic"), 3)
print("confusion (rows = true class, cols = predicted):"); print(confusion_matrix(y, pc))
seg = {"dogs": df.Type == 1, "cats": df.Type == 2, "single-listing rescuers": df.rescuer_count == 1,
       "2-20 listings": df.rescuer_count.between(2, 20), "big shelters (>20)": df.rescuer_count > 20,
       "no photo": df.PhotoAmt == 0, "has photo": df.PhotoAmt > 0, "group listings (qty>1)": df.Quantity > 1}
pd.DataFrame([{"segment": k, "n": int(m.sum()), "qwk": q(m.values)} for k, m in seg.items()])
""")
md("""
Findings: class 0 (same-day adoption, 3% of rows) is almost never predicted; the model mainly separates
"fast" (1-2) from "slow" (3-4), which is exactly the split the board needs. It is weakest for listings with no
photo (few rows, and photos carry the information we cannot see) and for very large shelters, whose
listings are homogeneous. Pet images are not used yet; Pawpularity-style photo-quality features are the
obvious next step and would run in the browser with a small ONNX model.
""")
md("""
## 7. Do the Listing doctor's fixes point the right way?
The fixes are model counterfactuals ("same listing, 5 photos instead of 2"), which are associations, not
causal effects. As a sanity check we compare listings **from the same rescuer** (rescuer fixed effects): within
a rescuer, do listings with more photos / a longer description / a name get adopted faster? This removes the
biggest confounder (who is posting).
""")
code("""
multi = df[df.rescuer_count >= 2].copy()
multi["days"] = np.array(CLASS_DAYS)[multi.AdoptionSpeed]
multi["age_band"] = pd.cut(multi.Age, [-1, 3, 12, 1000]).astype(str)
multi["has_photo"] = multi.PhotoAmt > 0
multi["photos5"] = multi.PhotoAmt >= 5
multi["desc_long"] = multi.Description.fillna("").str.split().str.len() >= 60
multi["named"] = ~X.loc[multi.index, "name_missing"].astype(bool)
multi["free"] = multi.Fee == 0
multi["video"] = multi.VideoAmt > 0
out = []
for c in ["has_photo", "photos5", "desc_long", "named", "free", "video"]:
    for keys, label in [(["RescuerID"], "same rescuer"), (["RescuerID", "Type", "age_band"], "same rescuer+species+age band")]:
        g = multi.groupby(keys + [c])["days"].mean().unstack().dropna()
        d = g[True] - g[False]
        out.append({"fix": c, "matched on": label, "groups": len(d), "days diff (with - without)": round(d.mean(), 1),
                    "95% CI +-": round(1.96 * d.std() / np.sqrt(len(d)), 1)})
pd.DataFrame(out)
""")
md("""
**Honest result.** Inside the same rescuer, only one fix is clearly supported: listings **with at least one
photo** wait about 11 days less than the same rescuer's photo-less listings (95% CI roughly +-8 days). Going from
1-4 photos to 5+, writing a longer description, naming the pet, dropping the fee or adding a video show **no
reliable within-rescuer benefit** (the intervals include zero; some point estimates are even positive, likely
because rescuers put extra effort into hard-to-place pets).

What this changes in the product:
* The Listing doctor shows an **evidence label** on every fix: "supported" (no photo -> add photos) or
  "model estimate only". The model's days-saved numbers are kept as a ranking aid, not as a promise.
* The fundraising core does not depend on these causal claims: the board ranks pets by predicted wait and sets
  goals from calibrated expected days (sections 4-5), which are validated out of fold.
* The system logs which fix was shown and applied, so PetFinder.my can run a randomized test of the nudges
  (half the rescuers see a suggestion, half do not) and replace the labels with measured effects.
""")
md("## 8. Final fit and export for the browser")
code("""
tf = make_tfidf(); T = tf.fit_transform(desc)
ridge = Ridge(alpha=4.0).fit(T, y)
inner_all = text_oof(desc, y, groups, np.arange(len(df)), k=5)
gbm = make_gbm(cols + ["text_score"]).fit(np.column_stack([X.values, inner_all]), y)
edges, probs = calib_table(oof["full"], y)
model = {"version": "second-look-1", "features": cols + ["text_score"], "class_days": CLASS_DAYS,
         "base": float(gbm._baseline_prediction.ravel()[0]), "trees": [export_tree(p[0]) for p in gbm._predictors],
         "text": {"vocab": list(tf.get_feature_names_out()), "idf": [round(float(v), 4) for v in tf.idf_],
                  "coef": [round(float(v), 5) for v in ridge.coef_], "intercept": round(float(ridge.intercept_), 5)},
         "lookups": lk, "calib": {"edges": edges, "probs": probs}, "thresholds": [round(float(v), 4) for v in tfull]}
json.dump(model, open("model.json", "w"), separators=(",", ":"))
print(len(model["trees"]), "trees;", round(os.path.getsize("model.json") / 1024), "kB")
""")
md("""
`model.json` is loaded by the web app's `model.js`, which re-implements the tokenizer, TF-IDF, ridge, tree
walk and calibration in ~80 lines of JavaScript. A parity test (`test_parity.js` in the repo) checks the
browser scores against these Python predictions on 200 random listings (max absolute difference < 0.0001).
Scoring one listing takes ~0.1 ms in the browser, so hosting cost is a static file host and inference cost is zero.
""")

nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                                   "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
os.makedirs(os.path.join(HERE, "notebook"), exist_ok=True)
for i, c in enumerate(nb["cells"]):
    c["id"] = f"c{i:02d}"
json.dump(nb, open(os.path.join(HERE, "notebook", "second-look-model.ipynb"), "w"), indent=1)
script = "\n\n".join(c["source"] for c in cells if c["cell_type"] == "code")
script = re.sub(r"^(pd\.DataFrame\(.*|cal|df\[\"AdoptionSpeed\"\]\.value_counts\(\)\.sort_index\(\))$", r"print(\1)", script, flags=re.M)
open(os.path.join(HERE, "notebook", "_nb_as_script.py"), "w").write(script)
print("notebook cells:", len(cells))
