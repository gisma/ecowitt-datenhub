"""QGIS/QField project builder and transactional GeoPackage exchange."""
from __future__ import annotations

import json
import os

from .formular import FormularError, LEGACY_DEFAULTS, SCAN_FIELDS, empty, load, schema, validate

_application = None
PROJECT_LABELS = {
    'de': {
        'hubs': 'Hub-Installationen',
        'mappings': 'Messgrößen und Cloud-Zuordnung',
        'mappings_short': 'Messgrößen',
        'mappings_tab': 'Messgrößen und Cloud',
        'channel': 'Kanal',
        'title': 'Ecowitt-Feldaufnahme · Hub und Sensorstandorte',
    },
    'en': {
        'hubs': 'Hub Installations',
        'mappings': 'Measurements and Cloud Mapping',
        'mappings_short': 'Measurements',
        'mappings_tab': 'Measurements and Cloud',
        'channel': 'Channel',
        'title': 'Ecowitt Field Survey · Hub and Sensor Sites',
    },
}


def _loc(item, key, lang):
    if lang == 'en' and f'{key}_en' in item:
        return item[f'{key}_en']
    return item.get(key)


def modules():
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    try:
        from qgis import core
        from qgis.PyQt.QtCore import QVariant
    except ImportError:
        raise FormularError('PyQGIS is missing. Run inside the QGIS Python environment (often /usr/bin/python3 on Linux), or pass --web-only.') from None
    return core, QVariant


def tables():
    s = schema()
    return [('hubs', s['hub_fields'], 'hub_id', True),
            *[(g['id'], s['deployment_fields'], 'deployment_id', True) for g in s['groups']],
            ('mappings', s['mapping_fields'], 'mapping_id', False)]


