from __future__ import annotations

import html

from dataclasses import dataclass
from os.path import relpath
from pathlib import Path

from psycopg2 import connect, sql
from qgis.core import (
    Qgis,
    QgsAbstractDatabaseProviderConnection,
    QgsCategorizedSymbolRenderer,
    QgsDataSourceUri,
    QgsExpression,
    QgsExpressionNode,
    QgsExpressionNodeBinaryOperator,
    QgsExpressionNodeColumnRef,
    QgsExpressionNodeInOperator,
    QgsExpressionNodeLiteral,
    QgsExpressionNodeUnaryOperator,
    QgsFeatureRenderer,
    QgsLayerTree,
    QgsLayerTreeNode,
    QgsMapLayer,
    QgsProject,
    QgsProviderRegistry,
    QgsRasterLayer,
    QgsRuleBasedRenderer,
    QgsVectorLayer,
    QgsVectorSimplifyMethod,
    QgsWkbTypes,
)
from qgis.PyQt.QtCore import QMetaType, QUrlQuery

from lizmap.definitions.lizmap_cloud import CLOUD_DOMAIN
from lizmap.toolbelt.convert import cast_to_group, cast_to_layer
from lizmap.toolbelt.i18n import tr
from lizmap.toolbelt.layer import is_vector_pg, update_uri
from lizmap.toolbelt.layer_files import is_remote_source
from lizmap.widgets.check_project import (
    RASTER_COUNT_CELL,
    Checks,
    Error,
    SourceGroup,
    SourceLayer,
)

""" Some checks which can be done on a layer. """

# https://github.com/3liz/lizmap-web-client/issues/3692

FORCE_LOCAL_FOLDER = tr('Prevent file based layers from being in a parent folder')
ALLOW_PARENT_FOLDER = tr('Allow file based layers to be in a parent folder')
PREVENT_OTHER_DRIVE = tr('Prevent file based layers from being stored on another drive (network or local)')
PREVENT_SERVICE = tr('Prevent PostgreSQL layers from using a service file')
PREVENT_AUTH_DB = tr('Prevent PostgreSQL layers from using the QGIS authentication database')
FORCE_PG_USER_PASS = tr(
    'PostgreSQL layers, if using a user and password, must have credentials saved in the datasource')
PREVENT_ECW = tr('Prevent from using a ECW raster')


