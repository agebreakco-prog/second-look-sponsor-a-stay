"""Second Look - deployable model for the PetFinder.my AI Fur Good hackathon.

Trains the browser-deployable "length-of-stay" model, validates it with 5-fold
GroupKFold by RescuerID, runs ablations / error analysis, and exports
  demo/model.json   (GBM trees + small TF-IDF ridge + lookup tables + calibration)
  demo/pets.json    (demo listings from the public starter train.csv, with scores)
  deploy_metrics.json
Run: python3 -P -E train_export.py data_raw/train.csv
"""
import sys, os, json, time, re
import numpy as np, pandas as pd
from sklearn.model_selection import GroupKFold
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import Ridge
from sklearn.metrics import cohen_kappa_score, roc_auc_score, confusion_matrix

HERE = os.path.dirname(os.path.abspath(__file__))
# Representative days in care for each AdoptionSpeed class (0 same day, 1: 1-7 d,
# 2: 8-30 d, 3: 31-90 d, 4: not adopted after 100 d -> assume 120 d).
CLASS_DAYS = [0.5, 4.0, 19.0, 60.0, 120.0]
TOKEN = r"(?u)\b\w\w+\b"
NUM = ["Type", "Age", "Breed1", "Breed2", "Gender", "Color1", "Color2", "Color3",
       "MaturitySize", "FurLength", "Vaccinated", "Dewormed", "Sterilized", "Health",
       "Quantity", "Fee", "State", "VideoAmt", "PhotoAmt"]


def qwk(y, p):
    return cohen_kappa_score(y, p, weights="quadratic")


def fit_thr(y, x, init=(1.5, 2.0, 2.5, 3.0)):
    t = np.array(init, float); best = qwk(y, np.digitize(x, t))
    for _ in range(3):
        for i in range(4):
            for c in np.linspace(t[i] - 0.5, t[i] + 0.5, 41):
                tt = t.copy(); tt[i] = c; tt = np.sort(tt)
                s = qwk(y, np.digitize(x, tt))
                if s > best:
                    best, t = s, tt
    return t, best


def features(df, lk):
    """Features computable from ONE listing in the browser (+ lookup tables)."""
    X = pd.DataFrame(index=df.index)
    for c in NUM:
        X[c] = df[c].astype(float)
    desc = df["Description"].fillna("").astype(str)
    X["desc_len"] = desc.str.len()
    X["desc_words"] = desc.apply(lambda s: len(s.split()))
    name = df["Name"].fillna("").astype(str)
    X["name_missing"] = (name.str.strip() == "") | name.str.contains(r"no name|unknown|^\W*$", case=False, regex=True)
    X["pure_breed"] = (df["Breed1"] != 307) & (df["Breed2"] == 0)
    X["fee_per_pet"] = df["Fee"] / df["Quantity"]
    X["photo_per_pet"] = df["PhotoAmt"] / df["Quantity"]
    X["rescuer_count"] = df["rescuer_count"]
    X["breed1_freq"] = df["Breed1"].astype(str).map(lk["breed_freq"]).fillna(0)
    X["state_freq"] = df["State"].astype(str).map(lk["state_freq"]).fillna(0)
    X["care_known"] = (df[["Vaccinated", "Dewormed", "Sterilized"]] == 1).sum(1)
    X["care_unsure"] = (df[["Vaccinated", "Dewormed", "Sterilized"]] == 3).sum(1)
    X["n_excl"] = desc.str.count("!")
    X["upper_ratio"] = desc.str.count(r"[A-Z]") / (X["desc_len"] + 1)
    return X.astype(float)


MONO = {"PhotoAmt": -1, "photo_per_pet": -1}  # more photos never predicted to slow adoption


def make_gbm(cols, seed=0):
    return HistGradientBoostingRegressor(learning_rate=0.05, max_iter=350, max_leaf_nodes=24,
                                         min_samples_leaf=40, l2_regularization=1.0, random_state=seed,
                                         monotonic_cst=[MONO.get(c, 0) for c in cols])