def create_project(destination, *, lang='de'):
    global _application
    q, variant = modules()
    if q.QgsApplication.instance() is None:
        _application = q.QgsApplication([], False)
        _application.initQgis()
    labels = PROJECT_LABELS.get(lang, PROJECT_LABELS['de'])
    project = q.QgsProject()
    project.setCrs(q.QgsCoordinateReferenceSystem('EPSG:4326'))
    layers = {}
    s = schema()
    groups = {g['id']: g for g in s['groups']}
    gpkg = destination / 'feldaufnahme.gpkg'
    for table, fields, primary, spatial in tables():
        memory = q.QgsVectorLayer('Point?crs=EPSG:4326' if spatial else 'None', table, 'memory')
        types = {'number': variant.Double, 'integer': variant.Int}
        memory.dataProvider().addAttributes([q.QgsField(f['name'], types.get(f['type'], variant.String)) for f in fields])
        memory.updateFields()
        options = q.QgsVectorFileWriter.SaveVectorOptions()
        options.driverName, options.layerName = 'GPKG', table
        if gpkg.exists():
            options.actionOnExistingFile = q.QgsVectorFileWriter.CreateOrOverwriteLayer
        written = q.QgsVectorFileWriter.writeAsVectorFormatV3(memory, str(gpkg), project.transformContext(), options)
        if written[0] != q.QgsVectorFileWriter.NoError:
            raise FormularError('Failed to create empty GeoPackage.')
        title = _loc(groups[table], 'label', lang) if table in groups else labels[table]
        layer = q.QgsVectorLayer(str(gpkg) + '|layername=' + table, title, 'ogr')
        if not layer.isValid():
            raise FormularError('Generated GeoPackage layer cannot be opened.')
        project.addMapLayer(layer)
        layers[table] = layer
        layer.setAbstract(groups[table]['models'] + '\n' + _loc(groups[table], 'quantities', lang) if table in groups else _loc(s, 'capacity_reference', lang))
        form = layer.editFormConfig()
        form.setLayout(q.QgsEditFormConfig.TabLayout)
        containers = {}
        layer.setEditorWidgetSetup(layer.fields().indexOf('fid'), q.QgsEditorWidgetSetup('Hidden', {}))
        hard = q.QgsFieldConstraints.ConstraintStrengthHard
        for f in fields:
            name, index = f['name'], layer.fields().indexOf(f['name'])
            field_label = _loc(f, 'label', lang)
            field_section = _loc(f, 'section', lang)
            field_help = _loc(f, 'help', lang) or field_label
            layer.setFieldAlias(index, field_label)
            if field_section not in containers:
                container = q.QgsAttributeEditorContainer(field_section, form.invisibleRootContainer())
                form.invisibleRootContainer().addChildElement(container)
                containers[field_section] = container
            containers[field_section].addChildElement(q.QgsAttributeEditorField(name, index, containers[field_section]))
            widget, config = 'TextEdit', {'IsMultiline': f['type'] == 'multiline'}
            rules = []
            if f.get('required'):
                layer.setFieldConstraint(index, q.QgsFieldConstraints.ConstraintNotNull, hard)
                rules.append(f'length(trim(to_string("{name}"))) > 0')
            if name == primary:
                layer.setDefaultValueDefinition(index, q.QgsDefaultValue("uuid('WithoutBraces')"))
                layer.setFieldConstraint(index, q.QgsFieldConstraints.ConstraintUnique, hard)
            if f['type'] == 'select':
                options_map = _loc(f, 'options', lang) or f['options']
                widget, config = 'ValueMap', {'map': [{label: value} for value, label in options_map.items()]}
                rules.append('"' + name + '" IN (' + ','.join("'" + v + "'" for v in f['options']) + ')')
            if f['type'] == 'hub':
                widget, config = 'ValueRelation', {'Layer': layers['hubs'].id(), 'Key': 'hub_id', 'Value': 'name', 'AllowNull': False}
            if f['type'] == 'photo':
                widget, config = 'ExternalResource', {'RelativeStorage': 1, 'DefaultRoot': '', 'DocumentViewer': 1, 'StorageMode': 0}
            if f['type'] in ('number', 'integer'):
                rules.append(f'"{name}" >= {f.get("min", -1e15)}')
                maximum = groups[table]['capacity'] if name == 'channel' else f.get('max')
                if maximum is not None:
                    if name == 'channel' and table == 'soil':
                        hub = f"""get_feature('{layers['hubs'].id()}', 'hub_id', "hub_id")"""
                        hub_model = f"upper(trim(attribute({hub}, 'model')))"
                        historical = f"""coalesce(to_datetime("end_utc") <= to_datetime(attribute({hub}, 'installed_utc')), false)"""
                        rules.append(f'''"channel" <= CASE WHEN {hub_model} = 'GW1000' AND NOT ({historical}) THEN 8 ELSE {maximum} END''')
                    else:
                        rules.append(f'"{name}" <= {maximum}')
            if name in ('longitude', 'latitude'):
                axis = 'x' if name == 'longitude' else 'y'
                layer.setDefaultValueDefinition(index, q.QgsDefaultValue(f'{axis}($geometry)', True))
                form.setReadOnly(index, True)
            if f['type'] == 'timestamp':
                widget, config = 'DateTime', {'display_format': 'dd.MM.yyyy', 'field_format': 'yyyy-MM-dd',
                                             'field_iso_format': True, 'calendar_popup': True,
                                             'allow_null': not f.get('required', False)}
                rules.append(f'''regexp_match("{name}", '^\\\\d{{4}}-\\\\d{{2}}-\\\\d{{2}}($|T)') AND to_datetime("{name}") IS NOT NULL''')
            if name == 'height_m':
                rules.append('"depth_m" IS NULL OR "height_m" IS NULL')
            if name == 'end_utc':
                rules.append('to_datetime("end_utc") > to_datetime("start_utc")')
            if name == 'assignment_status':
                layer.setDefaultValueDefinition(index, q.QgsDefaultValue("'offen'"))
                rules.append("\"assignment_status\" != 'bestaetigt' OR (coalesce(length(trim(\"radio_id\")),0) > 0 AND coalesce(length(trim(\"assignment_method\")),0) > 0 AND coalesce(length(trim(\"assignment_note\")),0) > 0)")
            if name == 'verification':
                rules.append('"verification" != \'bestaetigt\' OR (length(trim("api_field")) > 0 AND length(trim("evidence")) > 0)')
            if rules:
                expression = ' AND '.join('(' + r + ')' for r in rules)
                if not f.get('required'):
                    expression = f'"{name}" IS NULL OR trim(to_string("{name}")) = \'\' OR ({expression})'
                layer.setConstraintExpression(index, expression, field_help)
                layer.setFieldConstraint(index, q.QgsFieldConstraints.ConstraintExpression, hard)
            layer.setEditorWidgetSetup(index, q.QgsEditorWidgetSetup(widget, config))
        layer.setEditFormConfig(form)
        layer.setDisplayExpression('"name"' if table == 'hubs' else ('"variable" || \' · \' || "api_field"' if table == 'mappings' else f'"sensor_id" || \' · {labels["channel"]} \' || "channel" || \' · \' || "site_id"'))
    def relation(parent, child, parent_key, child_key, relation_id, title, tab):
        rel = q.QgsRelation(q.QgsRelationContext(project))
        rel.setId(relation_id)
        rel.setName(title)
        rel.setReferencedLayer(parent.id())
        rel.setReferencingLayer(child.id())
        rel.addFieldPair(child_key, parent_key)
        project.relationManager().addRelation(rel)
        if not rel.isValid():
            raise FormularError('Failed to configure QGIS layer relation.')
        form = parent.editFormConfig()
        container = q.QgsAttributeEditorContainer(tab, form.invisibleRootContainer())
        form.invisibleRootContainer().addChildElement(container)
        container.addChildElement(q.QgsAttributeEditorRelation(relation_id, rel, container))
        parent.setEditFormConfig(form)
    for group in s['groups']:
        key = group['id']
        group_label = _loc(group, 'label', lang)
        relation(layers['hubs'], layers[key], 'hub_id', 'hub_id', 'hub_' + key, group_label, f'{group_label} · max. {group["capacity"]}')
        relation(layers[key], layers['mappings'], 'deployment_id', 'deployment_id', key + '_mappings', labels['mappings_short'], labels['mappings_tab'])
    project.setTitle(labels['title'])
    project.setFilePathStorage(q.Qgis.FilePathType.Relative)
    if not project.write(str(destination / 'feldaufnahme.qgs')):
        raise FormularError('Failed to write QField project file.')
    project.clear()


