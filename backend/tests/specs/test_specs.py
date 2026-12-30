from pathlib import Path

from pytest_bdd import scenarios

SPECS = Path(__file__).parents[3] / "specs"

if any(SPECS.rglob("*.feature")):
    scenarios(str(SPECS))
