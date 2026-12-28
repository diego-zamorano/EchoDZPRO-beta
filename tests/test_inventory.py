import os
import subprocess
import sys
import unittest
from pathlib import Path
from echodzpro.inventory import load_inventory, validate_inventory, ROOT

class InventoryTests(unittest.TestCase):
    def test_inventory_integrity(self):
        stats = validate_inventory()
        self.assertEqual(stats["requirements"], 101)
        self.assertEqual(stats["modules"], 948)
        self.assertFalse(stats["reference_verified"])

    def test_scope(self):
        _, req, _ = load_inventory()
        excluded = [r for r in req if r["estado_python"] == "excluido"]
        self.assertEqual({r["id"] for r in excluded}, {"X02", "P08", "S08"})
        self.assertTrue(all(r["hito"] >= "1.50" for r in req if r["modalidad"] == "3D"))

    def test_filter_dispatch(self):
        _, req, _ = load_inventory()
        expected = set("frequency fft_lowpass fft_highpass butterworth notch dc dewow mean_time median_time agc gain_exp gain_power trace_normalize x_attenuation stripe_equalize running_x subtract_running_x stack_local background_remove trace_difference avg_xy med_xy dilate_xy erode_xy taper_borders picking3103 top_mute weak_trace_mute trace_dropout kirchhoff313 diffraction_stack".split())
        self.assertEqual({r["funcionalidad"].split(": ", 1)[1] for r in req if r["id"].startswith("F")}, expected)

    def test_known_gaps(self):
        _, req, _ = load_inventory()
        by_id = {r["id"]:r for r in req}
        for key in ("R12", "P03"):
            self.assertEqual(by_id[key]["estado_matlab"], "defecto_o_brecha_estatica")
        self.assertEqual(by_id["S16"]["estado_matlab"], "pendiente_en_referencia")

    def test_launcher(self):
        result = subprocess.run([sys.executable, str(ROOT/"EchoDZPRO.py"), "--check"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Inventory OK", result.stdout)

    def test_version(self):
        result = subprocess.run([sys.executable, str(ROOT/"EchoDZPRO.py"), "--version"], capture_output=True, text=True)
        self.assertEqual(result.stdout.strip(), "EchoDZPRO 0.60.26")

    def test_reject_wrong_reference(self):
        with self.assertRaisesRegex(ValueError, "differs"):
            validate_inventory(ROOT/"EchoDZPRO.py")

    @unittest.skipUnless(os.environ.get("ECHODZPRO_MATLAB_REFERENCE"), "Original reference ZIP not supplied")
    def test_exact_reference(self):
        self.assertTrue(validate_inventory(os.environ["ECHODZPRO_MATLAB_REFERENCE"])["reference_verified"])

if __name__ == "__main__":
    unittest.main()
