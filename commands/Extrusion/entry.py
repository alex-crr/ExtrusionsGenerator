import os
import traceback

import adsk.core
import adsk.fusion
import adsk.cam

from ... import branch_info, config
from . import helpers

handlers = []
_command_handlers = []

CMD_ID = branch_info.scoped_id(f'{config.COMPANY_NAME}_{config.ADDIN_NAME}_extrusion', config.ADDIN_PATH)
CMD_NAME = branch_info.label('Aluminum Extrusion', config.ADDIN_PATH)
CMD_DESC = 'Create aluminum extrusion profiles from DXF files'

WORKSPACE_ID = 'FusionSolidEnvironment'
PANEL_ID = 'SolidCreatePanel'
COMMAND_BESIDE_ID = 'PrimitivePipe'
IS_PROMOTED = True

dxf_parent_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'dxf_profiles')

SERIES_OPTIONS = ['2020', '3030', '4040']


def _app_ui():
    app = adsk.core.Application.get()
    return app, app.userInterface


def debug_log(message):
    if config.DEBUG:
        app, _ = _app_ui()
        app.log(message)


class CommandValidateHandler(adsk.core.ValidateInputsEventHandler):
    def notify(self, args):
        try:
            inputs = args.inputs
            profile_input = inputs.itemById('profile')
            length_input = inputs.itemById('length')
            if not profile_input or not length_input:
                args.areInputsValid = False
                return
            has_profile = getattr(profile_input, 'selectedItem', None) is not None
            args.areInputsValid = has_profile and helpers.is_valid_length(length_input.value)
        except Exception:
            args.areInputsValid = False


class CommandDestroyHandler(adsk.core.CommandEventHandler):
    def notify(self, args):
        _command_handlers.clear()


class CommandExecuteHandler(adsk.core.CommandEventHandler):
    def __init__(self):
        super().__init__()

    def notify(self, args):
        app, ui = _app_ui()
        try:
            eventArgs = adsk.core.CommandEventArgs.cast(args)
            inputs = eventArgs.command.commandInputs

            seriesInput = inputs.itemById('series')
            profileInput = inputs.itemById('profile')
            lengthInput = inputs.itemById('length')

            if not seriesInput.selectedItem or not profileInput.selectedItem:
                ui.messageBox('Please select a series and profile.')
                return

            seriesName = seriesInput.selectedItem.name
            profileName = profileInput.selectedItem.name
            length = lengthInput.value
            if not helpers.is_valid_length(length):
                ui.messageBox('Extrusion length must be greater than zero.')
                return

            dxfPath = os.path.join(dxf_parent_dir, seriesName, f'{profileName}.dxf')
            if not os.path.exists(dxfPath):
                ui.messageBox(f'DXF not found: {dxfPath}')
                return

            design = adsk.fusion.Design.cast(app.activeProduct)
            if not design:
                ui.messageBox('No active Fusion design')
                return

            rootComp = design.rootComponent

            timeline = None
            startingTimelineIndex = -1
            try:
                timeline = design.timeline
                startingTimelineIndex = timeline.count - 1
            except Exception:
                timeline = None

            occ = rootComp.occurrences.addNewComponent(adsk.core.Matrix3D.create())
            comp = occ.component
            comp.name = helpers.component_name(seriesName, profileName, length)

            xyPlane = comp.xYConstructionPlane
            importManager = app.importManager
            dxfOptions = importManager.createDXF2DImportOptions(dxfPath, xyPlane)
            importManager.importToTarget(dxfOptions, comp)

            sketch = None
            for sk in comp.sketches:
                sketch = sk
                sketch.name = profileName
                break

            if not sketch:
                ui.messageBox('Failed to import sketch from DXF file')
                return

            adsk.doEvents()
            sketch.isComputeDeferred = False
            adsk.doEvents()

            if sketch.profiles.count == 0:
                tolerance = adsk.core.ValueInput.createByReal(0.01)
                sketch.fixAll(tolerance)
                adsk.doEvents()

                if sketch.profiles.count == 0:
                    ui.messageBox(
                        'No profiles could be created from the DXF.\n\n'
                        'Try cleaning up the DXF file in your CAD application.'
                    )
                    return

            prof = helpers.select_outer_profile(sketch.profiles)
            if not prof:
                ui.messageBox('No valid extrusion profile found.')
                return

            extrudes = comp.features.extrudeFeatures
            distance = adsk.core.ValueInput.createByReal(length)
            extrudes.addSimple(prof, distance, adsk.fusion.FeatureOperations.NewBodyFeatureOperation)

            try:
                materialLib = app.materialLibraries.itemByName('Fusion Material Library')
                if materialLib:
                    material = materialLib.materials.itemByName('Aluminum')
                    if material:
                        comp.material = material
            except Exception:
                pass

            if timeline is not None:
                try:
                    endingTimelineIndex = timeline.count - 1
                    if endingTimelineIndex > startingTimelineIndex:
                        newGroup = timeline.timelineGroups.add(startingTimelineIndex + 1, endingTimelineIndex)
                        newGroup.name = f"Extrusion {profileName}"
                        newGroup.isCollapsed = True
                except Exception:
                    pass

        except Exception as e:
            if ui:
                ui.messageBox(f'Failed: {str(e)}\n\n{traceback.format_exc()}')