def make_tfidf():
    return TfidfVectorizer(token_pattern=TOKEN, min_df=5, max_features=3000, ngram_range=(1, 1),
                           sublinear_tf=True, lowercase=True)


def text_oof(desc, y, groups, idx, k=3):
    out = np.zeros(len(idx))
    for a, b in GroupKFold(k).split(idx, groups=groups[idx]):
        tf = make_tfidf(); A = tf.fit_transform(desc.iloc[idx[a]])
        out[b] = Ridge(alpha=4.0).fit(A, y[idx[a]]).predict(tf.transform(desc.iloc[idx[b]]))
    return out


def lookups(df):
    return {"breed_freq": {str(k): int(v) for k, v in df["Breed1"].value_counts().items()},
            "state_freq": {str(k): int(v) for k, v in df["State"].value_counts().items()}}


def calib_table(score, y, nb=20):
    edges = np.quantile(score, np.linspace(0, 1, nb + 1))[1:-1]
    b = np.digitize(score, edges)
    probs = []
    for i in range(nb):
        yy = y[b == i]
        cnt = np.bincount(yy, minlength=5) + 1.0  # Laplace
        probs.append((cnt / cnt.sum()).round(4).tolist())
    return edges.round(4).tolist(), probs


def expected_days(score, edges, probs):
    b = np.digitize(score, edges)
    P = np.array(probs)[b]
    return P @ np.array(CLASS_DAYS), P


def export_tree(pred):
    n = pred.nodes
    return {"f": n["feature_idx"].astype(int).tolist(),
            "t": [float(v) for v in n["num_threshold"]],
            "l": n["left"].astype(int).tolist(), "r": n["right"].astype(int).tolist(),
            "leaf": n["is_leaf"].astype(int).tolist(),
            "v": [round(float(v), 5) for v in n["value"]],
            "m": n["missing_go_to_left"].astype(int).tolist()}


