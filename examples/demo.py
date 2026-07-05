"""Smoke demo: drive the switch_door_patrol scenario and render each step.

Run with:  uv run python examples/demo.py
"""

from __future__ import annotations

from gridlab.config.loader import load_bundled_scenario
from gridlab.core.actions import Action, ActionType
from gridlab.core.environment import Environment
from gridlab.render import ascii as ascii_render
from gridlab.render import language as language_render

SOLUTION = [ActionType.MOVE_EAST] * 5


def main() -> None:
    env = Environment(load_bundled_scenario("switch_door_patrol"))
    result = env.reset()
    previous = result.observation
    print(ascii_render.render(result.observation))
    print()

    for action_type in SOLUTION:
        result = env.step(Action.of(action_type))
        print(f"=== action: {action_type.value}  reward={result.reward}  "
              f"terminated={result.terminated} ===")
        print(ascii_render.render(result.observation))
        print(language_render.render(result.observation, previous=previous))
        print()
        previous = result.observation
        if result.terminated or result.truncated:
            break

    print(f"success={env.metrics.success}  actions={env.metrics.action_count}  "
          f"cumulative_reward={env.metrics.cumulative_reward}")


if __name__ == "__main__":
    main()
