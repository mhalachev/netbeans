# Licensed to the Apache Software Foundation (ASF) under one
# or more contributor license agreements.  See the NOTICE file
# distributed with this work for additional information
# regarding copyright ownership.  The ASF licenses this file
# to you under the Apache License, Version 2.0 (the
# "License"); you may not use this file except in compliance
# with the License.  You may obtain a copy of the License at
#
#   http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied.  See the License for the
# specific language governing permissions and limitations
# under the License.


"""Exercise launcher selection and restart commands without a JVM or GUI."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

CAPTURE = '''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
if len(sys.argv) > 1 and sys.argv[1] == '--nb-macos-reopen':
    Path(os.environ['REOPEN_LOG']).write_text(json.dumps(sys.argv[1:]))
else:
    Path(os.environ['CAPTURE_LOG']).write_text(json.dumps(sys.argv))
    if 'RESTART_FILE' in os.environ:
        restart = Path(os.environ['RESTART_FILE'])
        restart.parent.mkdir(parents=True, exist_ok=True)
        restart.touch()
'''


class LauncherTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='nb launcher ')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.repository = Path(__file__).resolve().parents[5]
        self.app = self.root / 'application'
        for directory in ['bin', 'etc', 'platform/lib']:
            (self.app / directory).mkdir(parents=True, exist_ok=True)
        self.nbexec = self.app / 'platform/lib/nbexec'
        shutil.copyfile(Path(__file__).resolve().parents[1] / 'nbexec', self.nbexec)
        self.jdk = self.root / 'selected jdk'
        (self.jdk / 'bin').mkdir(parents=True)
        self.helper = self.root / 'native helper'
        for executable in [self.jdk / 'bin/java', self.helper]:
            executable.write_text(CAPTURE)
            executable.chmod(0o755)
        self.tools = self.root / 'tools'
        self.tools.mkdir()
        self.uname = self.tools / 'uname'
        self.uname.write_text('#!/bin/sh\necho Darwin\n')
        self.uname.chmod(0o755)
        self.log = self.root / 'args.json'
        self.reopen = self.root / 'reopen.json'
        self.env = dict(os.environ, CAPTURE_LOG=str(self.log), REOPEN_LOG=str(self.reopen),
                        PATH=str(self.tools) + os.pathsep + os.environ['PATH'], DISPLAY=':0')
        for key in ['NB_MAC_JAVA_LAUNCHER', 'NB_MAC_JAVA_HOME', 'RESTART_FILE']:
            self.env.pop(key, None)
        self.command = ['sh', str(self.nbexec), '--jdkhome', str(self.jdk),
                        '--userdir', str(self.root / 'user dir'), '--cachedir', str(self.root / 'cache'),
                        '-J-Dtest.value=hello world', 'file with spaces']

    def run_launcher(self, command=None):
        return subprocess.run(command or self.command, env=self.env,
                              capture_output=True, text=True, timeout=15)

    def test_java_fallback_and_argument_quoting(self):
        result = self.run_launcher()
        self.assertEqual(result.returncode, 0, result.stderr)
        args = json.loads(self.log.read_text())
        self.assertEqual(Path(args[0]).name, 'java')
        self.assertIn('-Dtest.value=hello world', args)
        self.assertIn('file with spaces', args)

    def test_helper_receives_selected_jdk_and_existing_arguments(self):
        self.env['NB_MAC_JAVA_LAUNCHER'] = str(self.helper)
        result = self.run_launcher()
        self.assertEqual(result.returncode, 0, result.stderr)
        args = json.loads(self.log.read_text())
        self.assertEqual(args[:3], [str(self.helper), '--nb-macos-java', str(self.jdk)])
        self.assertIn('-Dtest.value=hello world', args)
        self.assertIn('file with spaces', args)

    def test_other_platforms_ignore_helper(self):
        self.uname.write_text('#!/bin/sh\necho Linux\n')
        self.env['NB_MAC_JAVA_LAUNCHER'] = str(self.helper)
        result = self.run_launcher()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(Path(json.loads(self.log.read_text())[0]).name, 'java')

    def test_invalid_explicit_helper_is_an_error(self):
        self.env['NB_MAC_JAVA_LAUNCHER'] = str(self.root / 'missing')
        result = self.run_launcher()
        self.assertEqual(result.returncode, 2)
        self.assertIn('not executable', result.stderr)

    def test_ide_and_platform_dock_defaults(self):
        capture = self.app / 'platform/lib/capture.py'
        capture.write_text(CAPTURE)
        self.nbexec.write_text('#!/bin/sh\nexec python3 "$(dirname "$0")/capture.py" "$@"\n')
        for relative, token in [('nb/ide.launcher/unix/netbeans', 'netbeans'),
                                ('harness/apisupport.harness/release/launchers/app.sh', 'sample')]:
            shutil.copyfile(self.repository / relative, self.app / 'bin' / token)
            (self.app / 'etc' / (token + '.clusters')).write_text('platform\n')
            (self.app / 'etc' / (token + '.conf')).write_text(
                '\n'.join(name + '="' + str(self.root / name) + '"' for name in
                          ['netbeans_default_userdir', 'netbeans_default_cachedir',
                           'default_userdir', 'default_cachedir']))
            for helper in [False, True]:
                with self.subTest(token=token, helper=helper):
                    self.env.pop('NB_MAC_JAVA_LAUNCHER', None)
                    if helper:
                        self.env['NB_MAC_JAVA_LAUNCHER'] = str(self.helper)
                    result = self.run_launcher(['sh', str(self.app / 'bin' / token)])
                    self.assertEqual(result.returncode, 0, result.stderr)
                    dock = [arg for arg in json.loads(self.log.read_text()) if arg.startswith('-J-Xdock:')]
                    self.assertEqual(len(dock), 0 if helper else 2)

    def test_requested_restart_hands_off(self):
        self.env['NB_MAC_JAVA_LAUNCHER'] = str(self.helper)
        self.env['RESTART_FILE'] = str(self.root / 'user dir/var/restart')
        result = self.run_launcher()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(self.reopen.read_text())[0], '--nb-macos-reopen')

    def test_post_update_restart_hands_off(self):
        self.env['NB_MAC_JAVA_LAUNCHER'] = str(self.helper)
        # Request an updater after main returns. A fake updater removes the
        # request, so a regression into the old loop finishes without hanging.
        self.helper.write_text(CAPTURE.replace("    if 'RESTART_FILE' in os.environ:", '''    request = Path(os.environ['UPDATE_REQUEST'])
    if 'org.netbeans.updater.UpdaterFrame' in sys.argv:
        request.unlink(missing_ok=True)
    else:
        request.parent.mkdir(parents=True, exist_ok=True)
        request.touch()
    if 'RESTART_FILE' in os.environ:'''))
        request = self.root / 'user dir/update/deactivate/to_disable.txt'
        self.env['UPDATE_REQUEST'] = str(request)
        result = self.run_launcher()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(self.reopen.read_text())[0], '--nb-macos-reopen')
        self.assertFalse(request.exists())


if __name__ == '__main__':
    unittest.main()
