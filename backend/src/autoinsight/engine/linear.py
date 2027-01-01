"""The companion model: ordinary least squares on the development rows.

The classical tests only make sense for this kind of model. They say nothing about a random
forest or LightGBM, so every screen must label their results as being about this model.
"""

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from scipy.linalg import qr

RARE_LEVEL = 10  # categories with fewer rows than this are joined into one
MAX_LEVELS = 30


@dataclass(frozen=True)
class Design:
    """A target and the columns that explain it. An intercept is added when fitting."""

    y: np.ndarray
    X: pd.DataFrame
    groups: dict[str, str]  # column in X -> column in the user's table
    numeric: list[str]  # columns in X that hold amounts, so a curve makes sense
    weights: np.ndarray | None = None

    def fit(self):
        """Fit by least squares. With weights, both sides are scaled so that OLS applies."""
        exog = np.column_stack([np.ones(len(self.y)), self.X.to_numpy()])
        if self.weights is None:
            return sm.OLS(self.y, exog).fit()
        root = np.sqrt(self.weights)
        return sm.OLS(self.y * root, exog * root[:, None]).fit()

    def add(self, columns: dict[str, np.ndarray], group_of: dict[str, str]) -> "Design":
        extra = pd.DataFrame(columns, index=self.X.index)
        return replace(
            self, X=pd.concat([self.X, extra], axis=1), groups={**self.groups, **group_of}
        )

    def extend(self, columns: dict[str, np.ndarray]) -> "Design":
        """Add columns for a test, leaving out any that say nothing new."""
        larger = self.add(columns, {name: name for name in columns})
        return larger.drop([name for name in redundant_columns(larger) if name in columns])

    def drop(self, columns: list[str]) -> "Design":
        return replace(
            self,
            X=self.X.drop(columns=columns),
            groups={name: group for name, group in self.groups.items() if name not in columns},
            numeric=[name for name in self.numeric if name not in columns],
        )

    def take(self, keep: np.ndarray) -> "Design":
        weights = None if self.weights is None else self.weights[keep]
        return replace(self, y=self.y[keep], X=self.X.iloc[keep], weights=weights)


def fits_exactly(design: Design) -> bool:
    """True when there are no errors left to test."""
    return bool(np.ptp(design.fit().resid) <= 1e-9 * max(np.ptp(design.y), 1e-300))


@dataclass(frozen=True)
class Influence:
    """How unusual each row is, and how hard it pulls on the line."""

    leverage: np.ndarray  # how far the row's columns are from the average row
    outside_residual: np.ndarray  # its error, judged by a model that never saw the row
    cooks_distance: np.ndarray
    dffits: np.ndarray


def influence(fitted) -> Influence:
    """Textbook formulas that need one fit, instead of refitting once per row."""
    n, count = fitted.model.exog.shape
    basis = np.linalg.qr(fitted.model.exog)[0]
    leverage = np.minimum((basis**2).sum(axis=1), 1 - 1e-12)
    inside = fitted.resid / np.sqrt(fitted.mse_resid * (1 - leverage))
    room = np.maximum(n - count - inside**2, 1e-12)
    outside = inside * np.sqrt((n - count - 1) / room)
    pull = leverage / (1 - leverage)
    return Influence(leverage, outside, inside**2 * pull / count, outside * np.sqrt(pull))


def robust_covariance(fitted) -> np.ndarray:
    """HC3: uncertainty of the coefficients without assuming that the noise is even."""
    basis, R = np.linalg.qr(fitted.model.exog)
    leverage = (basis**2).sum(axis=1)
    # A row with leverage 1 is always fitted exactly, so it says nothing about the noise.
    free = leverage < 1 - 1e-8
    scaled = np.where(free, fitted.resid / np.where(free, 1 - leverage, 1), 0)
    half = np.linalg.solve(R, (basis * scaled[:, None]).T)
    return half @ half.T


