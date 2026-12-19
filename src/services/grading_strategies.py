"""Grading Strategy implementations for objective and written questions."""
import math


class GradingStrategy:
    requires_manual_grading = False

    def score(self, selected, answer_key, points):
        raise NotImplementedError


class SingleChoiceStrategy(GradingStrategy):
    def score(self, selected, answer_key, points):
        correct = isinstance(selected, list) and len(selected) == 1 and selected == answer_key
        return float(points) if correct else 0.0


class MultiSelectStrategy(GradingStrategy):
    def score(self, selected, answer_key, points):
        correct = (isinstance(selected, list) and len(selected) == len(set(selected))
                   and set(selected) == set(answer_key))
        return float(points) if correct else 0.0


class BooleanStrategy(SingleChoiceStrategy):
    """Boolean items use the same exact single-selection rule as single choice."""


class WrittenResponseStrategy(GradingStrategy):
    requires_manual_grading = True

    def score(self, selected, answer_key, points):
        return None

    @staticmethod
    def validate_score(value, maximum):
        try:
            score = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError('Enter a valid score.') from exc
        if not math.isfinite(score) or score < 0 or score > float(maximum):
            raise ValueError('Score out of range.')
        return score


STRATEGIES = {
    'single': SingleChoiceStrategy,
    'multi': MultiSelectStrategy,
    'boolean': BooleanStrategy,
    'written': WrittenResponseStrategy,
}


def strategy_for(question_type):
    try:
        return STRATEGIES[question_type]()
    except KeyError as exc:
        raise ValueError(f'Unsupported question type: {question_type}') from exc
