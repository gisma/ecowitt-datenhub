"""Zusatzprüfung mit PyQGIS/GDAL: ausschließlich synthetische Installationen.

QT_QPA_PLATFORM=offscreen /usr/bin/python3 tests/pruefe_qfield.py
Kein QField-Mobilgerät, keine Ecowitt-Verbindung und keine realen Messdaten.
"""
import copy
import json
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_formular import synthetic_installation
from ecowitt_hub.formular import FormularError, create, load, schema
from ecowitt_hub.formular_qgis import exchange, modules

q, _ = modules()
with tempfile.TemporaryDirectory(prefix='ecowitt-qfield-pruefung-') as td:
    base = Path(td)
    folder = create(base / 'Synthetische Prüfung mit Umlaut')
    project = q.QgsProject()
    assert project.read(str(folder / 'feldaufnahme.qgs'))
    assert project.crs().authid() == 'EPSG:4326'
    assert len(project.mapLayers()) == 20
    assert all(layer.isValid() and layer.featureCount() == 0 for layer in project.mapLayers().values())
    relations = project.relationManager().relations()
    assert len(relations) == 36 and all(r.isValid() for r in relations.values())
    hub = next(layer for layer in project.mapLayers().values() if layer.name() == 'Hub-Installationen')
    tabs = hub.editFormConfig().invisibleRootContainer().children()
    assert sum('max.' in tab.name() for tab in tabs) == 18
    # Alle gespeicherten Formularausdrücke müssen sich in QGIS parsen lassen.
    for layer in project.mapLayers().values():
        for field in layer.fields():
            expression = field.constraints().constraintExpression()
            if expression:
                assert not q.QgsExpression(expression).hasParserError(), expression
    project.clear()
    project = None
    value = synthetic_installation()
    incoming = base / 'synthetisch.json'
    incoming.write_text(json.dumps(value), encoding='utf-8')
    expected = 1 + sum(len(rows) for rows in value['deployments'].values()) + len(value['mappings'])
    assert exchange(folder, incoming, True) == expected
    output = base / 'synthetischer-export.json'
    assert exchange(folder, output, False) == expected
    result = load(output)
    assert result['deployments']['soil'][-1]['channel'] == '16'
    assert result['deployments']['soil'][0]['longitude'] != result['hubs'][0]['longitude']
    assert result['mappings'][0]['verification'] == 'offen'
    # Ein zweiter Import mit vorhandenen IDs darf keine Duplikate anlegen.
    try:
        exchange(folder, incoming, True)
        raise AssertionError('Doppelimport wurde zugelassen')
    except FormularError:
        pass
    second = base / 'synthetischer-export-2.json'
    assert exchange(folder, second, False) == expected
    assert load(second) == result
    project = q.QgsProject()
    assert project.read(str(folder / 'feldaufnahme.qgs'))
    for layer in project.mapLayers().values():
        context = q.QgsExpressionContext()
        context.appendScopes(q.QgsExpressionContextUtils.globalProjectLayerScopes(layer))
        for feature in layer.getFeatures():
            context.setFeature(feature)
            for field in layer.fields():
                expression = field.constraints().constraintExpression()
                if expression:
                    expr = q.QgsExpression(expression)
                    assert expr.evaluate(context), (layer.name(), field.name(), expression, expr.evalErrorString())
    project.clear()
    # Relative Quellen müssen nach dem Verschieben des ganzen Ordners funktionieren.
    moved = base / 'Verschoben'
    shutil.copytree(folder, moved)
    project = q.QgsProject()
    assert project.read(str(moved / 'feldaufnahme.qgs'))
    assert all(layer.isValid() for layer in project.mapLayers().values())
    assert all(str(moved) in layer.source() for layer in project.mapLayers().values())
    project.clear()
print('QGIS/GDAL: 20 leere Tabellen, 18 Gruppentabs, 36 Beziehungen, maximale Kanalbelegung, JSON-Austausch, Doppelimport und verschobene relative Quellen geprüft. Ausschließlich synthetisch; kein Mobiltest.')