def project_safeguards_checks(
        project: QgsProject,
        prevent_ecw: bool,
        prevent_auth_id: bool,
        prevent_service: bool,
        force_pg_user_pass: bool,
        prevent_other_drive: bool,
        allow_parent_folder: bool,
        parent_folder: str,
        lizmap_cloud: bool,
) -> dict:
    """ Check the project about safeguards. """
    # Do not use homePath, it's not designed for this if the user has set a custom home path
    project_home = Path(project.absolutePath())
    results = {}
    checks = Checks()

    for layer in project.mapLayers().values():

        if isinstance(layer, QgsRasterLayer):
            if layer.source().lower().endswith('ecw') and prevent_ecw:
                results[SourceLayer(layer.name(), layer.id())] = checks.PreventEcw

            if prevent_auth_id:
                if french_geopf_authcfg_url_parameters(layer.source()):
                    results[SourceLayer(layer.name(), layer.id())] = checks.FrenchGeoPlateformeUrl
                elif authcfg_url_parameters(layer.source()):
                    results[SourceLayer(layer.name(), layer.id())] = checks.RasterAuthenticationDb

            if layer.dataProvider().name() == 'postgresraster':
                # PostGIS raster is good for analysis, like with Altiprofil, but not in a QGIS project, for rendering
                results[SourceLayer(layer.name(), layer.id())] = checks.RasterPostgreSqlLayer

        if is_vector_pg(layer):
            # Make a copy by using a string, so we are sure to have user or password
            datasource = QgsDataSourceUri(layer.source())
            if datasource.authConfigId() != '' and prevent_auth_id:
                results[SourceLayer(layer.name(), layer.id())] = checks.AuthenticationDb

                # We can continue
                continue

            if datasource.service() != '' and prevent_service:
                results[SourceLayer(layer.name(), layer.id())] = checks.PgService

                # We can continue
                continue

            if not datasource.service() and (datasource.host().endswith(CLOUD_DOMAIN) or force_pg_user_pass):
                if not datasource.username() or not datasource.password():
                    results[SourceLayer(layer.name(), layer.id())] = checks.PgForceUserPass
                # We can continue
                continue

        # Only vector/raster file based

        components = QgsProviderRegistry.instance().decodeUri(layer.dataProvider().name(), layer.source())
        if 'path' not in components:
            # The layer is not file base.
            continue

        # Use QGIS's already-resolved validity rather than probing the filesystem.
        # A fresh layer_path.exists() call blocks the main thread for the full OS
        # network timeout (~20-30s) on Windows when the layer source is on an
        # unavailable mapped or network drive.
        if not layer.isValid():
            continue

        layer_path = Path(components['path'])

        if is_remote_source(components):
            continue  # online layer (COG, S3, GCS, Azure...)

        try:
            relative_path = relpath(layer_path, project_home)
        except ValueError:
            # https://docs.python.org/3/library/os.path.html#os.path.relpath
            # On Windows, ValueError is raised when path and start are on different drives.
            # For instance, H: and C:

            if lizmap_cloud or prevent_other_drive:
                results[SourceLayer(layer.name(), layer.id())] = checks.PreventDrive
                continue

            # Not sure what to do for now...
            # We can't compute a relative path, but the user didn't enable the safety check, so we must still skip
            continue

        if allow_parent_folder:
            # The user allow parent folder, so we check against the string provided in the function call
            if parent_folder in relative_path:
                results[SourceLayer(layer.name(), layer.id())] = checks.PreventParentFolder
        else:
            # The user wants only local files, we only check for ".."
            if '..' in relative_path:
                results[SourceLayer(layer.name(), layer.id())] = checks.PreventParentFolder

        # Only file based raster
        if isinstance(layer, QgsRasterLayer) and not layer.dataProvider().hasPyramids() \
            and layer.width() * layer.height() >= RASTER_COUNT_CELL:
            results[SourceLayer(layer.name(), layer.id())] = checks.RasterWithoutPyramid

    return results


def project_invalid_pk(project: QgsProject) -> tuple[list[SourceLayer], list[SourceLayer]]:
    """ Check either non-existing PK or PK different from int4. """
    autogenerated_keys = []
    invalid_pk_type = []
    for layer in project.mapLayers().values():

        if not isinstance(layer, QgsVectorLayer):
            continue

        # Test int4 primary keys only for PostgreSQL layers
        if layer.dataProvider().name() != 'postgres':
            continue

        result, _field = auto_generated_primary_key_field(layer)
        if result:
            autogenerated_keys.append(SourceLayer(layer.name(), layer.id()))

        if len(layer.primaryKeyAttributes()) != 0 and not valid_int4_primary_key(layer):
            invalid_pk_type.append(SourceLayer(layer.name(), layer.id()))
            continue

    return autogenerated_keys, invalid_pk_type


def project_tos_layers(project: QgsProject, google_check: bool, bing_check: bool) -> list[SourceLayer]:
    """ Check for Google or Bing layers. """
    layers = []
    for layer in project.mapLayers().values():
        datasource = layer.source().lower()
        if ('google.com' in datasource and google_check) or ('virtualearth.net' in datasource and bing_check):
            layers.append(SourceLayer(layer.name(), layer.id()))

    return layers


def auto_generated_primary_key_field(layer: QgsVectorLayer) -> tuple[bool, str | None]:
    """ If the primary key has been detected as tid/ctid but the field does not exist. """
    # In QGIS source code, look for "Primary key is ctid"

    if layer.dataProvider().name() != 'postgres':
        # GeoJSON etc
        return False, None

    # QgsVectorLayer.primaryKeyAttributes is returning a list.
    if len(layer.primaryKeyAttributes()) >= 2:
        # We don't check for composite keys here
        return False, None

    if layer.dataProvider().uri().keyColumn() in layer.fields().names():
        return False, None

    # The layer has "tid" or "ctid" as a primary key, but the field is not found.
    return True, layer.dataProvider().uri().keyColumn()