class SeriesSelectionChangedHandler(adsk.core.InputChangedEventHandler):
    def __init__(self):
        super().__init__()

    def notify(self, args):
        _, ui = _app_ui()
        try:
            changedInput = args.input
            if changedInput.id == 'series':
                inputs = args.inputs
                seriesInput = inputs.itemById('series')
                profileInput = inputs.itemById('profile')
                profileInput.listItems.clear()

                if not seriesInput or not seriesInput.selectedItem:
                    return
                selectedSeries = seriesInput.selectedItem.name
                profiles = helpers.list_profiles(dxf_parent_dir, selectedSeries)

                if profiles:
                    for name in profiles:
                        profileInput.listItems.add(name, False)
                    profileInput.listItems.item(0).isSelected = True
                else:
                    ui.messageBox(f'No DXF profiles found for the {selectedSeries} series.')

        except Exception as e:
            if ui:
                ui.messageBox(f'Failed: {str(e)}\n\n{traceback.format_exc()}')


class CommandCreatedHandler(adsk.core.CommandCreatedEventHandler):
    def __init__(self):
        super().__init__()

    def notify(self, args):
        _, ui = _app_ui()
        try:
            _command_handlers.clear()
            cmd = adsk.core.Command.cast(args.command)
            cmd.helpFile = os.path.join(
                os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                'help.html',
            )
            inputs = cmd.commandInputs

            seriesDropdown = inputs.addDropDownCommandInput(
                'series', 'Series', adsk.core.DropDownStyles.TextListDropDownStyle
            )
            seriesItems = seriesDropdown.listItems
            for series in (helpers.list_series(dxf_parent_dir) or SERIES_OPTIONS):
                seriesItems.add(series, False)
            if seriesItems.count > 0:
                seriesItems.item(0).isSelected = True

            profileDropdown = inputs.addDropDownCommandInput(
                'profile', 'Profile', adsk.core.DropDownStyles.TextListDropDownStyle
            )

            # Fusion API internal length unit is cm (10.0 cm = 100 mm).
            inputs.addValueInput('length', 'Length (mm)', 'mm', adsk.core.ValueInput.createByReal(10.0))

            selectedSeries = seriesItems.item(0).name
            profiles = helpers.list_profiles(dxf_parent_dir, selectedSeries)
            if profiles:
                for name in profiles:
                    profileDropdown.listItems.add(name, False)
                profileDropdown.listItems.item(0).isSelected = True
            else:
                ui.messageBox(f'No DXF profiles found for the {selectedSeries} series. Reinstall the add-in.')

            onExecute = CommandExecuteHandler()
            cmd.execute.add(onExecute)
            _command_handlers.append(onExecute)

            onSeriesChanged = SeriesSelectionChangedHandler()
            cmd.inputChanged.add(onSeriesChanged)
            _command_handlers.append(onSeriesChanged)

            onValidate = CommandValidateHandler()
            cmd.validateInputs.add(onValidate)
            _command_handlers.append(onValidate)

            onDestroy = CommandDestroyHandler()
            cmd.destroy.add(onDestroy)
            _command_handlers.append(onDestroy)

        except Exception as e:
            if ui:
                ui.messageBox(f'Failed: {str(e)}\n\n{traceback.format_exc()}')


def start():
    _, ui = _app_ui()
    try:
        cmdDef = ui.commandDefinitions.itemById(CMD_ID)
        if not cmdDef:
            cmdDef = ui.commandDefinitions.addButtonDefinition(CMD_ID, CMD_NAME, CMD_DESC)

        resourceFolder = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
            'resources',
            'Extrusion',
        )
        cmdDef.resourceFolder = resourceFolder

        onCommandCreated = CommandCreatedHandler()
        cmdDef.commandCreated.add(onCommandCreated)
        handlers.append(onCommandCreated)

        workspace = ui.workspaces.itemById(WORKSPACE_ID)
        if workspace:
            panel = workspace.toolbarPanels.itemById(PANEL_ID)
            if panel:
                control = panel.controls.itemById(CMD_ID)
                if not control:
                    control = panel.controls.addCommand(cmdDef, COMMAND_BESIDE_ID, False)
                    control.isPromoted = IS_PROMOTED

        if config.DEBUG:
            print('Aluminum Extrusion command created in CREATE panel.')

    except Exception as e:
        if ui:
            ui.messageBox(f'Failed to start: {str(e)}')


def stop():
    _, ui = _app_ui()
    try:
        workspace = ui.workspaces.itemById(WORKSPACE_ID)
        if workspace:
            panel = workspace.toolbarPanels.itemById(PANEL_ID)
            if panel:
                control = panel.controls.itemById(CMD_ID)
                if control:
                    control.deleteMe()

        cmdDef = ui.commandDefinitions.itemById(CMD_ID)
        if cmdDef:
            cmdDef.deleteMe()

        _command_handlers.clear()
        handlers.clear()

    except Exception as e:
        if ui:
            ui.messageBox(f'Failed to clean up: {str(e)}')
