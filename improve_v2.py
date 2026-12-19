"""Baseline for PetFinder.my AI Fur Good (Kaggle hackathon).

Model: predict AdoptionSpeed (0 same day .. 4 not adopted in 100 days) from the
public PetFinder.my Adoption Prediction train.csv. In the product this score is the
"needs-help" signal that decides which pets get sponsor/boost funding.

Validation: 5-fold GroupKFold by RescuerID (no rescuer leaks across folds),
metric = quadratic weighted kappa (the original competition metric), with
optimised class thresholds on out-of-fold regression output.
Run: python3 -I baseline.py data_raw/train.csv
"""
import sys, json, time
import numpy as np, pandas as pd
from sklearn.model_selection import GroupKFold
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.decomposition import TruncatedSVD
from sklearn.metrics import cohen_kappa_score
from sklearn.linear_model import Ridge


def qwk(y, p):
    return cohen_kappa_score(y, p, weights="quadratic")


def apply_thr(x, t):
    return np.digitize(x, np.sort(t))


def fit_thr(y, x, init=(1.5, 2.0, 2.5, 3.0)):
    t = np.array(init, float)
    best = qwk(y, apply_thr(x, t))
    for _ in range(3):
        for i in range(4):
            for c in np.linspace(t[i] - 0.5, t[i] + 0.5, 41):
                tt = t.copy(); tt[i] = c
                s = qwk(y, apply_thr(x, tt))
                if s > best:
                    best, t = s, tt
    return np.sort(t), best


def features(df):
    X = pd.DataFrame(index=df.index)
    num = ["Type", "Age", "Breed1", "Breed2", "Gender", "Color1", "Color2", "Color3",
           "MaturitySize", "FurLength", "Vaccinated", "Dewormed", "Sterilized", "Health",
           "Quantity", "Fee", "State", "VideoAmt", "PhotoAmt"]
    for c in num:
        X[c] = df[c]
    desc = df["Description"].fillna("")
    X["desc_len"] = desc.str.len()
    X["desc_words"] = desc.str.split().str.len().fillna(0)
    X["name_missing"] = df["Name"].isna() | df["Name"].fillna("").str.contains(
        r"no name|unknown|^\W*$", case=False, regex=True)
    X["mixed_breed"] = (df["Breed1"] == 307) | (df["Breed2"] > 0)
    X["pure_breed"] = (df["Breed1"] != 307) & (df["Breed2"] == 0)
    X["fee_per_pet"] = df["Fee"] / df["Quantity"]
    X["photo_per_pet"] = df["PhotoAmt"] / df["Quantity"]
    rc = df["RescuerID"].map(df["RescuerID"].value_counts())
    X["rescuer_count"] = rc  # rescuer volume (big shelters adopt differently)
    X["age_years"] = df["Age"] / 12.0
    X["age_round"] = (df["Age"] % 12 == 0).astype(int)
    for c in ["Breed1", "State", "Breed2", "Color1"]:
        X[c + "_freq"] = df[c].map(df[c].value_counts())
    g = df.groupby("RescuerID")
    for c in ["Age", "PhotoAmt", "Fee", "Quantity"]:
        X["resc_mean_" + c] = g[c].transform("mean")
    X["resc_type_mean"] = g["Type"].transform("mean")
    X["resc_desc_len_mean"] = g["Description"].transform(lambda s: s.fillna("").str.len().mean())
    X["care_known"] = (df[["Vaccinated", "Dewormed", "Sterilized"]] == 1).sum(1)
    X["care_unsure"] = (df[["Vaccinated", "Dewormed", "Sterilized"]] == 3).sum(1)
    X["n_excl"] = desc.str.count("!")
    X["upper_ratio"] = desc.str.count(r"[A-Z]") / (X["desc_len"] + 1)
    X["urgent"] = desc.str.contains(r"urgent|asap|need(s)? (a )?home|please", case=False).astype(int)
    X["breed_age"] = df["Breed1"] * 1000 + np.minimum(df["Age"], 60)
    return X.astype(float)


def main(path):
    t0 = time.time()
    df = pd.read_csv(path)
    y = df["AdoptionSpeed"].values
    groups = df["RescuerID"].values
    X = features(df)
    desc = df["Description"].fillna("")
    oof_gbm = np.zeros(len(df)); oof_txt = np.zeros(len(df))
    gkf = GroupKFold(n_splits=5)
    for k, (tr, va) in enumerate(gkf.split(X, y, groups)):
        tf = TfidfVectorizer(min_df=3, max_features=40000, ngram_range=(1, 2), sublinear_tf=True)
        Ttr = tf.fit_transform(desc.iloc[tr]); Tva = tf.transform(desc.iloc[va])
        r = Ridge(alpha=8.0).fit(Ttr, y[tr]); oof_txt[va] = r.predict(Tva)
        svd = TruncatedSVD(16, random_state=0).fit(Ttr)
        Str, Sva = svd.transform(Ttr), svd.transform(Tva)
        # inner text pred for train rows via 3-fold to avoid leakage into the GBM
        inner = np.zeros(len(tr))
        for itr, iva in GroupKFold(3).split(tr, groups=groups[tr]):
            tfi = TfidfVectorizer(min_df=3, max_features=40000, ngram_range=(1, 2), sublinear_tf=True)
            A = tfi.fit_transform(desc.iloc[tr[itr]])
            inner[iva] = Ridge(alpha=8.0).fit(A, y[tr[itr]]).predict(tfi.transform(desc.iloc[tr[iva]]))
        Xtr = np.hstack([X.values[tr], Str, inner[:, None]])
        Xva = np.hstack([X.values[va], Sva, oof_txt[va][:, None]])
        m = HistGradientBoostingRegressor(learning_rate=0.03, max_iter=900, max_leaf_nodes=31,
                                          min_samples_leaf=40, l2_regularization=1.0,
                                          categorical_features=[X.columns.get_loc(c) for c in ["Breed1", "State", "Color1"]]
                                          if False else None, random_state=k)
        m.fit(Xtr, y[tr]); oof_gbm[va] = m.predict(Xva)
        print(f"fold {k}: rmse={np.sqrt(np.mean((oof_gbm[va]-y[va])**2)):.4f}", flush=True)
    res = {}
    for name, p in [("text_ridge", oof_txt), ("gbm", oof_gbm)]:
        t, s = fit_thr(y, p)
        res[name] = {"qwk_oof_opt_thr": round(s, 4), "rmse": round(float(np.sqrt(np.mean((p - y) ** 2))), 4),
                     "thresholds": [round(float(v), 3) for v in t]}
    # binary view used by the product: "slow" = not adopted within ~1 month (3 or 4)
    from sklearn.metrics import roc_auc_score
    res["gbm"]["auc_slow_ge3"] = round(float(roc_auc_score((y >= 3).astype(int), oof_gbm)), 4)
    res["gbm"]["auc_never_eq4"] = round(float(roc_auc_score((y == 4).astype(int), oof_gbm)), 4)
    # trivial baseline: predict mean -> qwk 0
    res["n_rows"] = int(len(df)); res["seconds"] = round(time.time() - t0, 1)
    print(json.dumps(res, indent=1))
    json.dump(res, open(__file__.replace("improve_v2.py", "v2_metrics.json"), "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