def valid_int4_primary_key(layer: QgsVectorLayer) -> bool:
    """ If the layer has a primary key with int4. """
    # QgsVectorLayer.primaryKeyAttributes is returning a list.
    if len(layer.primaryKeyAttributes()) != 1:
        # We might have either no primary key,
        # or a composite primary key
        return False

    uri = QgsDataSourceUri(layer.source())
    primary_key = uri.keyColumn()
    if not primary_key:
        return False

    if primary_key not in layer.fields().names():
        # The primary key used in the datasource doesn't exist in the proper layer fields
        # We don't check, because this test is done in "auto_generated_primary_key_field"
        return False

    field = layer.fields().field(primary_key)
    return field.typeName().lower() in ('int4', 'int2')


def _duplicated_layer_name_or_group(layer_tree: QgsLayerTreeNode, result: dict) -> dict[str, int]:
    """ Recursive function to check all group names. """
    for child in layer_tree.children():
        if QgsLayerTree.isGroup(child):
            child = cast_to_group(child)
            name = child.name()
            if name not in result:
                result[name] = 1
            else:
                result[name] += 1
            result = _duplicated_layer_name_or_group(child, result)
    return result


def duplicated_layer_name_or_group(project: QgsProject) -> dict:
    """ The CFG can only store layer/group names which are unique. """
    result = {}
    # For all layer within the project
    for layer in project.mapLayers().values():
        layer: QgsMapLayer
        name = layer.name()
        if name not in result:
            result[name] = 1
        else:
            result[name] += 1

    # For all groups with a recursive function
    return _duplicated_layer_name_or_group(project.layerTreeRoot(), result)


def _split_layer_uri(provider: str, source: str) -> tuple[str, str | None]:
    """ Split the base URI from the filter part. """
    uri = QgsDataSourceUri(source)
    uri_filter = uri.sql()
    uri.setSql('')
    base_uri_string = uri.uri(True)

    if not uri_filter:
        # The layer is not based on a RDBMS, try on a file
        components = QgsProviderRegistry.instance().decodeUri(provider, source)
        if components.get('path'):
            # Layers based on files
            base_uri_string = components.get('path')

        if components.get('subset'):
            uri_filter = components.get('subset')
        else:
            return base_uri_string, None

    return base_uri_string, uri_filter


def duplicated_layer_with_filter(project: QgsProject) -> dict[str, dict[str, str]] | None:
    """ Check for duplicated layers with the same datasource but with filters. """
    # Function not used anymore, temporary replaced by the function below
    unique_datasource = {}
    for layer in project.mapLayers().values():
        base_uri, uri_filter = _split_layer_uri(layer.dataProvider().name(), layer.source())
        if not uri_filter:
            continue

        if base_uri not in unique_datasource:
            # First time we meet this datasource, we append
            unique_datasource[base_uri] = {}

        if uri_filter not in unique_datasource[base_uri]:
            # We add the filter with the layer name
            unique_datasource[base_uri][uri_filter] = layer.name()

    if len(unique_datasource.keys()) == 0:
        return None

    return {k: v for k, v in unique_datasource.items() if len(v.values()) >= 2}


def duplicated_layer_with_filter_legend(project: QgsProject) -> list:
    """ Check for duplicated layers with the same datasource but with filters when layers are next to each other. """
    root = project.layerTreeRoot()
    return _recursive_duplicated_layer_with_filter_legend(root, project)


