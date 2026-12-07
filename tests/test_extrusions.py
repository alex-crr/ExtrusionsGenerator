import importlib
import os
import sys
import types
import unittest
from unittest.mock import MagicMock, patch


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


class TestExtrusions(unittest.TestCase):
    def test_dxf_profiles_present(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        d = os.path.join(root, "dxf_profiles", "2020")
        names = sorted(os.path.splitext(f)[0] for f in os.listdir(d) if f.lower().endswith(".dxf"))
        self.assertEqual(names, ["2020", "2040", "2060", "2080", "4040", "C4080"])

    def _load_entry(self, stubs):
        for k in list(sys.modules):
            if k.startswith("commands.Extrusion"):
                sys.modules.pop(k, None)
        with patch.dict(sys.modules, stubs):
            return importlib.import_module("commands.Extrusion.entry")

    @unittest.expectedFailure
    def test_import_entry_does_not_call_application_get(self):
        stubs, app = _make_adsk_stubs()
        app_cls = stubs["adsk.core"].Application
        self._load_entry(stubs)
        app_cls.get.assert_not_called()

    @unittest.expectedFailure
    def test_default_length_is_100mm_ie_10cm(self):
        stubs, _ = _make_adsk_stubs()
        entry = self._load_entry(stubs)
        with patch.dict(sys.modules, stubs):
            cmd = MagicMock()
            series_dd = MagicMock()
            series_dd.listItems.count = 1
            series_dd.listItems.item.return_value = MagicMock(name="2020")
            series_dd.listItems.item.return_value.name = "2020"
            cmd.commandInputs.addDropDownCommandInput.side_effect = [series_dd, MagicMock()]
            entry.CommandCreatedHandler().notify(MagicMock(command=cmd))
            cmd.commandInputs.addValueInput.assert_called_once_with(
                "length", "Length (mm)", "mm", ("real", 10.0)
            )

    @unittest.expectedFailure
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

    @unittest.expectedFailure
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

    @unittest.expectedFailure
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

    @unittest.expectedFailure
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
