# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %% [markdown]
# # Motifin Dili: Getting Started with Anatolian Kilims
#
# This notebook is a tour of the **Motifin Dili** dataset: photographs of Anatolian kilims (flat-woven rugs)
# from Wikimedia Commons, a synthetic perspective set with exact homographies, hand-checked corner annotations
# and 503 motif boxes in 13 traditional motif classes.
#
# You will see how to:
#
# 1. load the tables and find your way around the Turkish column names,
# 2. look at real photos and their corner annotations, and rectify an oblique photo,
# 3. check that the synthetic ground truth (homography and corners) is exact,
# 4. explore the motif boxes, and
# 5. split the data **without leakage** and train a small classical baseline for motif classification.
#
# Folder, column and label names are Turkish; the dataset card explains every one of them.
# Project code (MIT): [github.com/fatmanurkaragozz/Motifin-Dili](https://github.com/fatmanurkaragozz/Motifin-Dili) ·
# Virtual kilim museum: [fatmanurkaragozz.github.io/Motifin-Dili](https://fatmanurkaragozz.github.io/Motifin-Dili/)
#
# *Photos keep their own licences (mostly CC BY-SA). Every figure below names the photographer and licence;
# the full list is in `CREDITS.csv`.*

# %%
import glob
import os
from collections import Counter
from pathlib import Path

import cv2
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# The dataset root is the folder that holds metadata.csv and CREDITS.csv.
# On Kaggle it is under /kaggle/input; elsewhere set MOTIF_DATA to the unpacked dataset folder.
candidates = [os.environ.get("MOTIF_DATA", "")] + [
    str(Path(p).parent) for p in glob.glob("/kaggle/input/**/CREDITS.csv", recursive=True)]
ROOT = next(Path(c) for c in candidates if c and (Path(c) / "metadata.csv").exists())
print("Dataset root:", ROOT)


def read(name):
    # kose_gorunur ("0011") and kilim_grubu are codes, not numbers: keep them as text
    return pd.read_csv(ROOT / name, encoding="utf-8-sig", dtype={"kose_gorunur": str, "kilim_grubu": str})


meta = read("metadata.csv")                      # real photographs
credits = read("CREDITS.csv").set_index("dosya")  # author / licence for every image file
corners = pd.concat([read("annotations/corners_frontal.csv"), read("annotations/corners_oblique.csv")])
motifs = read("annotations/motifler.csv")
syn = read("synthetic/synthetic_index.csv")
multi = read("synthetic/coklu_index.csv")


def load_rgb(rel, max_side=900):
    """Read an image as RGB and shrink it for display. Returns (image, scale)."""
    img = cv2.cvtColor(cv2.imread(str(ROOT / rel)), cv2.COLOR_BGR2RGB)
    s = min(1.0, max_side / max(img.shape[:2]))
    if s < 1:
        img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    return img, s


def credit(rel):
    """Short attribution line for a file: author · licence."""
    c = credits.loc[rel]
    return f"{c['yazar']} · {c['lisans']}"


QUAD = ["x1", "y1", "x2", "y2", "x3", "y3", "x4", "y4"]   # top-left, top-right, bottom-right, bottom-left

# %% [markdown]
# ## 1. What is in the dataset
#
# Turkish names you will meet most often: `dosya` = file, `tur` = type, `kismi` = partial,
# `kilim_grubu` = kilim group (same physical kilim), `sinif` = class, `kaynak` = source/origin,
# `genislik`/`yukseklik` = width/height, `senaryo` = scenario.

# %%
parts = pd.DataFrame({
    "part": ["real: frontal", "real: oblique", "real: partial (kismi)", "synthetic source (rectified)",
             "synthetic perspective images", "synthetic multi-kilim scenes"],
    "images": [(meta.tur == "frontal").sum(), (meta.tur == "oblique").sum(), (meta.tur == "kismi").sum(),
               len(list((ROOT / "synthetic/kaynak").glob("*.jpg"))), len(syn), multi.sahne_id.nunique()],
})
print(f"{len(meta)} real photos of {meta.kilim_grubu.nunique()} distinct kilims; "
      f"{len(corners)} corner annotations; {len(motifs)} motif boxes on {motifs.id.nunique()} kilims")
parts

# %%
syn.groupby(["senaryo", "zorluk"]).size().unstack(fill_value=0).rename_axis(
    index="scenario (senaryo)", columns="difficulty (zorluk)")

# %% [markdown]
# ## 2. Real photographs
#
# One example of each viewpoint type.