def main(path):
    t0 = time.time()
    df = pd.read_csv(path)
    df["rescuer_count"] = df["RescuerID"].map(df["RescuerID"].value_counts())
    y = df["AdoptionSpeed"].values; groups = df["RescuerID"].values
    desc = df["Description"].fillna("").astype(str)
    lk = lookups(df)
    X = features(df, lk); cols = list(X.columns)
    gkf = GroupKFold(5)
    oof = {"full": np.zeros(len(df)), "no_text": np.zeros(len(df)), "no_rescuer": np.zeros(len(df)),
           "text_only": np.zeros(len(df)), "linear": np.zeros(len(df))}
    fold_of = np.zeros(len(df), int)
    for k, (tr, va) in enumerate(gkf.split(X, y, groups)):
        fold_of[va] = k
        tf = make_tfidf(); Ttr = tf.fit_transform(desc.iloc[tr])
        oof["text_only"][va] = Ridge(alpha=4.0).fit(Ttr, y[tr]).predict(tf.transform(desc.iloc[va]))
        inner = text_oof(desc, y, groups, tr)
        Xtr = np.column_stack([X.values[tr], inner]); Xva = np.column_stack([X.values[va], oof["text_only"][va]])
        oof["full"][va] = make_gbm(cols + ["text_score"], k).fit(Xtr, y[tr]).predict(Xva)
        oof["no_text"][va] = make_gbm(cols, k).fit(X.values[tr], y[tr]).predict(X.values[va])
        ci = [i for i, c in enumerate(cols) if c != "rescuer_count"]
        oof["no_rescuer"][va] = make_gbm([cols[i] for i in ci] + ["text_score"], k).fit(
            np.column_stack([X.values[tr][:, ci], inner]), y[tr]).predict(
            np.column_stack([X.values[va][:, ci], oof["text_only"][va]]))
        from sklearn.preprocessing import StandardScaler
        sc = StandardScaler().fit(X.values[tr])
        oof["linear"][va] = Ridge(alpha=10).fit(sc.transform(X.values[tr]), y[tr]).predict(sc.transform(X.values[va]))
        print(f"fold {k} done {time.time()-t0:.0f}s", flush=True)

    res = {"n_rows": int(len(df)), "cv": "5-fold GroupKFold by RescuerID", "models": {}}
    res["models"]["predict_mean"] = {"qwk": 0.0, "rmse": round(float(np.std(y)), 4)}
    for name, p in oof.items():
        t, s = fit_thr(y, p)
        res["models"][name] = {"qwk": round(s, 4), "rmse": round(float(np.sqrt(np.mean((p - y) ** 2))), 4),
                               "auc_not_adopted_100d": round(float(roc_auc_score(y == 4, p)), 4),
                               "auc_slow_30d_plus": round(float(roc_auc_score(y >= 3, p)), 4)}
    # threshold stability: fit thresholds on 4 folds, apply on held-out fold
    fair = np.zeros(len(df), int)
    for k in range(5):
        t, _ = fit_thr(y[fold_of != k], oof["full"][fold_of != k])
        fair[fold_of == k] = np.digitize(oof["full"][fold_of == k], t)
    res["models"]["full"]["qwk_nested_thresholds"] = round(qwk(y, fair), 4)
    # calibration of expected days (cross-fitted: table from other folds)
    ed = np.zeros(len(df))
    for k in range(5):
        e, pr = calib_table(oof["full"][fold_of != k], y[fold_of != k])
        ed[fold_of == k], _ = expected_days(oof["full"][fold_of == k], e, pr)
    true_days = np.array(CLASS_DAYS)[y]
    dec = pd.qcut(ed, 10, labels=False)
    res["calibration_deciles"] = [{"pred_days": round(float(ed[dec == d].mean()), 1),
                                   "actual_days": round(float(true_days[dec == d].mean()), 1),
                                   "share_not_adopted": round(float((y[dec == d] == 4).mean()), 3)} for d in range(10)]
    res["mae_days"] = round(float(np.abs(ed - true_days).mean()), 1)
    res["mae_days_baseline_mean"] = round(float(np.abs(true_days.mean() - true_days).mean()), 1)
    # targeting value: top-20% risk captures what share of never-adopted pets?
    top = ed >= np.quantile(ed, 0.8)
    res["top20pct_risk_share_of_not_adopted"] = round(float((y[top] == 4).sum() / (y == 4).sum()), 3)
    res["top20pct_risk_not_adopted_rate"] = round(float((y[top] == 4).mean()), 3)
    res["base_not_adopted_rate"] = round(float((y == 4).mean()), 3)
    # error analysis
    tfull, _ = fit_thr(y, oof["full"])
    pc = np.digitize(oof["full"], tfull)
    res["confusion_full"] = confusion_matrix(y, pc).tolist()
    res["by_type"] = {("dog" if tp == 1 else "cat"): round(qwk(y[df.Type == tp], pc[df.Type == tp]), 4) for tp in (1, 2)}
    res["by_rescuer_size"] = {}
    for nm, m in [("single_listing_rescuer", df.rescuer_count == 1), ("2_to_20", (df.rescuer_count > 1) & (df.rescuer_count <= 20)),
                  ("big_shelter_gt20", df.rescuer_count > 20)]:
        res["by_rescuer_size"][nm] = {"n": int(m.sum()), "qwk": round(qwk(y[m], pc[m]), 4)}
    res["by_photo"] = {nm: {"n": int(m.sum()), "qwk": round(qwk(y[m], pc[m]), 4)} for nm, m in
                       [("no_photo", df.PhotoAmt == 0), ("has_photo", df.PhotoAmt > 0)]}

    # ---- final fit on all data + export ----
    tf = make_tfidf(); T = tf.fit_transform(desc)
    ridge = Ridge(alpha=4.0).fit(T, y)
    inner_all = text_oof(desc, y, groups, np.arange(len(df)), k=5)
    gbm = make_gbm(cols + ["text_score"]).fit(np.column_stack([X.values, inner_all]), y)
    edges, probs = calib_table(oof["full"], y)
    vocab = tf.vocabulary_
    inv = sorted(vocab.items(), key=lambda kv: kv[1])
    imp_cols = cols + ["text_score"]
    model = {
        "version": "second-look-1", "features": imp_cols, "class_days": CLASS_DAYS,
        "base": round(float(gbm._baseline_prediction.ravel()[0]), 6),
        "trees": [export_tree(p[0]) for p in gbm._predictors],
        "text": {"vocab": [w for w, _ in inv], "idf": [round(float(v), 4) for v in tf.idf_],
                 "coef": [round(float(v), 5) for v in ridge.coef_], "intercept": round(float(ridge.intercept_), 5)},
        "lookups": lk, "calib": {"edges": edges, "probs": probs}, "thresholds": [round(float(v), 4) for v in tfull],
        "metrics": {"qwk": res["models"]["full"]["qwk"], "auc_not_adopted_100d": res["models"]["full"]["auc_not_adopted_100d"]},
    }
    os.makedirs(os.path.join(HERE, "demo"), exist_ok=True)
    json.dump(model, open(os.path.join(HERE, "demo", "model.json"), "w"), separators=(",", ":"))
    # parity fixtures: python predictions for 200 rows
    Xall = np.column_stack([X.values, ridge.predict(T)])
    pred_all = gbm.predict(Xall)
    rng = np.random.RandomState(1); idx = rng.choice(len(df), 200, replace=False)
    fx = [{"row": {c: (None if pd.isna(df.at[i, c]) else (df.at[i, c].item() if hasattr(df.at[i, c], "item") else df.at[i, c]))
                   for c in NUM + ["Name", "Description", "rescuer_count"]},
           "text_score": float(ridge.predict(T[i])[0]), "score": float(pred_all[i])} for i in idx]
    json.dump(fx, open(os.path.join(HERE, "parity_fixtures.json"), "w"))
    # demo pets: varied sample with descriptions
    names = {**{str(r.BreedID): r.BreedName for r in pd.read_csv(os.path.join(os.path.dirname(path), "breed_labels.csv")).itertuples()}}
    states = {str(r.StateID): r.StateName for r in pd.read_csv(os.path.join(os.path.dirname(path), "state_labels.csv")).itertuples()}
    cand = df[(df.Quantity == 1) & df.Name.notna() & (desc.str.len().between(60, 700)) &
              desc.str.match(r"^[\x00-\x7f]+$")].copy()
    cand["score"] = pred_all[cand.index]
    pick = pd.concat([cand.sort_values("score").iloc[::max(1, len(cand) // 40)]]).head(40)
    pets = []
    for i, r in pick.iterrows():
        d = {c: (r[c].item() if hasattr(r[c], "item") else r[c]) for c in NUM}
        d.update({"id": r.PetID, "Name": r.Name, "Description": r.Description, "rescuer_count": int(r.rescuer_count),
                  "breed_name": names.get(str(r.Breed1), "Mixed"), "state_name": states.get(str(r.State), "")})
        pets.append(d)
    bl = pd.read_csv(os.path.join(os.path.dirname(path), "breed_labels.csv"))
    breed_list = [[int(r.BreedID), int(r.Type), r.BreedName] for r in bl.itertuples()]
    colors = {str(r.ColorID): r.ColorName for r in pd.read_csv(os.path.join(os.path.dirname(path), "color_labels.csv")).itertuples()}
    json.dump({"breeds": breed_list, "states": states, "colors": colors, "pets": pets}, open(os.path.join(HERE, "demo", "pets.json"), "w"))
    smp = df.drop(index=pick.index).sample(30, random_state=7)
    smp[NUM + ["Name", "Description", "rescuer_count", "PetID"]].to_csv(os.path.join(HERE, "demo", "sample_listings.csv"), index=False)
    res["export"] = {"trees": len(model["trees"]), "vocab": len(model["text"]["vocab"]),
                     "model_json_kb": round(os.path.getsize(os.path.join(HERE, "demo", "model.json")) / 1024)}
    res["seconds"] = round(time.time() - t0, 1)
    print(json.dumps(res, indent=1))
    json.dump(res, open(os.path.join(HERE, "deploy_metrics.json"), "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
