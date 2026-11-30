<!--
Licensed to the Apache Software Foundation (ASF) under one
or more contributor license agreements.  See the NOTICE file
distributed with this work for additional information
regarding copyright ownership.  The ASF licenses this file
to you under the Apache License, Version 2.0 (the
"License"); you may not use this file except in compliance
with the License.  You may obtain a copy of the License at

  http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing,
software distributed under the License is distributed on an
"AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
KIND, either express or implied.  See the License for the
specific language governing permissions and limitations
under the License.


-->
# Native macOS bundle launch protocol

A compatible app launcher may set `NB_MAC_JAVA_LAUNCHER` to its executable path.
On Darwin, nbexec invokes it as `helper --nb-macos-java JDK_HOME <java arguments>`.
The JDK and Java arguments are prepared by the existing shell launcher. Other
platforms and launches without a helper retain ordinary bin/java execution.
An explicitly configured nonexecutable helper is an error.

The IDE/platform scripts omit their default Dock overrides only in helper mode;
explicit user JVM flags are retained. The helper consumes its private switch,
uses the selected JDK's argument processing, and clears its internal environment
before entering the JVM so child launches do not inherit bundle-specific state.

After an IDE-requested or post-update restart, nbexec invokes
`helper --nb-macos-reopen PID` in the background and exits. The companion launcher
observes that shell's exit, then reopens the app through LaunchServices with the
original application arguments. Its own bootstrap retains the bundle path and
original arguments in `NB_MAC_APP_BUNDLE` and `NB_MAC_APP_ARGUMENTS`.

Run the isolated shell regression tests with:

```sh
python3 platform/o.n.bootstrap/launcher/unix/tests/test_macos_bundle_launcher.py
```

These check command selection, arguments, Dock defaults and both restart paths.
They do not substitute for GUI, update or signing integration tests.