# %%
fig, axes = plt.subplots(1, 3, figsize=(15, 5.5))
for ax, kind in zip(axes, ["frontal", "oblique", "kismi"]):
    row = meta[meta.tur == kind].iloc[0]
    img, _ = load_rgb(row.dosya)
    ax.imshow(img)
    ax.set_title(f"{kind}\n{credit(row.dosya)}", fontsize=10)
    ax.axis("off")
plt.tight_layout()
plt.show()

# %% [markdown]
# ## 3. Corner annotations and perspective rectification
#
# Corners are in image pixels, ordered top-left, top-right, bottom-right, bottom-left. They may lie outside the
# image when part of the kilim is out of frame. With four corners, a homography maps the kilim to a flat rectangle.

# %%
def rectify(img, quad, long_side=900):
    """Warp the quadrilateral `quad` (4x2, TL TR BR BL) to an upright rectangle."""
    w = (np.linalg.norm(quad[1] - quad[0]) + np.linalg.norm(quad[2] - quad[3])) / 2
    h = (np.linalg.norm(quad[3] - quad[0]) + np.linalg.norm(quad[2] - quad[1])) / 2
    s = long_side / max(w, h)
    W, H = int(round(w * s)), int(round(h * s))
    M = cv2.getPerspectiveTransform(quad.astype(np.float32),
                                    np.float32([[0, 0], [W - 1, 0], [W - 1, H - 1], [0, H - 1]]))
    return cv2.warpPerspective(img, M, (W, H))


oblique = corners[corners.dosya.str.contains("/oblique/")]
row = oblique.loc[oblique.oneri_hatasi_px.idxmax()]      # a photo whose corners were corrected by hand
img, s = load_rgb(row.dosya, max_side=1400)
quad = row[QUAD].to_numpy(float).reshape(4, 2) * s

fig, axes = plt.subplots(1, 2, figsize=(14, 6))
axes[0].imshow(img)
axes[0].add_patch(plt.Polygon(quad, fill=False, edgecolor="#ffd23f", linewidth=2.5))
axes[0].scatter(*quad.T, c=["#ffffff"] * 4, edgecolors="#1a1410", s=60, zorder=3)
for i, (x, y) in enumerate(quad):
    axes[0].annotate(["TL", "TR", "BR", "BL"][i], (x, y), color="white", fontsize=11, xytext=(6, 6),
                     textcoords="offset points", bbox=dict(boxstyle="round", fc="#1a1410", alpha=.7))
axes[0].set_title(f"Oblique photo with annotated corners\n{credit(row.dosya)}", fontsize=10)
axes[1].imshow(rectify(img, quad))
axes[1].set_title("Rectified with the four corners", fontsize=10)
for ax in axes:
    ax.axis("off")
plt.tight_layout()
plt.show()

# %% [markdown]
# `oneri_hatasi_px` tells you how far the final corners are from the automatic suggestion shown to the annotator.
# A value of 0 means the suggestion was accepted as is. If you benchmark a corner detector, report those rows
# separately, because the ground truth there may lean towards the method that produced the suggestion.

# %%
print("Corner annotations accepted unchanged (oneri_hatasi_px == 0):",
      int((corners.oneri_hatasi_px == 0).sum()), "of", len(corners))

# %% [markdown]
# ## 4. Synthetic perspective set: exact ground truth
#
# Each synthetic image places a rectified kilim (`synthetic/kaynak/`) on a procedural background with a random
# homography. `h11 … h33` map source pixels to synthetic pixels. The annotated corners are the images of the source
# pixel corners `(0, 0)`, `(w-1, 0)`, `(w-1, h-1)`, `(0, h-1)`, so mapping them must reproduce the annotation.

# %%
H = syn[[f"h{i}{j}" for i in (1, 2, 3) for j in (1, 2, 3)]].to_numpy(float).reshape(-1, 3, 3)
w = syn.kaynak_genislik.to_numpy(float) - 1          # last pixel index, not the width
h = syn.kaynak_yukseklik.to_numpy(float) - 1
src = np.stack([np.stack([np.zeros_like(w), np.zeros_like(w), np.ones_like(w)], 1),
                np.stack([w, np.zeros_like(w), np.ones_like(w)], 1),
                np.stack([w, h, np.ones_like(w)], 1),
                np.stack([np.zeros_like(w), h, np.ones_like(w)], 1)], 1)          # (n, 4, 3)
proj = np.einsum("nij,nkj->nki", H, src)
proj = proj[..., :2] / proj[..., 2:]
err = np.abs(proj.reshape(len(syn), 8) - syn[QUAD].to_numpy(float))
print(f"Largest corner error over {len(syn)} synthetic images: {err.max():.3f} px")