def _recursive_duplicated_layer_with_filter_legend(
        layer_tree: QgsLayerTreeNode, project: QgsProject) -> list:
    """ Recursive function for the function above. """
    output = []
    tmp_list = {}
    previous_uri = None
    for child in layer_tree.children():
        # noinspection PyArgumentList
        if QgsLayerTree.isLayer(child):
            child = cast_to_layer(child)
            layer = project.mapLayer(child.layerId())
            if layer.customProperty("lizmap-plugin-skip-duplicated-layer") == "yes":
                # Layers from the Cadastre plugin
                continue

            # Split base uri and filter
            base_uri, uri_filter = _split_layer_uri(layer.dataProvider().name(), layer.source())

            if previous_uri and previous_uri != base_uri:
                # New layer, we reinit the temporary data
                # Need to save the current after checking values >= 2 (+1 for the symbol)
                tmp_list = {k: v for k, v in tmp_list.items() if len(v.values()) >= 3}
                if tmp_list:
                    output.append(tmp_list)
                tmp_list = {}
                previous_uri = None

            if not uri_filter:
                # Not filter, we can skip
                continue

            if not previous_uri:
                # Saving the current URI
                previous_uri = base_uri

            if base_uri not in tmp_list:
                # First time we meet this datasource, we append
                tmp_list[base_uri] = {
                    '_wkb_type': layer.wkbType(),
                }

            if uri_filter not in tmp_list[base_uri]:
                # We add the filter with the layer name
                tmp_list[base_uri][uri_filter] = layer.name()

        else:
            # New group, we reinit the temporary data
            # Need to save the current after checking values >= 2 (+1 for the symbol)
            tmp_list = {k: v for k, v in tmp_list.items() if len(v.values()) >= 3}
            if tmp_list:
                output.append(tmp_list)

            tmp_list = {}
            previous_uri = None

            tmp_output = _recursive_duplicated_layer_with_filter_legend(cast_to_group(child), project)
            if tmp_output:
                output.extend(tmp_output)

    # Need to save the current after checking values >= 2 (+1 for the symbol)
    tmp_list = {k: v for k, v in tmp_list.items() if len(v.values()) >= 3}
    if tmp_list:
        output.append(tmp_list)
    return output


def simplify_provider_side(project: QgsProject, fix: bool = False) -> list[SourceLayer]:
    """ Return the list of layer name which can be simplified on the server side. """
    results = []
    for layer in project.mapLayers().values():
        if not is_vector_pg(layer, geometry_check=True):
            continue

        if layer.geometryType() == QgsWkbTypes.GeometryType.PointGeometry:
            continue

        has_simplification = layer.simplifyMethod().simplifyHints() != QgsVectorSimplifyMethod.SimplifyHint.NoSimplification
        provider_simplification = not layer.simplifyMethod().forceLocalOptimization()
        if has_simplification and provider_simplification:
            continue

        results.append(SourceLayer(layer.name(), layer.id()))

        if fix:
            simplify = layer.simplifyMethod()
            simplify.setSimplifyHints(QgsVectorSimplifyMethod.SimplifyHint.GeometrySimplification)
            simplify.setForceLocalOptimization(False)
            layer.setSimplifyMethod(simplify)

    return results


def use_estimated_metadata(project: QgsProject, fix: bool = False) -> list[SourceLayer]:
    """ Return the list of layer name which can use estimated metadata. """
    results = []
    for layer in project.mapLayers().values():
        if not is_vector_pg(layer, geometry_check=True):
            continue

        uri = layer.dataProvider().uri()
        if not uri.useEstimatedMetadata():
            results.append(SourceLayer(layer.name(), layer.id()))

            if fix:
                uri.setUseEstimatedMetadata(True)
                update_uri(layer, uri)

    return results


def project_trust_layer_metadata(project: QgsProject) -> bool:
    if Qgis.versionInt() < 34000:
        return project.trustLayerMetadata()

    return project.flags() & Qgis.ProjectFlag.TrustStoredLayerStatistics


def set_project_trust_layer_metadata(project: QgsProject):
    """ Trust layer metadata at the project level. """
    if Qgis.versionInt() < 34000:
        project.setTrustLayerMetadata(True)
    else:
        project.setFlag(Qgis.ProjectFlag.TrustStoredLayerStatistics)


