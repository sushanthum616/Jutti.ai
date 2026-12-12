"""Boundary regression: offline adapters cannot reach operational writers/clients."""
import ast
from pathlib import Path
import socket

from app.integrations.pos.square import SquarePosAdapter


ROOT=Path(__file__).parents[1]


def test_pos_modules_have_no_domain_database_network_or_credential_client_imports():
    forbidden=('sqlalchemy','httpx','requests','urllib','boto3','socket','subprocess',
               'app.models','app.repositories','app.services','app.core.database')
    for path in (ROOT/'app/integrations/pos').glob('*.py'):
        tree=ast.parse(path.read_text())
        names=[]
        for node in ast.walk(tree):
            if isinstance(node,ast.Import):names.extend(alias.name for alias in node.names)
            elif isinstance(node,ast.ImportFrom):names.append(node.module or '')
        assert not any(name==prefix or name.startswith(prefix+'.') for name in names for prefix in forbidden),path.name


def test_app_startup_does_not_register_the_new_adapters():
    tree=ast.parse((ROOT/'app/main.py').read_text())
    imported=[]
    for node in ast.walk(tree):
        if isinstance(node,ast.ImportFrom):imported.append(node.module or '')
        elif isinstance(node,ast.Import):imported.extend(a.name for a in node.names)
    assert not any(name.startswith('app.integrations') for name in imported)
