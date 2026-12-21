import importlib
import pkgutil

import app
import scheduler


def test_every_bot_module_imports_without_credentials_or_network():
    for package in (app, scheduler):
        modules = pkgutil.walk_packages(package.__path__, package.__name__ + ".")
        for module in modules:
            importlib.import_module(module.name)
    startup = importlib.import_module("bot")
    assert callable(startup.main)