def added_column_tests(design: Design, candidates: list[np.ndarray]) -> list[tuple[float, float]]:
    """Would adding these columns explain anything the model missed? One answer per candidate.

    Each candidate is tried alone, and can be several columns that are judged together. The result
    is the same as refitting the larger model and testing the new columns with HC3 errors, but the
    original model is solved only once. Gives the F statistic and the p-value.
    """
    exog = np.column_stack([np.ones(len(design.y)), design.X.to_numpy()])
    root = np.ones(len(design.y)) if design.weights is None else np.sqrt(design.weights)
    basis = np.linalg.qr(exog * root[:, None])[0]
    target = design.y * root
    residuals = target - basis @ (basis.T @ target)
    leverage = (basis**2).sum(axis=1)

    results = []
    for columns in candidates:
        columns = columns.reshape(len(root), -1) * root[:, None]
        new = columns - basis @ (basis.T @ columns)  # what the model does not already contain
        size = np.linalg.norm(columns, axis=0)
        new = new[:, np.linalg.norm(new, axis=0) > 1e-7 * np.maximum(size, 1e-300)]
        if new.shape[1]:
            new = new / np.linalg.norm(new, axis=0)
            values, vectors = np.linalg.eigh(new.T @ new)
            kept = values > 1e-10
            new = new @ vectors[:, kept] / np.sqrt(values[kept])  # at right angles, length 1
        count = new.shape[1]
        spare = len(root) - exog.shape[1] - count
        if count == 0 or spare < 1:
            results.append((0.0, 1.0))
            continue
        effect = new.T @ residuals
        pull = leverage + (new**2).sum(axis=1)
        free = pull < 1 - 1e-8  # as in robust_covariance
        scaled = np.where(free, (residuals - new @ effect) / np.where(free, 1 - pull, 1), 0)
        half = new * scaled[:, None]
        statistic = float(effect @ np.linalg.pinv(half.T @ half, hermitian=True) @ effect) / count
        results.append((statistic, float(stats.f.sf(statistic, count, spare))))
    return results


def build_design(features: pd.DataFrame, target: np.ndarray) -> Design:
    """Numbers are centred and scaled. Each category becomes yes/no columns, with one left out.

    Keeping every category next to an intercept would make the columns add up to a constant, and
    the model could not be solved.
    """
    columns: dict[str, np.ndarray] = {}
    groups: dict[str, str] = {}
    numeric = []
    for name in features:
        values = features[name]
        if values.dtype == "float64":
            missing = values.isna().to_numpy()
            if missing.all():
                continue
            filled = values.fillna(values.median()).to_numpy()
            spread = filled.std()
            if spread > 0:
                columns[name] = (filled - filled.mean()) / spread
                groups[name] = name
                numeric.append(name)
            if RARE_LEVEL <= missing.sum() <= len(missing) - RARE_LEVEL:
                label = f"{name} is missing"
                columns[label], groups[label] = missing.astype(float), label
            continue
        levels = values.fillna("(missing)").astype(str)
        counts = levels.value_counts()
        kept = [level for level in counts.index[:MAX_LEVELS] if counts[level] >= RARE_LEVEL]
        # The most common level is the one left out, so the others are compared with it.
        for level in kept[1:]:
            label = f"{name} = {level}"
            columns[label], groups[label] = (levels == level).to_numpy(dtype=float), name
        rare = ~levels.isin(kept).to_numpy()
        if kept and rare.sum() >= RARE_LEVEL:
            label = f"{name} = (other)"
            columns[label], groups[label] = rare.astype(float), name
    return Design(
        y=np.asarray(target, dtype=float),
        X=pd.DataFrame(columns, index=range(len(features))),
        groups=groups,
        numeric=numeric,
    )


def redundant_columns(design: Design) -> list[str]:
    """Columns that the earlier ones already determine exactly."""
    if design.X.empty:
        return []
    centred = design.X.to_numpy() - design.X.to_numpy().mean(axis=0)
    scale = np.linalg.norm(centred, axis=0)
    redundant = [name for name, size in zip(design.X, scale, strict=True) if size < 1e-9]
    names = [name for name in design.X if name not in redundant]
    if not names:
        return redundant
    R = qr(centred[:, scale >= 1e-9] / scale[scale >= 1e-9], mode="r")[0]
    # Without pivoting, a diagonal near zero means: nothing new compared with columns before it.
    diagonal = np.zeros(len(names))
    size = min(R.shape)
    diagonal[:size] = np.abs(np.diag(R))[:size]
    return redundant + [name for name, value in zip(names, diagonal, strict=True) if value < 1e-7]


def cross_validated_error(design: Design, *, log_target: bool = False, folds: int = 5) -> float:
    """Typical prediction error on rows the model did not see, in the target's own units."""
    X = np.column_stack([np.ones(len(design.y)), design.X.to_numpy()])
    y = np.log(design.y) if log_target else design.y
    part = np.random.default_rng(0).permutation(len(y)) % folds
    errors = np.empty(len(y))
    for number in range(folds):
        train, score = part != number, part == number
        beta = np.linalg.lstsq(X[train], y[train], rcond=None)[0]
        guess = X[score] @ beta
        if log_target:
            # Undoing a log gives a middle value, not an average. This factor corrects for it.
            guess = np.exp(guess) * np.exp(y[train] - X[train] @ beta).mean()
        errors[score] = design.y[score] - guess
    return float(np.sqrt(np.mean(errors**2)))
