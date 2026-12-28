from dataclasses import dataclass
from typing import Literal

from app.core.practice import SideMinutes

PracticeMaterial = Literal["new", "mixed", "review"]
SIDE_BASE_COINS: dict[SideMinutes, int] = {5: 2, 10: 5}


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
        terms = (
            self.starter_coins, self.first_mission_coins, self.later_mission_coins,
            self.perfect_bonus_percent, self.one_mistake_bonus_percent, self.daily_mission_cap,
        )
        if (type(self.version) is not int or self.version not in (1, 2, 3)
                or any(type(term) is not int for term in terms) or terms != (100, 10, 5, 50, 10, 40)):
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
        if self.version == 3 and material is None and side_minutes in SIDE_BASE_COINS:
            base = SIDE_BASE_COINS[side_minutes]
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


def compensation_amount(requested_debit: int, balance: int) -> int:
    if type(requested_debit) is not int or requested_debit <= 0:
        raise ValueError("Compensation must request a positive whole-coin debit.")
    return -min(requested_debit, balance)
