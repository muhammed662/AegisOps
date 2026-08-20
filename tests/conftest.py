import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEST_DATABASE_PATH = PROJECT_ROOT / "aegisops_test.db"

# Remove data left by an interrupted previous test run.
TEST_DATABASE_PATH.unlink(
    missing_ok=True,
)

# This executes before pytest imports app.main.
os.environ["DATABASE_URL"] = (
    f"sqlite:///{TEST_DATABASE_PATH}"
)


def pytest_sessionfinish(
    session,
    exitstatus,
):
    """Remove the temporary test database after the test session."""

    TEST_DATABASE_PATH.unlink(
        missing_ok=True,
    )