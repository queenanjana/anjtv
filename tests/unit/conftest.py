"""Shared pytest setup for anjtv unit tests."""


def pytest_configure(config):
    config.addinivalue_line("markers", "req(id): requirement(s) the test verifies")