# %%
kid = syn.kaynak_id.value_counts().index[0]
rows = syn[syn.kaynak_id == kid].drop_duplicates("senaryo")
fig, axes = plt.subplots(1, len(rows), figsize=(4.2 * len(rows), 4.6))
for ax, (_, r) in zip(np.atleast_1d(axes), rows.iterrows()):
    img, s = load_rgb(r.dosya, max_side=700)
    q = r[QUAD].to_numpy(float).reshape(4, 2) * s
    ax.imshow(img)
    ax.add_patch(plt.Polygon(q, fill=False, edgecolor="#ffd23f", linewidth=2))
    ax.set_xlim(0, img.shape[1]); ax.set_ylim(img.shape[0], 0)
    ax.set_title(f"{r.senaryo} · {r.zorluk}\nvisible corners {r.kose_gorunur}", fontsize=10)
    ax.axis("off")
fig.suptitle(f"Synthetic scenarios from one kilim (source: {credit(rows.iloc[0].kaynak_dosya)})", fontsize=10)
plt.tight_layout()
plt.show()

# %% [markdown]
# The multi-kilim scenes (`synthetic/coklu/`) contain 2-3 kilims each, with corners and bounding boxes per kilim.

# %%
scene = multi[multi.sahne_id == multi.sahne_id.iloc[0]]
img, s = load_rgb(scene.dosya.iloc[0], max_side=1200)
fig, ax = plt.subplots(figsize=(12, 7))
ax.imshow(img)
for _, r in scene.iterrows():
    ax.add_patch(plt.Polygon(r[QUAD].to_numpy(float).reshape(4, 2) * s, fill=False, edgecolor="#ffd23f", linewidth=2))
    ax.add_patch(plt.Rectangle((r.bbox_x * s, r.bbox_y * s), r.bbox_w * s, r.bbox_h * s, fill=False,
                               edgecolor="white", linestyle="--", linewidth=1.2))
ax.set_title(f"{scene.sahne_id.iloc[0]}: {len(scene)} kilims · corners (yellow) and bounding boxes (dashed)", fontsize=10)
ax.axis("off")
plt.show()

# %% [markdown]
# ## 5. Motif boxes
#
# 503 boxes on 21 rectified kilims. Class names are Turkish; the English names below follow common usage in kilim
# literature. The dataset labels shapes only: motif meanings differ by region and weaver.

# %%
EN = {"kupe": "earring", "kocboynuzu": "ram's horn", "el_parmak_tarak": "hand, finger, comb", "goz": "eye",
      "akrep": "scorpion", "cengel": "hook", "yildiz": "star", "kurt_agzi": "wolf's mouth",
      "hayat_agaci": "tree of life", "elibelinde": "hands on hips", "muska": "amulet", "hac": "cross",
      "su_yolu": "running water", "diger": "other"}
per_class = motifs.groupby("sinif").agg(boxes=("id", "size"), kilims=("id", "nunique")).sort_values("boxes")

fig, ax = plt.subplots(figsize=(8, 5.5))
ax.barh([f"{EN[c]} ({c})" for c in per_class.index], per_class.boxes, color="#a3361f", height=0.6)
ax.set_xlabel("Boxes")
ax.set_title("Motif boxes per class (long-tailed)", loc="left", fontsize=12)
ax.grid(axis="x", color="#dddddd", linewidth=0.8)
ax.set_axisbelow(True)
for side in ("top", "right", "left"):
    ax.spines[side].set_visible(False)
plt.tight_layout()
plt.show()
per_class.sort_values("boxes", ascending=False).assign(english=lambda d: d.index.map(EN))

# %%
# The kilim with the most different classes, boxes coloured by class
k = motifs.groupby("dosya").sinif.nunique().idxmax()
boxes = motifs[motifs.dosya == k]
img, s = load_rgb(k, max_side=1100)
present = boxes.sinif.value_counts().index.tolist()
colours = dict(zip(present, plt.cm.tab10.colors))

fig, ax = plt.subplots(figsize=(9, 11))
ax.imshow(img)
for _, b in boxes.iterrows():
    ax.add_patch(plt.Rectangle((b.x * s, b.y * s), b.w * s, b.h * s, fill=False,
                               edgecolor=colours.get(b.sinif, "white"), linewidth=2))
handles = [plt.Line2D([], [], color=colours[c], linewidth=3, label=f"{EN[c]} ({c}) · {n}")
           for c, n in boxes.sinif.value_counts().items() if c in colours]
ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(1.01, 1), frameon=False, fontsize=10)
ax.set_title(f"Motif boxes on a rectified kilim\n{credit(k)}", fontsize=10)
ax.axis("off")
plt.tight_layout()
plt.show()