def count_legend_items(layer_tree: QgsLayerTreeNode, project: QgsProject, list_qgs: list) -> list:
    """ Count all items in the project legend. """
    for child in layer_tree.children():
        # noinspection PyArgumentList
        if QgsLayerTree.isLayer(child):
            list_qgs.append(child.name())
        else:
            child = cast_to_group(child)
            list_qgs.append(child.name())
            # Recursive call
            list_qgs = count_legend_items(child, project, list_qgs)

    return list_qgs


def trailing_layer_group_name(layer_tree: QgsLayerTreeNode, project: QgsProject, results: list) -> list:
    """ Check for a trailing space in layer or group name. """
    for child in layer_tree.children():
        # noinspection PyArgumentList
        if QgsLayerTree.isLayer(child):
            child = cast_to_layer(child)
            layer = project.mapLayer(child.layerId())
            if layer.name().strip() != layer.name():
                results.append(
                    Error(layer.name(), Checks().LeadingTrailingSpaceLayerGroupName, SourceLayer(layer.name(), layer.id())))
        else:
            child = cast_to_group(child)
            if child.name().strip() != child.name():
                results.append(
                    Error(child.name(), Checks().LeadingTrailingSpaceLayerGroupName, SourceGroup))

            # Recursive call
            results = trailing_layer_group_name(child, project, results)

    return results


def authcfg_url_parameters(datasource: str) -> bool:
    """ Check for authcfg in a datasource, using a plain string.

    This function is not using QgsDataSourceUri::authConfigId()
    """
    url_param = QUrlQuery(html.unescape(datasource))
    return any(param[0].lower() == 'authcfg' and param[1] != '' for param in url_param.queryItems())


def french_geopf_authcfg_url_parameters(datasource: str) -> bool:
    """ Check for authcfg in a datasource, using a plain string.

    This function is not using QgsDataSourceUri::authConfigId()
    """
    if 'data.geopf.fr' not in datasource.lower():
        return False
    # if param[0].lower().startswith("http-header:"):
    #     return True
    return authcfg_url_parameters(datasource)


def duplicated_rule_key_legend(project: QgsProject, filter_data: bool = True) -> dict[str, dict[str, int]]:
    """ Check for all duplicated rule keys in the legend. """
    results = {}
    for layer in project.mapLayers().values():
        if not layer.isSpatial():
            continue

        renderer = layer.renderer()
        if not renderer:
            # https://github.com/3liz/lizmap-plugin/issues/591
            # A vector layer can be spatial but having symbology disabled
            continue

        results[layer.id()] = {}

        # From QGIS source code :
        # https://github.com/qgis/QGIS/blob/71499aacf431d3ac244c9b75c3d345bdc53572fb/src/core/symbology/qgsrendererregistry.cpp#L33
        if renderer.type() in ("categorizedSymbol", "RuleRenderer", "graduatedSymbol"):

            for item in renderer.legendSymbolItems():
                if item.ruleKey() not in results[layer.id()]:
                    results[layer.id()][item.ruleKey()] = 1
                else:
                    results[layer.id()][item.ruleKey()] += 1

    if not filter_data:
        # For tests only
        return results

    # Keep only duplicated keys
    return _clean_result(results)


def duplicated_label_legend(project: QgsProject, filter_data: bool = True) -> dict[str, dict[str, int]]:
    """ Check for all duplicated labels in the legend, per layer. """
    results = {}
    for layer in project.mapLayers().values():
        if not layer.isSpatial():
            continue

        renderer = layer.renderer()
        if not renderer:
            # https://github.com/3liz/lizmap-plugin/issues/591
            # A vector layer can be spatial but having symbology disabled
            continue

        # From QGIS source code :
        # https://github.com/qgis/QGIS/blob/71499aacf431d3ac244c9b75c3d345bdc53572fb/src/core/symbology/qgsrendererregistry.cpp#L33
        if renderer.type() in ("RuleRenderer", ):
            results[layer.id()] = _duplicated_label_legend_layer(renderer)

    if not filter_data:
        # For tests only
        return results

    # Keep only duplicated labels within a layer
    return _clean_result(results)