def _ogr():
    try:
        from osgeo import ogr
    except ImportError:
        raise FormularError('GDAL/OGR is missing. Run GeoPackage exchange inside the QGIS Python environment.') from None
    ogr.DontUseExceptions()
    return ogr


def _records(dataset):
    value = empty()
    for table, fields, _, spatial in tables():
        layer = dataset.GetLayerByName(table)
        if layer is None:
            raise FormularError('GeoPackage does not match the form schema.')
        layer.ResetReading()
        records = []
        present = {layer.GetLayerDefn().GetFieldDefn(i).GetName() for i in range(layer.GetLayerDefn().GetFieldCount())}
        if {f['name'] for f in fields} - present - SCAN_FIELDS:
            raise FormularError('GeoPackage is missing required form columns.')
        for feature in layer:
            row = {f['name']: feature.GetField(f['name']) if f['name'] in present else LEGACY_DEFAULTS.get(f['name'], '') for f in fields}
            if spatial:
                geometry = feature.GetGeometryRef()
                if geometry is None or geometry.IsEmpty() or geometry.GetGeometryName() != 'POINT':
                    raise FormularError('Hub or sensor deployment is missing a valid point geometry.')
                if row['longitude'] is None or row['latitude'] is None or abs(float(row['longitude']) - geometry.GetX()) > 1e-8 or abs(float(row['latitude']) - geometry.GetY()) > 1e-8:
                    raise FormularError('Point geometry and coordinate fields do not match.')
            records.append(row)
        if table in ('hubs', 'mappings'):
            value[table] = records
        else:
            value['deployments'][table] = records
    return validate(value)


def exchange(destination, path, importing):
    ogr = _ogr()
    dataset = ogr.Open(str(destination / 'feldaufnahme.gpkg'), int(importing))
    if dataset is None:
        raise FormularError('GeoPackage in project directory is missing or inaccessible.')
    current = _records(dataset)
    if not importing:
        with path.open('x', encoding='utf-8') as stream:
            json.dump(current, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
        return len(current['hubs']) + len(current['mappings']) + sum(map(len, current['deployments'].values()))
    incoming = load(path)
    for table, fields, _, _ in tables():
        layer = dataset.GetLayerByName(table)
        if any(layer.GetLayerDefn().GetFieldIndex(f['name']) < 0 for f in fields):
            raise FormularError('Target GeoPackage lacks v3 scan/assignment fields. Create a new empty v3 template and import into it; existing records stay intact.')
    merged = empty()
    # Append-only: existing IDs and overlapping deployment periods are rejected.
    for key in ('hubs', 'mappings'):
        merged[key] = current[key] + incoming[key]
    for group in schema()['groups']:
        key = group['id']
        merged['deployments'][key] = current['deployments'][key] + incoming['deployments'][key]
    validate(merged)
    if dataset.StartTransaction() != 0:
        raise FormularError('Failed to start GeoPackage transaction.')
    count = 0
    try:
        for table, fields, _, spatial in tables():
            layer = dataset.GetLayerByName(table)
            records = incoming[table] if table in ('hubs', 'mappings') else incoming['deployments'][table]
            for row in records:
                feature = ogr.Feature(layer.GetLayerDefn())
                for f in fields:
                    value = row[f['name']]
                    if value:
                        if f['type'] in ('number', 'integer'):
                            value = int(float(value)) if f['type'] == 'integer' else float(value)
                        feature.SetField(f['name'], value)
                if spatial:
                    point = ogr.Geometry(ogr.wkbPoint)
                    point.AddPoint_2D(float(row['longitude']), float(row['latitude']))
                    feature.SetGeometry(point)
                if layer.CreateFeature(feature) != 0:
                    raise FormularError('Failed to insert feature into GeoPackage.')
                count += 1
        if dataset.CommitTransaction() != 0:
            raise FormularError('Failed to commit GeoPackage transaction.')
    except Exception:
        dataset.RollbackTransaction()
        raise
    finally:
        dataset = None
    return count
