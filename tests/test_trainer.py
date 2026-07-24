import json

from musubihero.classifier import bayes_training
from musubihero.paths import DATA_DIR

training_json = DATA_DIR / "parkertest.json"


def main():
    with open(training_json, "r") as jt:
        training_emails = json.load(jt)

    bayes_training(training_emails)


if __name__ == "__main__":
    main()
