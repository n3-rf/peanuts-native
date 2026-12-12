"""The game window on large screens and under rounded corners (GameOrientation.java, OverlayInset.java with android/app/src/jvmtest's GameOrientationJvmTest): no fixed
orientation on a large screen, where the system letterboxes a landscape-locked window; the overlay's blocks inset by the window's rounded corners (issue #105).
The JVM part is skipped without a JDK."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
JAVA = REPO / 'android/app/src/main/java/dev/nxnative/android'
TESTS = REPO / 'android/app/src/jvmtest/java/dev/nxnative/android'


class Wiring(unittest.TestCase):
    def test_activity_uses_orientation_rule(self):
        t = (JAVA / 'GameActivity.java').read_text()
        self.assertIn('GameOrientation.fixedLandscape(', t)
        self.assertGreaterEqual(t.count('fitOrientation();'), 2)   # onCreate and onConfigurationChanged (a fold)
        self.assertIn('android:screenOrientation="sensorLandscape"', (REPO / 'android/app/src/main/AndroidManifest.xml').read_text())   # phones keep it

    def test_screen_shape_and_rotation_wiring(self):
        a = (JAVA / 'GameActivity.java').read_text()
        self.assertIn('ScreenShape.CHOICE.equals(aspect)', a)   # Aspect ratio > Screen shape passes the window's shape
        self.assertIn('ScreenShape.ratio(', a)
        self.assertIn('Prefs.rotationAuto(this)', a)   # Settings > Screen rotation: Automatic drops the orientation request
        self.assertIn('SCREEN_ORIENTATION_REVERSE_LANDSCAPE', a)   # the two fixed sides (#899)
        self.assertIn('SCREEN_ORIENTATION_LANDSCAPE', a)
        self.assertIn('{"Landscape", "Landscape (fixed)", "Reverse landscape (fixed)", "Automatic"}', (JAVA / 'Prefs.java').read_text())   # the stored choice is its place here
        gs = (JAVA / 'GameSettings.java').read_text()
        self.assertIn('ScreenShape.CHOICE', gs)
        self.assertIn('Screen shape', gs)
        self.assertIn('"Screen rotation"', (JAVA / 'MainActivity.java').read_text())
        self.assertIn('defY()', (JAVA / 'TouchControls.java').read_text())   # a portrait window puts the picture at the top

    def test_screen_render_wiring(self):   # PEANUTS(personal build fold13y): Fill, screen-shaped image
        a = (JAVA / 'GameActivity.java').read_text()
        self.assertIn('runScreenRender = ScreenShape.screenRender(screenSw, screenAspect, screenOverlay, Profile.screenRegIn(', a)   # the host's decision on the final lines
        gs = (JAVA / 'GameSettings.java').read_text()
        self.assertIn('return filling(a, id) && screenRenderable(a, id);', gs)   # fold18: one Fill, the screen-shaped image wherever screen_reg rows are for the build
        self.assertNotIn('SCREEN_RENDER_NAME', gs)   # no separate Display choice
        self.assertIn('return filling(a, id) && keepWidthable(a, id);', gs)   # fold18: one Fill, keep width wherever its rows are
        self.assertIn('p.screenRegMatches(mainBuild(a, id))', gs)
        self.assertIn('f[1].equals("screen_reg")', (JAVA / 'Profile.java').read_text())
        sp = (JAVA / 'SidePanel.java').read_text()
        self.assertIn('if (id != ID_FIT + 2 && id != ID_FIT + 3) Prefs.screenRender(act, game(), false);', sp)   # Fit or Stretch leaves the mode
        self.assertIn('canFill && !GameSettings.screenRendering(act, game())', sp)   # no Fill · width on top of it

    def test_overlay_uses_insets(self):
        t = (JAVA / 'GameActivity.java').read_text()
        self.assertIn('RoundedCorner.POSITION_TOP_RIGHT', t)
        self.assertIn('setOnApplyWindowInsetsListener', t)   # recomputed whenever the insets change
        self.assertIn('fpsBlock.inset(', t)   # the blocks the host draws too, not only the views
        self.assertIn('void inset(', (JAVA / 'Overlay.java').read_text())


@unittest.skipUnless(shutil.which('javac') and shutil.which('java'), 'no JDK')
class ScreenFitJvm(unittest.TestCase):
    def run_jvm(self, src, test, name):
        with tempfile.TemporaryDirectory() as d:
            c = subprocess.run(['javac', '-Xlint:all', '-Werror', '-encoding', 'UTF-8', '-d', d, str(JAVA / src), str(TESTS / test)], capture_output=True, text=True)
            self.assertEqual(c.returncode, 0, c.stderr)
            r = subprocess.run(['java', '-cp', d, 'dev.nxnative.android.' + name], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(), 'ok')

    def test_orientation(self): self.run_jvm('GameOrientation.java', 'GameOrientationJvmTest.java', 'GameOrientationJvmTest')
    def test_screen_shape(self):
        with tempfile.TemporaryDirectory() as d:
            c = subprocess.run(['javac', '-Xlint:all', '-Werror', '-encoding', 'UTF-8', '-d', d, str(JAVA / 'ScreenShape.java'), str(JAVA / 'GameOrientation.java'),
                                str(TESTS / 'ScreenShapeJvmTest.java')], capture_output=True, text=True)
            self.assertEqual(c.returncode, 0, c.stderr)
            r = subprocess.run(['java', '-cp', d, 'dev.nxnative.android.ScreenShapeJvmTest'], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(), 'ok')

    def test_overlay_inset(self): self.run_jvm('OverlayInset.java', 'OverlayInsetJvmTest.java', 'OverlayInsetJvmTest')


if __name__ == '__main__':
    unittest.main()
