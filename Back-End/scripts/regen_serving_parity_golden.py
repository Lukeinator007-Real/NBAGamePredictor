"""Regenerate tests/fixtures/serving_parity_golden.json for the promoted build.

The reference is produced by a REAL scikit-learn pipeline, the one
nba.train.train.fit_fold builds, with its fitted attributes set from the
bundle's own model card, and scored through nba.train.train.apply_model. That
is the training-side scorer. The text bundle's nba.bundle_format card is a
hand-rolled numpy implementation of the same algebra, so scoring one against
the other is the same train/serve comparison the fixture has always made,
with the reference rebuilt from stored parameters instead of from a pickle.
"""
import json
import sys
from pathlib import Path

BACKEND = Path(sys.argv[1])
sys.path.insert(0, str(BACKEND))

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from nba import bundle_format, config
from nba.train.train import apply_model

FIXTURE = BACKEND / "tests" / "fixtures" / "serving_parity_golden.json"
build = (BACKEND / "artifacts" / "CURRENT").read_text(encoding="utf-8").strip()
d = BACKEND / "artifacts" / build

fx = json.loads(FIXTURE.read_text(encoding="utf-8"))
names = list(fx["feature_names"])
X = np.asarray(fx["vectors"], dtype=float)

card = bundle_format.read_model_card(d)
assert list(card.feature_names) == names, "feature spec moved; stop"
meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))

# -- the training-side scorer, rebuilt from the card's stored parameters -----
pipe = make_pipeline(
    StandardScaler(),
    LogisticRegression(C=config.LOGIT_C, max_iter=3000, solver="lbfgs"),
)
sc = pipe.named_steps["standardscaler"]
sc.mean_ = np.array([float(meta["scaler_mean"][n]) for n in names])
sc.scale_ = np.array([float(meta["scaler_scale"][n]) for n in names])
sc.var_ = sc.scale_ ** 2
sc.n_features_in_ = len(names)
sc.n_samples_seen_ = int(meta["train_window"]["n_games"])
sc.with_mean = True
sc.with_std = True

lr = pipe.named_steps["logisticregression"]
lr.coef_ = np.array([[float(meta["coefficients"][n]) for n in names]])
lr.intercept_ = np.array([float(meta["intercept"])])
lr.classes_ = np.array([0, 1])
lr.n_features_in_ = len(names)

cal = json.loads((d / "model.json").read_text(encoding="utf-8"))["payload"]["calibration"]
platt = LogisticRegression(C=1e6, max_iter=1000)
platt.coef_ = np.array([[float(cal["a"])]])
platt.intercept_ = np.array([float(cal["b"])])
platt.classes_ = np.array([0, 1])
platt.n_features_in_ = 1

raw_ref = pipe.predict_proba(X)[:, 1]
cal_ref = apply_model(pipe, platt, X)

# -- what moved, against the fixture as it stands ---------------------------
old_cal = np.asarray(fx["expected_calibrated"], dtype=float)
move = np.abs(cal_ref - old_cal)
print("BEFORE/AFTER MOVE over %d vectors (old build %s -> %s)"
      % (len(move), fx["generated_from_build"], build))
print("  mean abs  %.6f" % move.mean())
print("  median    %.6f" % float(np.median(move)))
print("  p90       %.6f" % float(np.percentile(move, 90)))
print("  max       %.6f  at %s" % (move.max(), fx["labels"][int(np.argmax(move))]))
print("  signed mean %+.6f, moved up %d, down %d, unchanged %d"
      % ((cal_ref - old_cal).mean(), int((cal_ref > old_cal).sum()),
         int((cal_ref < old_cal).sum()), int((cal_ref == old_cal).sum())))
for lo, hi in ((0, 0.005), (0.005, 0.02), (0.02, 0.05), (0.05, 0.10), (0.10, 1.0)):
    print("    [%.3f, %.3f) : %d" % (lo, hi, int(((move >= lo) & (move < hi)).sum())))

# -- the parity check itself -------------------------------------------------
got_cal = np.asarray(card.predict_proba(X), dtype=float)
got_raw = np.asarray(card.predict_proba_raw(X), dtype=float)
print("")
print("PARITY sklearn pipeline vs text bundle on the new build:")
print("  calibrated max abs diff %.3e" % float(np.abs(got_cal - cal_ref).max()))
print("  raw        max abs diff %.3e" % float(np.abs(got_raw - raw_ref).max()))
print("  tolerance  %.3e" % fx["tolerance"])

if "--write" in sys.argv:
    fx["generated_from_build"] = build
    fx["generated_by"] = (
        "the scikit-learn pipeline nba.train.train.fit_fold builds, with its "
        "fitted attributes set from this build's model card and scored through "
        "nba.train.train.apply_model")
    fx["why"] = (
        "The pickles are gone and the build this fixture pinned was superseded "
        "by holdout opening 6, so the stored probabilities no longer applied. "
        "These are the probabilities the TRAINING side's scikit-learn pipeline "
        "produces for this build, so scoring the hand-rolled text bundle "
        "against them keeps the train/serve guarantee enforced with no pickle "
        "in the repository.")
    fx["expected_raw"] = [float(v) for v in raw_ref]
    fx["expected_calibrated"] = [float(v) for v in cal_ref]
    FIXTURE.write_text(json.dumps(fx, indent=2) + "\n", encoding="utf-8")
    print("")
    print("wrote " + str(FIXTURE))