def _duplicated_label_legend_layer(renderer: QgsFeatureRenderer) -> dict[str, int]:
    """ Check at the renderer level for the check above. """
    # noinspection PyUnresolvedReferences
    root_rule = renderer.rootRule()
    labels = {}
    for rule in root_rule.children():
        if rule.label() not in labels:
            labels[rule.label()] = 1
        else:
            labels[rule.label()] += 1

        # Only rule based
        for sub_rule in rule.children():
            if sub_rule.label() not in labels:
                labels[sub_rule.label()] = 1
            else:
                labels[sub_rule.label()] += 1

    return labels


def _clean_result(results: dict) -> dict:
    """ Remove some lines from the dictionary if the count is less than 2. """
    data = {}
    for layer_id, labels in results.items():
        data[layer_id] = {}
        for label, count in labels.items():
            if label == "":
                # In a rule based symbology, this can be an empty string
                label = tr("(empty string)")
            else:
                # Add some quotes, to see if they are some leading trailing spaces
                label = f'"{label}"'
            if count >= 2:
                data[layer_id][label] = count

        if not data[layer_id]:
            del data[layer_id]
    return data



@dataclass
class NumericValueStringField:
    """A filter of a renderer comparing a text field to a number.

    @param layer_id: ID of the layer
    @param label: label of the rule or of the category in the legend
    @param before: the filter, e.g. `"genre" = 33`
    @param after: the filter fixed, e.g. `"genre" = '33'`
    """

    layer_id: str
    label: str
    before: str
    after: str


def numeric_value_string_field(project: QgsProject, fix: bool = False) -> list[NumericValueStringField]:
    """Find the filters of the renderers comparing a text field to a number.

    QGIS sends the filters of the rule-based and categorized renderers to the provider. PostgreSQL refuses to
    compare a text field to a number, e.g. `"genre" = 33` on a `varchar` field: QGIS sends the request again
    without the filter, loading all the features of the extent. QGIS Desktop does not show it, because it
    accepts this comparison when it evaluates the filter itself.

    @param project: the project to check
    @param fix: True to quote the numbers in the filters, e.g. `"genre" = '33'`
    @return the filters found, before their fix
    """
    results = []
    for layer in project.mapLayers().values():
        if not isinstance(layer, QgsVectorLayer) or not layer.isSpatial():
            continue

        renderer = layer.renderer()
        # A layer can be spatial but having symbology disabled, or the renderer can embed another one
        while renderer is not None and renderer.embeddedRenderer() is not None:
            renderer = renderer.embeddedRenderer()
        if renderer is None:
            continue

        text_fields = _text_fields(layer)
        if not text_fields:
            continue

        if isinstance(renderer, QgsRuleBasedRenderer):
            results.extend(_numeric_value_rules(layer.id(), renderer.rootRule(), text_fields, fix))
        elif isinstance(renderer, QgsCategorizedSymbolRenderer):
            results.extend(_numeric_value_categories(layer.id(), renderer, text_fields, fix))

    return results


def _text_fields(layer: QgsVectorLayer) -> set[str]:
    """Names of the text fields of a layer.

    @param layer: the vector layer
    @return the names of its fields of type string
    """
    # QVariant.String in QGIS < 3.38 has the same value as QMetaType.QString
    return {field.name() for field in layer.fields() if field.type() == QMetaType.Type.QString}


def _numeric_value_rules(
    layer_id: str, parent: QgsRuleBasedRenderer.Rule, text_fields: set[str], fix: bool
) -> list[NumericValueStringField]:
    """Find the rules comparing a text field to a number, in a rule and its children.

    @param layer_id: ID of the layer
    @param parent: the rule, the root rule at first
    @param text_fields: names of the text fields of the layer
    @param fix: True to quote the numbers in the filters
    @return the filters found, before their fix
    """
    results = []
    for rule in parent.children():
        before = rule.filterExpression()
        if before and not rule.isElse():
            after = fixed_numeric_value_expression(before, text_fields)
            if after is not None:
                results.append(NumericValueStringField(layer_id, rule.label(), before, after))
                if fix:
                    rule.setFilterExpression(after)

        # Rules can have sub-rules
        results.extend(_numeric_value_rules(layer_id, rule, text_fields, fix))
    return results


