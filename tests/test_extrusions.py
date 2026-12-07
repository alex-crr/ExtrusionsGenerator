import importlib
import importlib.util
import os
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

_HELPERS_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "commands", "Extrusion", "helpers.py",
)
_spec = importlib.util.spec_from_file_location("extrusion_helpers", _HELPERS_PATH)
helpers = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(helpers)


def _make_adsk_stubs():
    adsk = types.ModuleType("adsk")
    core = types.ModuleType("adsk.core")
    fusion = types.ModuleType("adsk.fusion")
    cam = types.ModuleType("adsk.cam")

    class BaseHandler:
        pass

    core.CommandEventHandler = BaseHandler
    core.InputChangedEventHandler = BaseHandler
    core.CommandCreatedEventHandler = BaseHandler
    core.ValidateInputsEventHandler = BaseHandler
    core.DropDownStyles = MagicMock(TextListDropDownStyle=0)
    core.ValueInput = MagicMock()
    core.ValueInput.createByReal = MagicMock(side_effect=lambda v: ("real", v))
    core.Matrix3D = MagicMock()
    core.Command = MagicMock()
    core.Command.cast = lambda c: c
    core.CommandEventArgs = MagicMock()
    core.CommandEventArgs.cast = lambda a: a

    app = MagicMock()
    core.Application = MagicMock()
    core.Application.get = MagicMock(return_value=app)

    fusion.Design = MagicMock()
    fusion.FeatureOperations = MagicMock(NewBodyFeatureOperation=0)
    adsk.doEvents = MagicMock()

    adsk.core = core
    adsk.fusion = fusion
    adsk.cam = cam
    return {"adsk": adsk, "adsk.core": core, "adsk.fusion": fusion, "adsk.cam": cam}, app