# %% [markdown]
# ## 6. Splitting without leakage
#
# Several photos show the same physical kilim, and every synthetic image comes from one source kilim.
# Split by `kilim_grubu` (kilim group), never by image; otherwise the test set contains kilims seen in training.

# %%
from sklearn.model_selection import GroupKFold

gkf = GroupKFold(n_splits=5)
for fold, (tr, te) in enumerate(gkf.split(meta, groups=meta.kilim_grubu)):
    overlap = set(meta.kilim_grubu.iloc[tr]) & set(meta.kilim_grubu.iloc[te])
    print(f"fold {fold}: {len(tr)} train / {len(te)} test photos · shared kilims: {len(overlap)}")

shared = meta.groupby("kilim_grubu").size()
print(f"\nKilims photographed more than once: {(shared > 1).sum()} "
      f"(e.g. {shared[shared > 1].index[:3].tolist()})")

# %% [markdown]
# ## 7. A small classical baseline for motif classification
#
# Crop every box, describe it with HOG (histogram of oriented gradients) plus a coarse colour histogram, and
# classify with k-nearest neighbours. Folds are grouped by kilim, so the model is always tested on kilims it has
# not seen. Expect a modest score: some classes occur on only one or two kilims and change shape from kilim to kilim.

# %%
from skimage.feature import hog
from sklearn.metrics import accuracy_score, f1_score
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

cache, X, y, groups = {}, [], [], []
for _, b in motifs.iterrows():
    if b.dosya not in cache:
        cache[b.dosya] = cv2.imread(str(ROOT / b.dosya))
    crop = cache[b.dosya][b.y:b.y + b.h, b.x:b.x + b.w]
    if crop.size == 0:
        continue
    patch = cv2.resize(crop, (48, 48), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    f_hog = hog(gray, orientations=9, pixels_per_cell=(8, 8), cells_per_block=(2, 2))
    lab = cv2.cvtColor(patch, cv2.COLOR_BGR2LAB)
    f_col = cv2.calcHist([lab], [1, 2], None, [4, 4], [0, 256, 0, 256]).ravel()
    X.append(np.concatenate([f_hog, f_col / f_col.sum()]))
    y.append(b.sinif)
    groups.append(b.id)
X, y, groups = np.array(X), np.array(y), np.array(groups)

pred = np.empty_like(y)
for tr, te in GroupKFold(n_splits=5).split(X, y, groups):
    model = make_pipeline(StandardScaler(), KNeighborsClassifier(n_neighbors=3, weights="distance"))
    model.fit(X[tr], y[tr])
    pred[te] = model.predict(X[te])

majority = Counter(y).most_common(1)[0][1] / len(y)
print(f"{len(y)} boxes, {len(set(y))} classes, grouped 5-fold CV by kilim")
print(f"k-NN accuracy {accuracy_score(y, pred):.1%} · macro-F1 {f1_score(y, pred, average='macro'):.2f} "
      f"· majority-class baseline {majority:.1%}")

# %%
report = pd.DataFrame({"class": sorted(set(y))})
report["english"] = report["class"].map(EN)
report["boxes"] = report["class"].map(Counter(y))
report["kilims"] = report["class"].map(motifs.groupby("sinif").id.nunique())
report["F1"] = f1_score(y, pred, labels=report["class"], average=None).round(2)
report.sort_values("boxes", ascending=False)

# %% [markdown]
# ## Where to go next
#
# - **Corner detection:** train or tune on `synthetic/` (exact corners, four scenarios and three difficulty levels)
#   and test on the real `frontal`/`oblique` annotations.
# - **Motif detection:** the boxes are on rectified images, so a detector can be trained without perspective
#   effects. Few-shot methods suit the long tail.
# - **Colour:** rectified kilims are a good test bed for palette extraction and colour quantization.
#
# The project that produced this dataset uses classical image processing end to end (perspective correction,
# frequency-domain filtering, Lab K-means, morphology, k-NN motif recognition) and presents the result as a
# virtual museum with sourced motif interpretations:
# [code](https://github.com/fatmanurkaragozz/Motifin-Dili) ·
# [museum](https://fatmanurkaragozz.github.io/Motifin-Dili/).
#
# **Citation:** Fatma Nur Karagöz, "Motifin Dili: Anatolian Kilim Images", Kaggle, 2026.
# Please also credit the photographers listed in `CREDITS.csv`.