def _numeric_value_categories(
    layer_id: str, renderer: QgsCategorizedSymbolRenderer, text_fields: set[str], fix: bool
) -> list[NumericValueStringField]:
    """Find the categories having a number as value, for a text field.

    @param layer_id: ID of the layer
    @param renderer: the categorized renderer
    @param text_fields: names of the text fields of the layer
    @param fix: True to convert the values of the categories to text
    @return the categories found, as filters before their fix
    """
    # The attribute is a field name, or an expression which can be a field only, e.g. "genre"
    attribute = renderer.classAttribute()
    if attribute not in text_fields:
        # Keep the expression: its nodes are deleted with it
        expression = QgsExpression(attribute)
        node = expression.rootNode()
        if not isinstance(node, QgsExpressionNodeColumnRef) or node.name() not in text_fields:
            return []
        attribute = node.name()

    results = []
    field = QgsExpression.quotedColumnRef(attribute)
    for index, category in enumerate(renderer.categories()):
        value = category.value()
        # A category can merge several values
        values = value if isinstance(value, list) else [value]
        if not any(_is_number(item) for item in values):
            continue

        fixed = [str(item) if _is_number(item) else item for item in values]
        results.append(
            NumericValueStringField(
                layer_id,
                category.label(),
                f"{field} IN ({', '.join(QgsExpression.quotedValue(item) for item in values)})",
                f"{field} IN ({', '.join(QgsExpression.quotedValue(item) for item in fixed)})",
            )
        )
        if fix:
            renderer.updateCategoryValue(index, fixed if isinstance(value, list) else fixed[0])
    return results


def fixed_numeric_value_expression(expression: str, text_fields: set[str]) -> str | None:
    """Quote the numbers compared to a text field in an expression.

    Only the comparisons `=`, `<>` and `IN` are fixed: the order of the texts is not the order of the numbers.

    @param expression: the expression, e.g. `"genre" = 33 OR "genre" IN (21, 22)`
    @param text_fields: names of the text fields of the layer
    @return the expression fixed, e.g. `"genre" = '33' OR "genre" IN ('21', '22')`, None when there is
        nothing to fix
    """
    parsed = QgsExpression(expression)
    if parsed.hasParserError() or parsed.rootNode() is None:
        return None

    text, changed = _fixed_node(parsed.rootNode(), text_fields)
    return text if changed else None


def _fixed_node(node: QgsExpressionNode, text_fields: set[str]) -> tuple[str, bool]:
    """Write a node of an expression, the numbers compared to a text field quoted.

    The binary, unary and IN operators are walked through, the other nodes are written as they are. The nodes
    of an expression cannot be created in Python: the expression is written again from its nodes.

    @param node: the node
    @param text_fields: names of the text fields of the layer
    @return: the text of the node, and True when a number has been quoted
    """
    if isinstance(node, QgsExpressionNodeBinaryOperator):
        left, left_changed = _fixed_node(node.opLeft(), text_fields)
        right, right_changed = _fixed_node(node.opRight(), text_fields)
        changed = left_changed or right_changed
        operators = (
            QgsExpressionNodeBinaryOperator.BinaryOperator.boEQ,
            QgsExpressionNodeBinaryOperator.BinaryOperator.boNE,
        )
        if node.op() in operators:
            # A text field on one side, a number on the other one
            if _is_text_field(node.opLeft(), text_fields) and _is_number_literal(node.opRight()):
                right, changed = _quoted_number(node.opRight()), True
            elif _is_text_field(node.opRight(), text_fields) and _is_number_literal(node.opLeft()):
                left, changed = _quoted_number(node.opLeft()), True

        # Parentheses around an operand having a lower precedence, or the same one on the side of the associativity
        left_associative = node.leftAssociative()
        if _needs_parentheses(node.opLeft(), node.precedence(), not left_associative):
            left = f"({left})"
        if _needs_parentheses(node.opRight(), node.precedence(), left_associative):
            right = f"({right})"
        return f"{left} {node.text()} {right}", changed

    if isinstance(node, QgsExpressionNodeUnaryOperator):
        operand, changed = _fixed_node(node.operand(), text_fields)
        if isinstance(node.operand(), QgsExpressionNodeBinaryOperator):
            operand = f"({operand})"
        return f"{node.text()} {operand}", changed

    if isinstance(node, QgsExpressionNodeInOperator) and _is_text_field(node.node(), text_fields):
        changed = False
        values = []
        for item in node.list().list():
            if _is_number_literal(item):
                values.append(_quoted_number(item))
                changed = True
            else:
                values.append(item.dump())
        operator = "NOT IN" if node.isNotIn() else "IN"
        field, _ = _fixed_node(node.node(), text_fields)
        return f"{field} {operator} ({', '.join(values)})", changed

    if isinstance(node, QgsExpressionNodeColumnRef):
        # Always quoted, QGIS 4 writes a simple field name without quotes
        return QgsExpression.quotedColumnRef(node.name()), False

    return node.dump(), False


