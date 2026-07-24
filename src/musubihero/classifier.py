"""Field models (TF-IDF + LogisticRegression) plus a stacked meta-classifier."""

from __future__ import annotations

import pickle
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from musubihero.paths import DATA_DIR


FIELD_NAMES = ("body", "from", "subject", "urls")


def _vectorizer_for(field: str) -> TfidfVectorizer:
    # Short fields: no English stopword list (emails/URLs are not English prose).
    if field in ("from", "urls"):
        return TfidfVectorizer(
            stop_words=None,
            ngram_range=(1, 2),
            min_df=1,
            token_pattern=r"(?u)\b\w[\w.@/-]*\w\b|\b\w\b",
            analyzer="word",
        )
    if field == "subject":
        return TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            min_df=1,
            analyzer="word",
        )
    return TfidfVectorizer(
        stop_words="english",
        ngram_range=(1, 3),
        min_df=1,
        analyzer="word",
    )


def _clf() -> LogisticRegression:
    return LogisticRegression(
        class_weight="balanced",
        max_iter=1000,
        solver="lbfgs",
    )


def _junk_proba(model, vectorizer, text: str) -> float:
    if not text or model is None or vectorizer is None:
        return 0.0
    try:
        proba = model.predict_proba(vectorizer.transform([text]))[0]
    except ValueError:
        return 0.0
    # classes_ may be [False, True] or [True, False]
    classes = list(model.classes_)
    if True in classes:
        return float(proba[classes.index(True)])
    if 1 in classes:
        return float(proba[classes.index(1)])
    return 0.0


def _urls_proba(model, vectorizer, urls: Sequence[str]) -> Tuple[float, float]:
    """Return (mean_junk_proba, max_junk_proba) across URLs."""
    if not urls or model is None or vectorizer is None:
        return 0.0, 0.0
    probs = [_junk_proba(model, vectorizer, u) for u in urls]
    if not probs:
        return 0.0, 0.0
    return float(np.mean(probs)), float(np.max(probs))


class junknotjunk:
    def __init__(self, musubi_id: str):
        self.musubi_id = musubi_id
        self.body_nb = self.body_vc = None
        self.from_nb = self.from_vc = None
        self.sub_nb = self.sub_vc = None
        self.urls_nb = self.urls_vc = None
        self.meta_clf = None
        self.reload()

    def _path(self, suffix: str) -> Path:
        return DATA_DIR / f"{self.musubi_id}_{suffix}"

    def reload(self) -> None:
        self.body_nb = pickle.load(open(self._path("body.class.pkl"), "rb"))
        self.body_vc = pickle.load(open(self._path("body.vector.pkl"), "rb"))
        self.from_nb = pickle.load(open(self._path("from.class.pkl"), "rb"))
        self.from_vc = pickle.load(open(self._path("from.vector.pkl"), "rb"))
        self.sub_nb = pickle.load(open(self._path("subject.class.pkl"), "rb"))
        self.sub_vc = pickle.load(open(self._path("subject.vector.pkl"), "rb"))
        self.urls_nb = pickle.load(open(self._path("urls.class.pkl"), "rb"))
        self.urls_vc = pickle.load(open(self._path("urls.vector.pkl"), "rb"))
        meta_path = self._path("meta.class.pkl")
        if meta_path.exists():
            self.meta_clf = pickle.load(open(meta_path, "rb"))
        else:
            self.meta_clf = None

    def base_probs(self, email_dict: Dict[str, Any]) -> Dict[str, float]:
        body_p = _junk_proba(self.body_nb, self.body_vc, email_dict.get("body") or "")
        from_p = _junk_proba(self.from_nb, self.from_vc, email_dict.get("from") or "")
        sub_p = _junk_proba(self.sub_nb, self.sub_vc, email_dict.get("subject") or "")
        url_mean, url_max = _urls_proba(
            self.urls_nb, self.urls_vc, email_dict.get("urls") or []
        )
        return {
            "body": body_p,
            "from": from_p,
            "sub": sub_p,
            "urls_mean": url_mean,
            "urls_max": url_max,
        }

    def get_junk_stats(self, email_dict: Dict[str, Any]) -> Dict[str, Any]:
        probs = self.base_probs(email_dict)
        features = np.array(
            [
                [
                    probs["body"],
                    probs["from"],
                    probs["sub"],
                    probs["urls_mean"],
                    probs["urls_max"],
                ]
            ]
        )

        if self.meta_clf is not None:
            proba_row = self.meta_clf.predict_proba(features)[0]
            classes = list(self.meta_clf.classes_)
            if True in classes:
                meta_p = float(proba_row[classes.index(True)])
            elif 1 in classes:
                meta_p = float(proba_row[classes.index(1)])
            else:
                meta_p = float(proba_row[-1])
            is_junk = bool(self.meta_clf.predict(features)[0])
        else:
            # Fallback if meta missing: average of base probs
            meta_p = float(
                np.mean(
                    [probs["body"], probs["from"], probs["sub"], probs["urls_mean"]]
                )
            )
            is_junk = meta_p >= 0.5

        return {
            "body": probs["body"],
            "from": probs["from"],
            "sub": probs["sub"],
            "urls": probs["urls_mean"],
            "urls_max": probs["urls_max"],
            "meta": meta_p,
            "total": meta_p,
            "is_junk": is_junk,
        }


