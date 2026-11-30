"""고객 데이터(data/customer/)는 업체 제공 자료라 저장소에 없습니다. 없으면 테스트를 건너뜁니다."""

import pytest

from ieum.settings import DATA_DIR


def pytest_collection_modifyitems(config, items):
    if not any(DATA_DIR.glob("*.xlsx")):
        skip = pytest.mark.skip(reason=f"고객 데이터가 없습니다: {DATA_DIR} (data/customer/README.md 참고)")
        for item in items:
            item.add_marker(skip)
