"""Compare a local three-label BERT classifier and SnowNLP on a labeled JSONL test set."""
import argparse
import json
from pathlib import Path

from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from snownlp import SnowNLP

LABELS = ["negative", "neutral", "positive"]


def read_test_set(path):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    texts = [" ".join(row["text"].split()) for row in rows]
    if not rows or any(not text for text in texts) or len(set(texts)) != len(texts):
        raise ValueError("测试集必须非空，且不得包含空短评或重复短评。")
    if {row["label"] for row in rows} != set(LABELS):
        raise ValueError("测试集必须覆盖 negative、neutral、positive 三类。")
    return texts, [row["label"] for row in rows]


def metrics(labels, predictions):
    return {"accuracy": accuracy_score(labels, predictions),
            "classification_report": classification_report(labels, predictions, labels=LABELS,
                                                           output_dict=True, zero_division=0),
            "label_order": LABELS,
            "confusion_matrix": confusion_matrix(labels, predictions, labels=LABELS).tolist()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("test_set", type=Path)
    parser.add_argument("--checkpoint", type=Path, help="Local BERT sequence classification checkpoint")
    parser.add_argument("--label-map", type=Path, help="JSON mapping checkpoint labels to negative/neutral/positive")
    args = parser.parse_args()
    if bool(args.checkpoint) != bool(args.label_map):
        parser.error("--checkpoint and --label-map must be supplied together")
    texts, labels = read_test_set(args.test_set)
    scores = [SnowNLP(text).sentiments for text in texts]
    output = {"sample_count": len(texts), "snownlp": metrics(
        labels, ["positive" if score > .6 else "negative" if score < .4 else "neutral" for score in scores])}
    if args.checkpoint:
        from transformers import AutoModelForSequenceClassification, AutoTokenizer, pipeline

        checkpoint = str(args.checkpoint.resolve())
        label_map = json.loads(args.label_map.read_text(encoding="utf-8"))
        model = AutoModelForSequenceClassification.from_pretrained(checkpoint, local_files_only=True)
        if set(label_map) != set(model.config.id2label.values()) or sorted(label_map.values()) != sorted(LABELS):
            parser.error("The model and label map must cover all three labels.")
        tokenizer = AutoTokenizer.from_pretrained(checkpoint, local_files_only=True)
        predict = pipeline("text-classification", model=model, tokenizer=tokenizer, device=-1)
        predictions = predict(texts, truncation=True, max_length=256, batch_size=8)
        output["bert"] = metrics(labels, [label_map[prediction["label"]] for prediction in predictions])
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