class bayes_training:
    """Train field models + meta classifier. Name kept for puller compatibility."""

    def __init__(self, emails_listodict: List[Dict[str, Any]]):
        if not emails_listodict:
            raise ValueError("No training emails provided")

        self.musubi_id = emails_listodict[0]["aid"]
        self.email_dict = emails_listodict
        DATA_DIR.mkdir(parents=True, exist_ok=True)

        self.field_data: Dict[str, List[str]] = {f: [] for f in FIELD_NAMES}
        self.field_labels: Dict[str, List[bool]] = {f: [] for f in FIELD_NAMES}

        for mail_data in self.email_dict:
            label = bool(mail_data["junk_bool"])
            if mail_data.get("from"):
                self.field_labels["from"].append(label)
                self.field_data["from"].append(mail_data["from"])
            if mail_data.get("body"):
                self.field_labels["body"].append(label)
                self.field_data["body"].append(mail_data["body"])
            if mail_data.get("subject"):
                self.field_labels["subject"].append(label)
                self.field_data["subject"].append(mail_data["subject"])
            for url in mail_data.get("urls") or []:
                self.field_labels["urls"].append(label)
                self.field_data["urls"].append(url)

        self.models: Dict[str, Any] = {}
        self.vectorizers: Dict[str, Any] = {}
        for field in FIELD_NAMES:
            self.train_classifier(field)

        self.train_meta()

    def train_classifier(self, emailfield: str) -> None:
        if emailfield not in FIELD_NAMES:
            raise ValueError(f"Error: {emailfield} not valid")

        X_train = self.field_data[emailfield]
        y_train_label = self.field_labels[emailfield]
        if len(X_train) < 2 or len(set(y_train_label)) < 2:
            # Not enough variety — fit a trivial model on whatever we have
            if len(X_train) == 0:
                X_train = ["placeholder"]
                y_train_label = [False]
            elif len(set(y_train_label)) < 2:
                # duplicate opposite label so LogisticRegression can fit
                X_train = list(X_train) + ["__musubi_opposite_placeholder__"]
                y_train_label = list(y_train_label) + [not y_train_label[0]]

        vectorizer = _vectorizer_for(emailfield)
        dtm = vectorizer.fit_transform(X_train)
        model = _clf().fit(dtm, y_train_label)

        cls_filename = DATA_DIR / f"{self.musubi_id}_{emailfield}.class.pkl"
        vect_filename = DATA_DIR / f"{self.musubi_id}_{emailfield}.vector.pkl"
        pickle.dump(model, open(cls_filename, "wb"))
        pickle.dump(vectorizer, open(vect_filename, "wb"))
        self.models[emailfield] = model
        self.vectorizers[emailfield] = vectorizer

    def train_meta(self) -> None:
        X_meta: List[List[float]] = []
        y_meta: List[bool] = []

        for mail in self.email_dict:
            body_p = _junk_proba(
                self.models["body"], self.vectorizers["body"], mail.get("body") or ""
            )
            from_p = _junk_proba(
                self.models["from"], self.vectorizers["from"], mail.get("from") or ""
            )
            sub_p = _junk_proba(
                self.models["subject"],
                self.vectorizers["subject"],
                mail.get("subject") or "",
            )
            url_mean, url_max = _urls_proba(
                self.models["urls"], self.vectorizers["urls"], mail.get("urls") or []
            )
            X_meta.append([body_p, from_p, sub_p, url_mean, url_max])
            y_meta.append(bool(mail["junk_bool"]))

        if len(set(y_meta)) < 2:
            # cannot train meta meaningfully
            return

        meta = _clf().fit(np.array(X_meta), y_meta)
        pickle.dump(meta, open(DATA_DIR / f"{self.musubi_id}_meta.class.pkl", "wb"))