class TestHelpers(unittest.TestCase):
    def test_list_series_and_profiles(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        dxf_dir = os.path.join(root, "dxf_profiles")
        self.assertEqual(helpers.list_series(dxf_dir), ["2020", "3030", "4040"])
        self.assertEqual(helpers.list_series(os.path.join(root, "missing")), [])
        self.assertEqual(
            helpers.list_profiles(dxf_dir, "2020"),
            ["2020", "2040", "2060", "2080", "4040", "C4080"],
        )
        self.assertEqual(
            helpers.list_profiles(dxf_dir, "3030"),
            ["3030", "3060", "3090", "6060"],
        )
        self.assertEqual(
            helpers.list_profiles(dxf_dir, "4040"),
            ["40120", "4040", "4080", "8080"],
        )
        self.assertEqual(helpers.list_profiles(dxf_dir, "missing"), [])

    def test_component_name_and_valid_length(self):
        self.assertEqual(helpers.component_name("2020", "2040", 10.0), "2020_2040_100")
        self.assertTrue(helpers.is_valid_length(10.0))
        for bad in (0, 0.0, -5.0, float("inf"), float("nan"), True, "10"):
            self.assertFalse(helpers.is_valid_length(bad), repr(bad))

    def test_select_outer_profile(self):
        small = MagicMock()
        small.areaProperties.return_value = MagicMock(area=1.0)
        large = MagicMock()
        large.areaProperties.return_value = MagicMock(area=4.0)
        profiles = MagicMock(count=2)
        profiles.item.side_effect = lambda idx: [small, large][idx]
        self.assertIs(helpers.select_outer_profile(profiles), large)


class TestExtrusions(unittest.TestCase):
    def _load_entry(self, stubs):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        parent = os.path.dirname(root)
        pkg_name = os.path.basename(root)
        if parent not in sys.path:
            sys.path.insert(0, parent)
        for k in list(sys.modules):
            if k == pkg_name or k.startswith(pkg_name + "."):
                sys.modules.pop(k, None)
        with patch.dict(sys.modules, stubs):
            return importlib.import_module(f"{pkg_name}.commands.Extrusion.entry")

    def test_import_entry_does_not_call_application_get(self):
        stubs, _ = _make_adsk_stubs()
        app_cls = stubs["adsk.core"].Application
        self._load_entry(stubs)
        app_cls.get.assert_not_called()

    def test_default_length_is_100mm_ie_10cm(self):
        stubs, _ = _make_adsk_stubs()
        entry = self._load_entry(stubs)
        with patch.dict(sys.modules, stubs):
            cmd = MagicMock()
            series_dd = MagicMock()
            series_dd.listItems.count = 1
            series_dd.listItems.item.return_value = MagicMock()
            series_dd.listItems.item.return_value.name = "2020"
            cmd.commandInputs.addDropDownCommandInput.side_effect = [series_dd, MagicMock()]
            entry.CommandCreatedHandler().notify(MagicMock(command=cmd))
            added_series = [c.args[0] for c in series_dd.listItems.add.call_args_list]
            self.assertEqual(added_series, ["2020", "3030", "4040"])
            cmd.commandInputs.addValueInput.assert_called_once_with(
                "length", "Length (mm)", "mm", ("real", 10.0)
            )

    def test_series_selection_changed_updates_profiles(self):
        stubs, _ = _make_adsk_stubs()
        entry = self._load_entry(stubs)
        with patch.dict(sys.modules, stubs):
            for series, expected in [
                ("3030", ["3030", "3060", "3090", "6060"]),
                ("4040", ["40120", "4040", "4080", "8080"]),
            ]:
                series_input = MagicMock()
                series_input.selectedItem.name = series
                profile_input = MagicMock()
                args = MagicMock()
                args.input.id = "series"
                args.inputs.itemById.side_effect = lambda k: (
                    series_input if k == "series" else profile_input
                )
                entry.SeriesSelectionChangedHandler().notify(args)
                profile_input.listItems.clear.assert_called_once()
                added = [c.args[0] for c in profile_input.listItems.add.call_args_list]
                self.assertEqual(added, expected)

    def test_selects_largest_area_profile(self):
        stubs, app = _make_adsk_stubs()
        entry = self._load_entry(stubs)
        with patch.dict(sys.modules, stubs):
            small = MagicMock()
            small.areaProperties.return_value = MagicMock(area=1.0)
            large = MagicMock()
            large.areaProperties.return_value = MagicMock(area=4.0)
            sketch = MagicMock()
            sketch.profiles.count = 2
            sketch.profiles.item.side_effect = lambda idx: [small, large][idx]

            comp = MagicMock()
            comp.sketches = [sketch]
            design = MagicMock()
            design.rootComponent.occurrences.addNewComponent.return_value = MagicMock(component=comp)
            stubs["adsk.fusion"].Design.cast = lambda p: design
            app.activeProduct = design

            inputs = {
                "series": MagicMock(selectedItem=MagicMock()),
                "profile": MagicMock(selectedItem=MagicMock()),
                "length": MagicMock(value=10.0),
            }
            inputs["series"].selectedItem.name = "2020"
            inputs["profile"].selectedItem.name = "2040"
            cmd = MagicMock()
            cmd.commandInputs.itemById.side_effect = lambda k: inputs[k]
            entry.CommandExecuteHandler().notify(MagicMock(command=cmd))
            comp.features.extrudeFeatures.addSimple.assert_called_once()
            chosen_prof = comp.features.extrudeFeatures.addSimple.call_args[0][0]
            self.assertIs(chosen_prof, large)

    def test_direct_modeling_without_timeline_succeeds(self):
        stubs, app = _make_adsk_stubs()
        entry = self._load_entry(stubs)
        with patch.dict(sys.modules, stubs):
            prof = MagicMock()
            sketch = MagicMock()
            sketch.profiles.count = 1
            sketch.profiles.item.return_value = prof
            comp = MagicMock()
            comp.sketches = [sketch]

            class DirectDesign:
                rootComponent = MagicMock()

                @property
                def timeline(self):
                    raise RuntimeError("No timeline in DirectDesignType")

            design = DirectDesign()
            design.rootComponent.occurrences.addNewComponent.return_value = MagicMock(component=comp)
            stubs["adsk.fusion"].Design.cast = lambda p: design
            app.activeProduct = design

            inputs = {
                "series": MagicMock(selectedItem=MagicMock()),
                "profile": MagicMock(selectedItem=MagicMock()),
                "length": MagicMock(value=10.0),
            }
            inputs["series"].selectedItem.name = "2020"
            inputs["profile"].selectedItem.name = "2020"
            cmd = MagicMock()
            cmd.commandInputs.itemById.side_effect = lambda k: inputs[k]
            entry.CommandExecuteHandler().notify(MagicMock(command=cmd))
            comp.features.extrudeFeatures.addSimple.assert_called_once()

    def test_validate_handler_rejects_non_positive_length(self):
        stubs, _ = _make_adsk_stubs()
        entry = self._load_entry(stubs)
        with patch.dict(sys.modules, stubs):
            handler = entry.CommandValidateHandler()
            args = MagicMock(areInputsValid=True)
            args.inputs.itemById.side_effect = lambda k: (
                MagicMock(value=0.0) if k == "length" else MagicMock(selectedItem=MagicMock())
            )
            handler.notify(args)
            self.assertFalse(args.areInputsValid)

    def test_no_gold_fallback_when_aluminum_missing(self):
        stubs, app = _make_adsk_stubs()
        entry = self._load_entry(stubs)
        with patch.dict(sys.modules, stubs):
            sketch = MagicMock()
            sketch.profiles.count = 1
            comp = MagicMock(material=None)
            comp.sketches = [sketch]
            design = MagicMock()
            design.rootComponent.occurrences.addNewComponent.return_value = MagicMock(component=comp)
            stubs["adsk.fusion"].Design.cast = lambda p: design
            app.activeProduct = design

            mat_lib = MagicMock()
            mat_lib.materials.itemByName.side_effect = lambda n: MagicMock(name=n) if n == "Gold" else None
            app.materialLibraries.itemByName.return_value = mat_lib

            inputs = {
                "series": MagicMock(selectedItem=MagicMock()),
                "profile": MagicMock(selectedItem=MagicMock()),
                "length": MagicMock(value=10.0),
            }
            inputs["series"].selectedItem.name = "2020"
            inputs["profile"].selectedItem.name = "2020"
            cmd = MagicMock()
            cmd.commandInputs.itemById.side_effect = lambda k: inputs[k]
            entry.CommandExecuteHandler().notify(MagicMock(command=cmd))
            self.assertIsNone(comp.material)


if __name__ == "__main__":
    unittest.main()
