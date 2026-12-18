"""Make the repository's custom_components win over the test harness's copy."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import custom_components  # noqa: E402,F401  (must be imported before the harness's testing_config)
