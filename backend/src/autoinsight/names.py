"""Plain names for everything the engine reports by code.

The screens get these from the API and the report uses them directly, so both say the same thing.
"""

MODELS = {
    "baseline": "Baseline",
    "linear": "Linear regression",
    "logistic": "Logistic regression",
    "random_forest": "Random forest",
    "lightgbm": "LightGBM",
}

METRICS = {
    "rmse": ("RMSE", "The typical size of an error. Large errors count for more."),
    "mae": ("MAE", "The average size of an error."),
    "r2": (
        "R²",
        "How much of the variation is explained. 1 is perfect, and 0 is no better than always "
        "guessing the average.",
    ),
    "roc_auc": (
        "ROC AUC",
        "How well the model ranks the classes. 1 is perfect, and 0.5 is a coin toss.",
    ),
    "log_loss": (
        "Log loss",
        "How far off the predicted chances are. Confident mistakes cost the most.",
    ),
    "accuracy": ("Accuracy", "The share of rows predicted correctly."),
    "macro_f1": (
        "Macro F1",
        "Balances missed cases and false alarms, with every class counting equally.",
    ),
}

CHECKS = {
    "redundant_columns": ("Columns that repeat others", "Can the model be fitted at all?"),
    "shape": ("Curved relationship", "Is the relationship a straight line?"),
    "spread": ("Uneven noise", "Are the errors the same size everywhere?"),
    "time": ("Errors linked over time", "Does one error help to predict the next?"),
    "influence": ("A few rows decide the result", "Would a few rows change the answer?"),
    "normality": ("Errors are not bell-shaped", "Do the errors follow a normal curve?"),
    "collinearity": ("Columns that overlap", "Do columns carry the same information?"),
}

SPLITS = {
    "random": "Rows were split at random.",
    "group": "Rows were split by group, so one group is never in both training and scoring.",
    "time": "Rows were split by time, so models always train on the past and predict the future.",
}


def for_screens() -> dict:
    return {
        "models": MODELS,
        "metrics": {code: {"name": name, "help": text} for code, (name, text) in METRICS.items()},
        "checks": {
            code: {"name": name, "question": question} for code, (name, question) in CHECKS.items()
        },
        "splits": SPLITS,
    }
