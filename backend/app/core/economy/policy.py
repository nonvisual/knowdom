from dataclasses import dataclass
from typing import Literal

from app.core.practice import SideMinutes

PracticeMaterial = Literal["new", "mixed", "review"]
_LEGACY_SIDE_BASE_COINS: dict[SideMinutes, int] = {5: 2, 10: 5}
EMBER_POLICY_VERSION = 4
STARTER_POLICY_VERSION = 5
STARTER_COINS = 5
EmberBonus = Literal["none", "improved", "perfect"]


@dataclass(frozen=True)
class MissionPerformance:
    """Count incorrect submissions per answered question, without scoring help."""

    mistakes: int
    questions: int

    def __post_init__(self) -> None:
        if self.mistakes < 0 or self.questions < 1:
            raise ValueError("Mission performance requires at least one answered question.")


@dataclass(frozen=True)
class EmberAward:
    amount: int
    bonus: EmberBonus = "none"
    bonus_coins: int = 0


@dataclass(frozen=True)
class RewardPolicy:
    version: int = 1
    starter_coins: int = 100
    first_mission_coins: int = 10
    later_mission_coins: int = 5
    perfect_bonus_percent: int = 50
    one_mistake_bonus_percent: int = 10
    daily_mission_cap: int = 40

    def __post_init__(self) -> None:
        starter = STARTER_COINS if self.version == STARTER_POLICY_VERSION else 100
        terms = (
            self.starter_coins, self.first_mission_coins, self.later_mission_coins,
            self.perfect_bonus_percent, self.one_mistake_bonus_percent, self.daily_mission_cap,
        )
        if (type(self.version) is not int or self.version not in (1, 2, 3, EMBER_POLICY_VERSION, STARTER_POLICY_VERSION)
                or any(type(term) is not int for term in terms) or terms != (starter, 10, 5, 50, 10, 40)):
            raise ValueError("Reward policy terms do not match an approved version.")

    def mission_reward(
        self, *, sequence: int, mistakes: int, earned_today: int, material: PracticeMaterial | None = None,
        side_minutes: SideMinutes | None = None,
    ) -> int:
        if type(sequence) is not int or sequence < 1:
            raise ValueError("Mission sequence must be a positive integer.")
        if type(mistakes) is not int or mistakes < 0:
            raise ValueError("Mistakes must be a nonnegative integer.")
        if not 0 <= earned_today <= self.daily_mission_cap:
            raise ValueError("Recorded mission earnings are outside the daily cap.")
        if self.version == 3 and material is None and side_minutes in _LEGACY_SIDE_BASE_COINS:
            base = _LEGACY_SIDE_BASE_COINS[side_minutes]
        elif self.version == 2 and side_minutes is None and material in ("new", "mixed", "review"):
            base = {"new": self.first_mission_coins, "mixed": 7, "review": self.later_mission_coins}[material]
        elif self.version == 1 and material is None and side_minutes is None:
            base = self.first_mission_coins if sequence == 1 else self.later_mission_coins
        else:
            raise ValueError("Mission reward basis does not match the policy version.")
        bonus = (self.perfect_bonus_percent, self.one_mistake_bonus_percent)
        percent = bonus[mistakes] if mistakes < len(bonus) else 0
        rounded = (base * (100 + percent) + 50) // 100
        return min(rounded, self.daily_mission_cap - earned_today)

    def _ember_budget(self, earned_today: int) -> int:
        if self.version != EMBER_POLICY_VERSION or not 0 <= earned_today <= self.daily_mission_cap:
            raise ValueError("Invalid Ember reward policy or recorded daily earnings.")
        return self.daily_mission_cap - earned_today

    def side_ember_award(self, *, completed_sides: int, earned_today: int) -> EmberAward:
        if completed_sides < 0:
            raise ValueError("Completed side count must be nonnegative.")
        return EmberAward(min((5, 3, 1)[min(completed_sides, 2)], self._ember_budget(earned_today)))

    def main_ember_award(
        self, *, current: MissionPerformance, previous: MissionPerformance | None, earned_today: int,
    ) -> EmberAward:
        budget = self._ember_budget(earned_today)
        improved = (previous is not None
                    and current.mistakes * previous.questions < previous.mistakes * current.questions)
        bonus: EmberBonus = "improved" if improved else "perfect" if current.mistakes == 0 else "none"
        base = min(self.first_mission_coins, budget)
        bonus_coins = min({"improved": 3, "perfect": 2, "none": 0}[bonus], budget - base)
        return EmberAward(base + bonus_coins, bonus if bonus_coins else "none", bonus_coins)


def compensation_amount(requested_debit: int, balance: int) -> int:
    if type(requested_debit) is not int or requested_debit <= 0:
        raise ValueError("Compensation must request a positive whole-coin debit.")
    return -min(requested_debit, balance)
