import pytest

from app.analysis.pipeline import analyze
from app.config import Settings, get_settings
from app.demo.fixture import build_fixture
from app.integrations.local_git import change_set_from_repo

# A developer's .env must not change what the tests see.
Settings.model_config["env_file"] = None
get_settings.cache_clear()


@pytest.fixture(scope="session")
def shop(tmp_path_factory):
    repo = tmp_path_factory.mktemp("shop")
    build_fixture(repo)
    return repo


@pytest.fixture
def run_scenario(shop):
    def run(branch, **evidence):
        return analyze(change_set_from_repo(shop, "main", branch), **evidence)

    return run