def _needs_parentheses(node: QgsExpressionNode, precedence: int, same_precedence: bool) -> bool:
    """Tell if the operand of a binary operator needs parentheses.

    @param node: the operand
    @param precedence: precedence of the binary operator
    @param same_precedence: True when an operand having the same precedence needs parentheses too
    @return: True for a binary operator having a lower precedence, or the same one when asked
    """
    if not isinstance(node, QgsExpressionNodeBinaryOperator):
        return False
    return node.precedence() < precedence or (same_precedence and node.precedence() == precedence)


def _quoted_number(node: QgsExpressionNodeLiteral) -> str:
    """Write a number as a quoted text.

    @param node: the literal node of the number
    @return: e.g. '33'
    """
    return QgsExpression.quotedString(str(node.value()))


def _is_text_field(node: QgsExpressionNode, text_fields: set[str]) -> bool:
    """Tell if a node of an expression is a text field.

    @param node: the node
    @param text_fields: names of the text fields of the layer
    @return True for a reference to a text field
    """
    return isinstance(node, QgsExpressionNodeColumnRef) and node.name() in text_fields


def _is_number_literal(node: QgsExpressionNode) -> bool:
    """Tell if a node of an expression is a number.

    @param node: the node
    @return True for an integer or a decimal number
    """
    return isinstance(node, QgsExpressionNodeLiteral) and _is_number(node.value())


def _is_number(value: object) -> bool:
    """Tell if a value is a number, not a boolean.

    @param value: the value
    @return True for an integer or a decimal number
    """
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def table_type(layer: QgsVectorLayer) -> QgsAbstractDatabaseProviderConnection.TableFlag | None:
    """ Check the vector layer if it's a view. """
    datasource = layer.dataProvider().uri()

    metadata = QgsProviderRegistry.instance().providerMetadata('postgres')
    connection = metadata.createConnection(datasource.uri(), {})
    # psycopg2 composed request
    query = sql.SQL("""
        SELECT relkind
        FROM pg_catalog.pg_class
        WHERE oid = {}::regclass;
    """).format(
        sql.Literal(f"\"{datasource.schema()}\".\"{datasource.table()}\"")
    )
    # psycopg2 connection
    conn = connect(datasource.connectionInfo())
    # psycopg2 rcomposed request as string
    result = connection.executeSql(query.as_string(conn))
    # psycopg2 connection close
    conn.close()
    if not result:
        return None

    if result[0][0] == 'r':
        return QgsAbstractDatabaseProviderConnection.TableFlag.Vector

    if result[0][0] == 'v':
        return QgsAbstractDatabaseProviderConnection.TableFlag.View

    if result[0][0] == 'm':
        return QgsAbstractDatabaseProviderConnection.TableFlag.MaterializedView

    return None
